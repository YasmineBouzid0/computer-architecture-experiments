# Comparing GPUs and TPUs on Google Colab

**Computer Architecture — November experiment**

**Repository:** https://github.com/YasmineBouzid0/computer-architecture-experiments

> **Status:** All three parts are complete on a free-tier **T4 GPU** and **TPU v5e-1**.

---

## 1. Environment
Every run records its accelerator, `jax.devices()`, library versions and Colab
runtime (printed by the notebook's first cell, collected automatically):

| device_kind | platform | n_devices | jax | flax | optax | python | colab_runtime |
|---|---|---|---|---|---|---|---|
| TPU v5 lite | tpu | 1 | 0.11.2 | 0.12.12 | 0.2.9 | 3.13.18 | release-colab-external-images_20261118-060058_RC00 |
| Tesla T4 | gpu | 1 | 0.11.1 | 0.12.12 | 0.2.9 | 3.13.16 | release-colab-external-images_20261118-060058_RC00 |

**`jax.devices()` output** (printed by the first cell each run): the T4 reports
`[CudaDevice(id=0)]` and the v5e reports `[TpuDevice(id=0, process_index=0,
coords=(0,0,0), core_on_chip=0)]`. **Part 3** adds the Keras stack: **Keras 3.15.1**,
**KerasHub 0.33.0** (JAX backend), on the T4.

The required pair is **T4 GPU** (NVIDIA Turing, 15 GB, fp16 tensor cores, **no native
bf16**) and **TPU v5e-1** (single Google TPU v5e chip, 16 GB HBM). Both are free-tier.
`jax.device_count()` is **1** on the TPU — expected, because Colab TPUs are now
single-chip; older `jax.pmap`-over-8-cores tutorials do not apply.

## 2. Method
- **Matmul (Part 1).** Time `n×n` matmul for `n ∈ {1024, 2048, 4096, 8192}` in three
  numeric modes (`fp32-highest`, `fp32-default`, `bf16`). The first call is timed
  **separately** (it includes XLA tracing + compilation) and excluded from the steady
  state. We then run one warm-up and report the **median of 10 timed iterations**, each
  guarded by `jax.block_until_ready()` so we measure the device doing the work, not
  asynchronous dispatch. Throughput is `2·n³ / time`; we report % of the vendor's dense peak.
- **CNN (Part 2).** A 3-block CNN on CIFAR-10 (Flax NNX), crossed over precision
  {fp32, bf16} × batch {128, 512}, 5 epochs. The first step (compile) is timed
  separately; steady-state epoch time is the **median of epochs 1…4** (epoch 0 dropped).
  **The whole dataset lives on the accelerator and batches are gathered inside the jitted
  step**, so the measurement isolates the accelerator from Colab's CPU input pipeline.
  *What this leaves out:* real-world host→device transfer, `tf.data` / augmentation cost
  and disk I/O — a production pipeline would be bottlenecked by those on cheap
  accelerators, so our numbers are an upper bound on the compute side.
- **Gemma LoRA (Part 3).** `gemma3_instruct_1b` (Gemma 3 1B instruction-tuned) fine-tuned
  with **LoRA rank 4** via Keras 3 / JAX backend and KerasHub's `Gemma3CausalLM`. Training
  set: **1000** Databricks-Dolly-15k examples, **seq_len 256, batch 1, 1 epoch**, AdamW at
  lr 5e-5. We record epoch time, per-step time, peak device memory, and generations
  before vs. after fine-tuning. With a single epoch, that epoch necessarily includes XLA
  compilation, so compile and steady-state cannot be separated here.
- **Changed from defaults:** nothing numeric for Parts 1–2 — the notebook was run as
  written on each accelerator (the only edit was a setup cell that force-upgrades
  Flax/Keras/KerasHub while **pinning** the JAX/jaxlib stack, so the upgrade cannot
  silently swap in a CPU build; see §3). For Part 3 we also had to adapt the data pipeline
  to Gemma 3's preprocessor (it takes a `{"prompts","responses"}` dict, not concatenated
  strings) and bypass Colab's built-in kagglehub mount (§3).

## 3. Problems encountered and how we fixed them
All four of these were hit and resolved (or documented) during the real runs:

