#!/usr/bin/env python3
"""
Local analysis for the Colab GPU/TPU experiment.

Reads every results_matmul*.csv and results_cnn*.csv you downloaded from Colab
(place them in ../results/raw/), merges them, writes de-duplicated merged CSVs to
../results/merged/, and produces the figures + Markdown tables the report needs.

Usage:
    cd colab-gpu-tpu/analysis
    python3 analyze.py            # uses ../results/raw and writes ../figures, ../results/merged

Dependencies: pandas, matplotlib, numpy  (pip install pandas matplotlib numpy)
"""
from __future__ import annotations
import glob
import os
import sys
import textwrap
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "results", "raw")
MERGED = os.path.join(HERE, "..", "results", "merged")
FIGS = os.path.join(HERE, "..", "figures")
TABLES = os.path.join(HERE, "..", "report", "_tables")  # generated Markdown table fragments


def load_all(prefix: str) -> pd.DataFrame:
    paths = sorted(glob.glob(os.path.join(RAW, f"{prefix}*.csv")))
    if not paths:
        return pd.DataFrame()
    frames = []
    for p in paths:
        try:
            frames.append(pd.read_csv(p))
        except Exception as e:  # noqa: BLE001
            print(f"  ! skipped {os.path.basename(p)}: {e}")
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True).drop_duplicates()
    return df


def short_device(kind: str) -> str:
    """Human-readable short label for a device_kind string."""
    k = str(kind).lower()
    table = {
        "t4": "T4 (GPU)",
        "l4": "L4 (GPU)",
        "a100": "A100 (GPU)",
        "h100": "H100 (GPU)",
        "tpu v5 lite": "v5e-1 (TPU)",
        "tpu v6 lite": "v6e-1 (TPU)",
    }
    for key, val in table.items():
        if key in k:
            return val
    return str(kind)


# ---------------------------------------------------------------- Part 1
def part1_plot(mm: pd.DataFrame) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5.5))
    markers = {"fp32-highest": "o", "fp32-default": "s", "bf16": "^"}
    # colour per device, marker/linestyle per mode
    devices = sorted(mm["device_kind"].unique(), key=short_device)
    cmap = plt.get_cmap("tab10")
    dev_color = {d: cmap(i % 10) for i, d in enumerate(devices)}
    for (kind, mode), g in mm.groupby(["device_kind", "mode"]):
        g = g.groupby("n", as_index=False)["tflops"].median().sort_values("n")
        ax.plot(
            g["n"], g["tflops"],
            marker=markers.get(mode, "o"),
            color=dev_color[kind],
            linestyle={"fp32-highest": "-", "fp32-default": "--", "bf16": ":"}.get(mode, "-"),
            label=f"{short_device(kind)} · {mode}",
        )
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xlabel("matrix size n")
    ax.set_ylabel("achieved TFLOPS")
    ax.set_title("Part 1 — Matrix-multiply throughput vs. size")
    ax.grid(True, which="both", ls=":", alpha=0.4)
    ax.legend(fontsize=8, ncol=1)
    fig.tight_layout()
    out = os.path.join(FIGS, "part1_tflops_vs_n.png")
    fig.savefig(out, dpi=150)
    print(f"  wrote {out}")
    plt.close(fig)


def part1_table(mm: pd.DataFrame) -> str:
    # peak achieved TFLOPS and % of peak, per device & mode
    idx = mm.groupby(["device_kind", "mode"])["tflops"].idxmax()
    best = mm.loc[idx].copy()
    best["device"] = best["device_kind"].map(short_device)
    best = best.sort_values(["device", "mode"])
    rows = ["| Device | Mode | Best n | Peak achieved TFLOPS | % of peak |",
            "|---|---|---:|---:|---:|"]
    for _, r in best.iterrows():
        pct = "" if pd.isna(r.get("pct_peak")) else f"{r['pct_peak']:.1f}%"
        rows.append(f"| {r['device']} | {r['mode']} | {int(r['n'])} | {r['tflops']:.2f} | {pct} |")
    return "\n".join(rows)


