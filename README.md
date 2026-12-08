# Computer Architecture — November Experiment Assignments

This repository contains two independent experiments for the Computer Architecture course.

**Repository:** https://github.com/YasmineBouzid0/computer-architecture-experiments

## 1. Meltdown and Spectre attacks
Reproduce the Meltdown and Spectre proof-of-concept attacks on a Linux system and
discuss how they work and how they are mitigated.

➡ **[meltdown-spectre/README.md](meltdown-spectre/README.md)** — the full report.

## 2. Comparing GPUs and TPUs on Google Colab
Benchmark a T4 GPU against a TPU v5e-1 (matmul microbenchmark + CNN training) and
fine-tune a Gemma language model with LoRA on both devices.

➡ **[colab-gpu-tpu/report/report.md](colab-gpu-tpu/report/report.md)** — the full report
(exported to `report.pdf` for submission).

## Repository layout
```
.
├── handouts/                     Original assignment PDFs + untouched starter notebook
├── meltdown-spectre/             Experiment 1
│   ├── README.md                 Report (renders on GitHub)
│   ├── setup/                    Environment + checker scripts
│   ├── poc/                      Build/run helpers
│   ├── logs/                     Raw command output
│   └── screenshots/              Figures for the report
└── colab-gpu-tpu/                Experiment 2
    ├── notebooks/                Starter notebook (Parts 1–2) + Gemma LoRA notebook (Part 3)
    ├── results/raw/              Per-run CSVs downloaded from Colab
    ├── results/merged/           Merged CSVs (deliverable)
    ├── analysis/                 Local merge → figures + tables script
    ├── figures/                  Generated plots
    └── report/                   report.md → report.pdf
```