1. **`ImportError: cannot import name 'mutable_array'` on `from flax import nnx`.**
   Colab's *pre-installed* Flax was older than the JAX on the runtime, so NNX's import
   path failed. *Fix:* a setup cell that force-**upgrades** `flax`/`optax`.
2. **Silent fall-back to CPU → wrong-hardware results.** A plain `pip install -U flax`
   let pip also pull a **CPU-only** `jaxlib`, which replaced Colab's accelerator build;
   `device_kind` then read `cpu` and the numbers were meaningless. *Fix:* the setup cell
   now **pins `jax`/`jaxlib`/CUDA/libtpu** to the versions already present so the Flax
   upgrade cannot move them, and it **hard-stops** (`raise SystemExit`) if the runtime is
   CPU-only, so bad data can't be collected by accident.
3. **"Cannot connect to GPU/TPU backend — usage limits."** Free-tier accelerators are
   rationed; after a few runs both GPU and TPU were temporarily blocked. *Fix:* wait for
   the quota to reset (hours), or use a fresh account; the analysis script **merges**
   whatever CSVs are present, so the T4 and TPU runs can be collected hours apart.
4. **The CNN "wouldn't train" on the TPU — it was silently training on garbage data.**
   On the TPU the CNN's accuracy sat at **≈0.10 (random guessing)** across every
   precision/batch config, while identical code reached ~0.73 on the T4. The initial
   suspicion was an XLA:TPU interaction with the Flax-NNX training loop, but the real cause
   was upstream of training: the `keras.datasets` CIFAR-10 download **failed on the TPU
   runtime** and the data cell **silently fell back to random synthetic arrays**, which are
   unlearnable by construction — so the loss correctly stayed at `ln 10 ≈ 2.303`. The
   optimizer and model were never at fault; the inputs were noise. *Fix:* the data cell now
   (a) tries `keras.datasets`, (b) falls back to a **direct download** of
   `cifar-10-python.tar.gz` from Toronto and parses the pickled batches itself, and (c)
   **`assert`s `DATA_SRC != "synthetic"`** so a silent fallback can never be benchmarked
   again. After the fix the TPU trains to the **same ~0.67–0.74 accuracy as the T4** (§4.2).
   The broader takeaway is to verify the input data source before attributing a training
   failure to the accelerator.
5. **Gemma download 403 (Part 3).** Several layers had to line up: (a) accept the Gemma
   license on Kaggle with the account whose API key you use; (b) Colab's *built-in*
   kagglehub mount (`172.28.0.1:8011`) authenticates with its own unlinked account and
   returned 403 even after consent — fixed by setting `DISABLE_COLAB_CACHE=1` to force the
   normal API path; (c) the real blocker was that the `KAGGLE_USERNAME`/`KAGGLE_KEY`
   environment variables were simply **empty** (`KEY set: False`) because the Colab Secrets
   weren't wired in — fixed by loading a legacy `kaggle.json` token. Only once the key was
   actually present did the weights download.
6. **Gemma 3 preprocessor data format (Part 3).** `Gemma3CausalLM` expects training data as
   a `{"prompts": [...], "responses": [...]}` dict (it builds the chat sequence and masks
   the prompt internally); feeding it concatenated strings raised
   `TypeError: ... got 'prompts'`. Fixed by splitting each Dolly example into separate
   prompt/response fields.

## 4. Results

### 4.1 Part 1 — matmul

![Matmul TFLOPS vs n](../figures/part1_tflops_vs_n.png)

**Peak achieved TFLOPS and % of peak:**

| Device | Mode | Best n | Peak achieved TFLOPS | % of peak |
|---|---|---:|---:|---:|
| T4 (GPU) | bf16 | 2048 | 5.02 | 7.7% |
| T4 (GPU) | fp32-default | 2048 | 5.11 | 63.1% |
| T4 (GPU) | fp32-highest | 4096 | 4.03 | 49.8% |
| v5e-1 (TPU) | bf16 | 8192 | 178.08 | 90.4% |
| v5e-1 (TPU) | fp32-default | 8192 | 157.10 | — |
| v5e-1 (TPU) | fp32-highest | 8192 | 31.04 | — |

(% of peak is blank where no vendor fp32 figure is published for the TPU MXU.)

### 4.2 Part 2 — CNN training
**Images/s, step time, compile time, test accuracy:**