# ---------------------------------------------------------------- Part 2
def part2_plot(cnn: pd.DataFrame) -> None:
    import matplotlib.pyplot as plt

    c = cnn.groupby(["device_kind", "dtype", "batch"], as_index=False)["img_per_s"].median()
    c["label"] = c["device_kind"].map(short_device) + " · " + c["dtype"] + " · bs" + c["batch"].astype(str)
    c = c.sort_values("img_per_s")
    fig, ax = plt.subplots(figsize=(8, max(3.5, 0.45 * len(c) + 1)))
    ax.barh(c["label"], c["img_per_s"], color="#4C78A8")
    ax.set_xlabel("images / second")
    ax.set_title("Part 2 — CNN training throughput")
    for i, v in enumerate(c["img_per_s"]):
        ax.text(v, i, f" {v:,.0f}", va="center", fontsize=8)
    fig.tight_layout()
    out = os.path.join(FIGS, "part2_images_per_s.png")
    fig.savefig(out, dpi=150)
    print(f"  wrote {out}")
    plt.close(fig)


def part2_table(cnn: pd.DataFrame) -> str:
    g = cnn.groupby(["device_kind", "dtype", "batch"], as_index=False).agg(
        img_per_s=("img_per_s", "median"),
        step_ms=("step_ms", "median"),
        compile_s=("compile_s", "median"),
        test_acc=("test_acc", "median"),
        usd_per_epoch=("usd_per_epoch", "median"),
    )
    g["device"] = g["device_kind"].map(short_device)
    g = g.sort_values(["device", "dtype", "batch"])
    rows = ["| Device | dtype | batch | images/s | step (ms) | compile (s) | test acc | $/epoch |",
            "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _, r in g.iterrows():
        cost = "" if pd.isna(r["usd_per_epoch"]) else f"{r['usd_per_epoch']:.4f}"
        rows.append(
            f"| {r['device']} | {r['dtype']} | {int(r['batch'])} | {r['img_per_s']:,.0f} | "
            f"{r['step_ms']:.2f} | {r['compile_s']:.1f} | {r['test_acc']:.3f} | {cost} |"
        )
    return "\n".join(rows)


def environment_table(mm: pd.DataFrame, cnn: pd.DataFrame) -> str:
    frames = [d for d in (mm, cnn) if len(d)]
    if not frames:
        return "_No runs found._"
    cols = ["device_kind", "platform", "n_devices", "jax", "flax", "optax", "python", "colab_runtime"]
    both = pd.concat(frames, ignore_index=True)
    cols = [c for c in cols if c in both.columns]
    env = both[cols].drop_duplicates().sort_values("device_kind")
    header = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    rows = [header, sep]
    for _, r in env.iterrows():
        rows.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(rows)


def main() -> int:
    os.makedirs(MERGED, exist_ok=True)
    os.makedirs(FIGS, exist_ok=True)
    os.makedirs(TABLES, exist_ok=True)

    print("Loading raw CSVs from", os.path.normpath(RAW))
    mm = load_all("results_matmul")
    cnn = load_all("results_cnn")
    print(f"  matmul rows: {len(mm)}   cnn rows: {len(cnn)}")
    if len(mm):
        print("  matmul devices:", ", ".join(sorted(mm['device_kind'].unique())))
    if len(cnn):
        print("  cnn devices:   ", ", ".join(sorted(cnn['device_kind'].unique())))

    if len(mm):
        mm.to_csv(os.path.join(MERGED, "results_matmul_merged.csv"), index=False)
        part1_plot(mm)
    if len(cnn):
        cnn.to_csv(os.path.join(MERGED, "results_cnn_merged.csv"), index=False)
        part2_plot(cnn)

    # write Markdown table fragments the report can include
    with open(os.path.join(TABLES, "environment.md"), "w") as f:
        f.write(environment_table(mm, cnn) + "\n")
    if len(mm):
        with open(os.path.join(TABLES, "part1_peak.md"), "w") as f:
            f.write(part1_table(mm) + "\n")
    if len(cnn):
        with open(os.path.join(TABLES, "part2_cnn.md"), "w") as f:
            f.write(part2_table(cnn) + "\n")

    print("\nDone. Tables written to", os.path.normpath(TABLES))
    print("Paste them into report.md, or they will be picked up by build_report.py.")
    if not len(mm) and not len(cnn):
        print("\n(!) No CSVs found yet. Run the Colab notebook on each device and drop the")
        print("    downloaded results_*.csv files into colab-gpu-tpu/results/raw/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