| Device | dtype | batch | images/s | step (ms) | compile (s) | test acc | $/epoch² |
|---|---|---:|---:|---:|---:|---:|---:|
| T4 (GPU) | bf16 | 128 | 45,177 | 2.83 | 4.9 | **0.738** | 5.6e-5 |
| T4 (GPU) | bf16 | 512 | 46,115 | 11.10 | 4.8 | **0.670** | 5.5e-5 |
| T4 (GPU) | fp32 | 128 | 43,632 | 2.93 | 7.3 | **0.734** | 5.9e-5 |
| T4 (GPU) | fp32 | 512 | 47,416 | 10.80 | 5.0 | **0.668** | 5.4e-5 |
| v5e-1 (TPU) | bf16 | 128 | 32,286 | 3.96 | 4.9 | **0.739** | 7.9e-5 |
| v5e-1 (TPU) | bf16 | 512 | 110,097 | 4.65 | 5.6 | **0.666** | **2.3e-5** |
| v5e-1 (TPU) | fp32 | 128 | 32,281 | 3.97 | 4.5 | **0.732** | 7.9e-5 |
| v5e-1 (TPU) | fp32 | 512 | 92,324 | 5.55 | 4.2 | **0.668** | 2.8e-5 |

Both devices now converge to the **same ~0.67–0.74 accuracy**, confirming the training
code is correct on both back-ends. (The earlier TPU runs showed ≈0.10 because CIFAR-10
silently fell back to synthetic data on the TPU runtime — see §3.4; that is fixed.) Two
real effects remain: (i) **larger batch → lower accuracy** on *both* devices (fewer
optimizer steps in a fixed 5 epochs), and (ii) the TPU's throughput lead only appears at
**batch 512** (110k vs 46k img/s ≈ 2.4×); at **batch 128 the TPU is slower** than the T4
(32k vs 45k), because a small batch underfills the MXU and per-step launch overhead
dominates.
² **Cost per epoch is illustrative.** Both devices ran on the **free tier, so the actual
cost was $0**. The figures use Colab's pay-as-you-go price (**$9.99 / 100 compute units ≈
$0.10/CU**) and a consumption of **≈1.84 CU/hr** (the T4's Resources-panel rate; the exact
per-run rate was not recorded, so the same rate is applied to both devices as a common
yardstick). With ~1-second epochs the per-epoch cost is tiny and simply **tracks epoch
time**, so the cheapest config is the fastest one (TPU @ batch 512).

![CNN throughput](../figures/part2_images_per_s.png)

### 4.3 Part 3 — Gemma LoRA
LoRA rank-4 fine-tune of Gemma 3 1B on 1000 Dolly examples (seq_len 256, batch 1, 1 epoch):

| Device | seq_len | batch | examples | epoch (s)¹ | step (ms) | peak mem (GB) |
|---|---:|---:|---:|---:|---:|---:|
| T4 (GPU) | 256 | 1 | 1000 | 372.4 | 372.4 | 10.5 |
| **v5e-1 (TPU)** | 256 | 1 | 1000 | **46.6** | **46.6** | **6.4** |

→ **The TPU is 8.0× faster** (46.6 s vs 372.4 s per epoch) **and used less memory**
(6.4 GB vs 10.5 GB). ¹ Each single epoch includes XLA compilation (≈1000 steps).
**Data note:** on the *T4* row the notebook's auto-logged `n_examples`/`steps_per_epoch`
printed `2` because of a `len(dict)` quirk in one logging line; the true values
(1000 examples / 1000 steps) are shown here and the epoch/fit/memory numbers were
unaffected. The TPU run (made with the corrected notebook) logged `1000` directly.

**Before vs. after fine-tuning.** On **both** devices, fine-tuning visibly shortened and
sharpened the answers (Dolly's responses are terse, and the model picked that up). For
example (identical before/after behaviour on T4 and TPU):

> **"Give me three tips for visiting Kyoto."**
> *Before* — a long multi-paragraph reply with headers and sub-bullets (~200+ tokens).
> *After* — a clean three-item list: *"1. Visit the Fushimi Inari Shrine … 2. Visit the
> Golden Pavilion … 3. Visit the Arashiyama Bamboo Grove."*

> **"What is the difference between a GPU and a TPU?"**
> *Before* — a long structured essay. *After* — one compact paragraph: *"GPUs are designed
> for parallel processing, while TPUs are designed for matrix multiplication."*

(The 1B model answers *"speculative execution"* incorrectly both before and after — it
confuses it with financial speculation — a known small-model hallucination limitation.)
Full transcripts: `results/raw/samples_Tesla_T4.txt` and `results/raw/samples_TPU_v5_lite.txt`.

## 5. Analysis

**Part 1 questions.**
1. *How large must n be to approach steady-state throughput, and why are small matmuls
   inefficient?* — Small matmuls are **memory/latency-bound**: arithmetic intensity
   (FLOPs per byte moved) grows with `n`, so only large `n` keeps the MXU/tensor cores
   fed. The **T4** essentially plateaus by **n ≈ 2048** (fp32-default peaks at 5.11
   TFLOPS there). The **TPU keeps climbing all the way to n = 8192**, where bf16 finally
   reaches 178 TFLOPS (90% of peak) — its much larger MXU needs much larger matrices to
   saturate. Below these sizes, kernel-launch and memory latency dominate.
2. *first_call_s vs median_s?* — The first call is XLA trace + compile + one execution;
   the median is pure steady-state execution. The gap is dramatic, especially on the TPU:
   at n = 4096, first/median ≈ **7×** on the T4 (248 ms vs 34 ms) but **≈ 600–1200×** on
   the TPU (e.g. fp32-highest 5731 ms vs 4.7 ms). XLA ahead-of-time compilation is a large
   fixed cost that must be amortised — which is exactly why it is excluded from the steady state.
3. *On the TPU, why do fp32-default and bf16 perform alike while fp32-highest is slower?*
   — The TPU MXU multiplies in **bf16**. `fp32-default` is a single bf16 pass (≈ bf16
   speed: 157 vs 178 TFLOPS at n = 8192), while `fp32-highest` emulates true fp32 with
   **several** bf16 passes — here **≈ 5.1× slower** (31 vs 157 TFLOPS), consistent with
   the expected 3–6 passes. (We did not dump the output arrays, so we report the timing
   signature of the precision modes rather than their elementwise numerical differences.)
4. *Fraction of peak, and the roofline link.* — Large matmul is the **highest-arithmetic-
   intensity** workload, so it should sit closest to peak on the roofline, and it does:
   the TPU reaches **90% of bf16 peak** and the T4 **63% of fp32 peak**. The T4's bf16
   figure is only **7.7%** of its *bf16* peak — because the T4 has **fp16**, not bf16,
   tensor cores, so bf16 is emulated. This is a hardware fact, not an inefficiency in our code.

**Part 2 questions.**
1. *Rank by images/s and by cost/epoch — do they agree?* — By raw images/s the **TPU
   leads at batch 512** (92k–110k vs the T4's ~47k ≈ 2.4×) but **trails at batch 128**
   (32k vs 45k), so the ranking is **batch-dependent, not device-dependent**. The
   **cost-per-epoch ranking agrees with the throughput ranking** (both ran free at $0; the
   illustrative PAYG figures in §4.2 simply scale with epoch time, so TPU @ batch 512 is
   cheapest at ~2.3×10⁻⁵ and the slow TPU @ batch 128 is dearest at ~7.9×10⁻⁵).
   Importantly, both devices reach the **same ~0.67–0.74 accuracy**, so here the
   throughput/cost winner (TPU @ batch 512) is also a fully *usable* model — the rankings
   agree. (An earlier run showed the TPU "never learning"; that was the silent
   synthetic-data fallback, not a hardware or training limitation — see §3.4.)
2. *Batch size vs throughput; why does the TPU respond more strongly?* — The TPU's
   systolic MXU must amortise weight loading across the batch, so it is starved at small
   batch: **128 → 512 gives ≈ 2.9× (fp32) / 3.4× (bf16)** on the TPU, versus only
   **≈ 1.0–1.1×** on the T4, which is already near its modest ceiling. The TPU is built
   for large batches; the GPU is comparatively batch-insensitive here.
3. *Does bf16 change accuracy after equal epochs? Does it change T4 speed?* — On the T4,
   **accuracy is essentially unchanged** (fp32 0.734 vs bf16 0.738 at bs 128; 0.668 vs
   0.670 at bs 512) and **speed barely moves** (43.6k → 45.2k img/s) — because the T4 has
   no native bf16 path, so "bf16" buys little. On the **TPU**, bf16 and fp32 likewise reach
   the same accuracy (0.739 vs 0.732 at bs 128; 0.666 vs 0.668 at bs 512) but bf16 is
   **faster at large batch** (110k vs 92k img/s at bs 512), because the TPU *does* have a
   native bf16 MXU path — the opposite of the T4.
4. *Does the CNN reach a higher or lower % of peak than matmul? What limits it?* —
   **Lower.** The CNN interleaves low-intensity, memory-bound work — small 3×3 convs,
   max-pooling, ReLU, the Adam optimizer and the per-step gather — with the dense matmuls,
   dragging the effective utilisation well below the pure-matmul numbers of Part 1. It is
   limited by memory bandwidth and kernel overhead, not raw FLOPs.

**Part 3 comparison.** Measured: one LoRA epoch over 1000 examples took **46.6 s on the
v5e-1 TPU vs 372.4 s on the T4 — the TPU is 8.0× faster** — and the TPU peaked at only
**6.4 GB vs 10.5 GB**. **Is this gap similar to Part 2's CNN?** No — it is **much larger**
(≈8× here vs ≈2.4× for the large-batch CNN — and at small batch the CNN gap even reverses
in the T4's favour). This is the
sharpest architecture result in the experiment, and it is consistent once you look at the
*workload*, not the batch size:

- A **1-billion-parameter transformer's** forward/backward is dominated by **large dense
  matmuls** — the attention and MLP projections over all 256 sequence positions. That is a
  **high-arithmetic-intensity** workload, exactly the TPU MXU's wheelhouse (cf. Part 1,
  where the TPU hit 90% of bf16 peak on big matmuls while the T4 managed only ~5 TFLOPS).
- **Precision compounds it:** Keras/JAX runs these matmuls in **bf16 on the TPU's native
  MXU**, whereas the **T4 has no bf16 tensor path** and falls back to its much slower fp32
  units — so the T4 is penalised twice on exactly this kind of work.
- The small **CNN** (tiny 3×3 convs, low intensity) saturates *neither* device, so its gap
  is small; the **transformer saturates the TPU and starves the T4**, so the gap is large.
  Note that although LoRA trains only the tiny rank-4 adapters, the full 1B model still runs
  forward and backward each step, so per-step cost is set by those big matmuls — not the
  adapter update. *(This overturns a naïve "batch-1 ⇒ low intensity ⇒ small gap" guess: at
  seq 256 the per-step matmuls are already large.)*
- **Memory:** the TPU's lower 6.4 GB peak (vs 10.5 GB) is consistent with bf16 activations
  on the TPU vs fp32 on the T4; both fit comfortably (v5e 16 GB, T4 15 GB), so **no
  `seq_len`/batch reduction was needed on either device**.

**Connection to Wang, Wei & Brooks (2019),** *Benchmarking TPU, GPU, and CPU Platforms
for Deep Learning* (arXiv:1907.10701).
- *Where the 2019 conclusions still hold:* the **roofline framework still explains our
  data** — TPUs win most at **high arithmetic intensity / large batch** (our matmul and
  large-batch throughput), while small ops underutilise both devices. The TPU's need for
  large matrices/batches to approach peak is exactly their finding.
- *Where newer hardware changes the picture:* they benchmarked **8-core TPU pods**; Colab
  now exposes a **single-chip v5e-1**, so the old `pmap`-over-8-cores model no longer
  applies. And **bf16/TF32 tensor paths** on newer silicon shift the precision story —
  here the single v5e chip alone reaches 178 bf16-TFLOPS, far above the V100/TPU-v2 era,
  while the T4's lack of a bf16 path (a Turing-generation limit) shows the GPU side is not
  uniformly improved.

---

### Deliverables checklist
- [x] `results/merged/results_matmul_merged.csv`, `results_cnn_merged.csv`
- [x] `results/merged/results_gemma_merged.csv` + `samples_Tesla_T4.txt` + `samples_TPU_v5_lite.txt` _(T4 + TPU)_
- [x] `figures/part1_tflops_vs_n.png`, `figures/part2_images_per_s.png`
- [x] This report exported to `report.pdf`
