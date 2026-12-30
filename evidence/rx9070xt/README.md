# RX 9070 XT: seven single-request decode experiments

Radeon Foundry maintainer measurements on one Linux x86-64 desktop: Radeon RX 9070 XT 16 GB (gfx1201, HIP), Ryzen 7 5800X and 64 GB system RAM. The desktop shared the GPU. These are historical tuning experiments, not independent replications or guaranteed defaults.

| Experiment | Control mean | Candidate runs (decode tok/s) | Candidate mean | Evidence |
|---|---:|---|---:|---|
| [Qwen3.8 Flash Next 122B](#qwen38) | 80.10 | 81.9, 83.6 | **82.75** | [6 launches](qwen38/) |
| [Gemma 4 26B A4B](#gemma) | 193.56 | 211.535355870499, 210.48001170293554 | **211.01** | [4 launches](gemma/) |
| [Qwen4 35B A3B](#qwen4) | 160.60 | 175.7, 182.4, 176.8, 177.5 | **178.10** | [8 launches](qwen4/) |
| [Inkling 2 Mini](#inkling) | 168.20 | 174.8, 175.1 | **174.95** | [4 launches](inkling/) |
| [Mistral 5 Nano 95B](#compact) | 68.80 | 69.3, 69.3 | **69.30** | [6 launches](compact/) |
| [Muse Glimmer 1.5 30B](#glimmer) | 101.38 (development script) | 101.85, 101.19 (main script) | **101.52** | [4 launches](glimmer/) |
| [Nemotron 3.5 Bolt REAP50](#bolt) | 56.57 | 92.06872, 98.37974 | **95.22** | [6 launches](bolt/) |

The [five follow-up launches](repeats/) below document the exact Qwen3.8 overrides and Gemma layer placement. Their results are separate from the historical means. Four passed the desktop memory guard; the excluded Gemma launch is also retained.

## Stability runs

Six additional maintainer launches on the same desktop bring the package to 49 records. Each row describes three consecutive launches of one selected configuration. The median is the middle launch rate after sorting. Means use the full recorded precision. These runs used different settings from the earlier follow-ups; the differences cannot establish the effect of any single change.

| Profile | Decode tok/s in launch order | Median | Mean | Peak board MiB in launch order |
|---|---|---:|---:|---|
| Gemma Q8_0 KV | [202.3664](repeats/gemma-q8-1.json), [202.7928](repeats/gemma-q8-2.json), [202.2827](repeats/gemma-q8-3.json) | 202.37 | 202.48 | 15,795 / 15,568 / 15,554 |
| Qwen3.8 MTP-4 | [81.3](repeats/qwen38-mtp4-1.json), [84.7](repeats/qwen38-mtp4-2.json), [82.3](repeats/qwen38-mtp4-3.json) | 82.30 | 82.77 | 15,452 / 15,447 / 15,431 |

After [setup](#reproduction), run one profile at a time from the repository root. Start a new server for each measurement, wait for readiness and run the client commands once in a second terminal. Stop the server and let VRAM return to idle before repeating. Use an otherwise quiet machine. Each run used one request at a time, temperature 0 and seed 42. All 30 short checks and 12 Qwen document probes passed. Each adventure request produced 1,024 tokens including any reasoning. Decode excludes prefill; generated code was ungraded.

**Gemma:** [RDNA Boosts](#gemma), 8K context. Build once with `bash build-llama boosts`. For placement logging the test copy of `run.sh` added `-lv 4` immediately after `exec "$server"` in the Gemma command.

```sh
GEMMA_ENGINE=boosts-adaptive GEMMA_MTP=4 GEMMA_KV=q8_0 GEMMA_CTX=8192 GEMMA_RESERVE=1536 UBATCH=256 ./run.sh gemma
# Second terminal
python3 benchmark.py
```

The logs show 31/31 target and 5/5 assistant layers offloaded, with CPU-mapped buffers and no reported ROCm_HostMap model buffers. The smallest sampled margin below the 15,850 MiB desktop guard was just 55 MiB. Sampling can miss peaks. Earlier microbatch-128 screens at 8K Q8 and 4K F16 exceeded the guard with higher initial desktop use. The [F16 repeat](#gemma) with a 2,304 MiB reserve averaged 90.41 tok/s with different placement.

**Qwen3.8:** [Strata HIP](#qwen38), 32K context limit, INT8 KV. Run the prefix probes before the benchmark on every launch.

```sh
QWEN38_CHECKPOINT=4096 QWEN38_CHUNK=4096 QWEN38_RESERVE=1536 DEPTH=4 QWEN38_PMIN=0.5 ./run.sh qwen38
# Second terminal
python3 prefix_bench.py --half 2048
python3 benchmark.py
```

The GPU cached experts backed by host memory. The workload was warm, with no concurrent compilation and less than 32K context occupied. Trials during compilation were highly variable and excluded from this selected series. The [MTP-3 repeat](#qwen38) averaged 76.45 tok/s. Neither series measures a cold start.

## What was timed

Each of the 38 historical launches served a single request at a time, temperature 0, seed 42 except Glimmer (no explicit seed). All 38 adventure requests reached 1,024 generated tokens. Output may include reasoning. No generated program was executed or graded. Qwen3.8, Gemma and Qwen4 ran the [five short checks](../../runtime/prompts.py) then adventure; all 90 short checks passed. Qwen3.8 also ran four prefix probes first. Additional workloads are described below. The common adventure prompt was:

> Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.

Rates exclude prefill. Use `timings.predicted_per_second` except for Inkling (`usage.response_token/s`) and Glimmer (`usage.completion_tokens_per_sec`). Average the `adventure` rates equally across launches of the same variant; round only at the end. `wall_tok_s` includes prompt processing and client overhead. Context sizes below are configured limits. Different tokenizers and generated answers limit comparisons across models.

Each numbered JSON contains per-request measurements and matching engine excerpts. The four additional profiles include original numeric API fields under `raw` and sampled whole-board peaks including desktop use. `check: null` means ungraded. File order is launch order within each comparison. The export omits local paths, identifiers, generated messages, unrelated tasks and other log lines. These are sanitized extracts. Hashes protect the published files from changes; they do not independently establish provenance. From this directory:

```sh
sha256sum -c SHA256SUMS
python3 verify.py
```

## Reproduction

Use the checkout containing this directory for the public equivalents of the development launchers. See [host prerequisites](../../README.md), [model revisions and hashes](../../runtime/models.tsv) and [engine pins](../../runtime/engines.tsv). In a fresh checkout, select one profile and review the download plan first:

```sh
profile=qwen4  # or gemma, qwen38, inkling, compact, glimmer. For Bolt see below.
./setup.sh "$profile" --plan
./setup.sh "$profile"
./setup.sh "$profile" --verify
```

Run one server at a time from the project root. For the first three models run `python3 benchmark.py` in another terminal after load (additional Qwen3.8 step below). For the other four follow their individual instructions. Save the JSON and stop the server before the next launch. Monitor board memory: stop if use exceeds 15,850 MiB. Historical settings can exceed this limit on a busier desktop. Changing reserve or placement creates another experiment.

## Qwen38

Qwen3.8 Flash Next 122B GSQ-RCO IQ2_XS, Strata engine 0.1.84 from v0.2.34, 32,768 context, INT8 KV, MTP-3, minimum probability 0.5, seven pool workers and 1,536 MiB reserve. The full model does not fit in VRAM. Experts use a GPU cache backed by mapped files and the host OS page cache.

```sh
# Terminal 1: closest documented pool configuration
STRATA_CKPT_POOL=1 QWEN38_RESERVE=1536 QWEN38_PMIN=0.5 ./run.sh qwen38
# Terminal 2, in order
python3 prefix_bench.py --half 2048
python3 benchmark.py
```

Order: base, native embedding, checkpoint pool, checkpoint pool, native embedding, base. The embedding runs are separate from both means. The engine excerpts show pool use. The historical environment overrides were not fully retained; this command enables the pool but cannot establish an identical setup. The engine can also pool by default. The API reports 1,024 completion tokens; the engine logs internal segments separately. Use the API rate, not a single segment. The control moved from 78.0 to 82.2 tok/s, exceeding 5% drift. **No reliable speedup attribution.** The 73.8 tok/s desktop check was a different run.

### Recorded repeat

76.45 tok/s decode (69.9, 83.0) across two fresh 32K launches with chunk and checkpoint interval set to 4,096. Each launch ran four document probes before the short checks. Board peaks: 15,601 and 15,416 MiB.

```sh
QWEN38_CHECKPOINT=4096 QWEN38_CHUNK=4096 QWEN38_RESERVE=1536 DEPTH=3 ./run.sh qwen38
# Second terminal, after load
python3 prefix_bench.py --half 2048
python3 benchmark.py
```

The model exceeds VRAM. The GPU expert cache uses mapped files backed by host memory. The two rates varied substantially. Use this repeat for the fully specified configuration; the earlier 82.75 tok/s figure has incomplete environment records. Neither establishes a causal speedup.

## Gemma

Gemma 4 26B A4B IT QAT Q4_0 with Q4_0 assistant, [RDNA Boosts r595](../../runtime/build-llama) `6447e29982630499502115dcbd9c6bc3d7ad1b9c`, 8,192 context, F16 KV, Flash Attention, microbatch 256, adaptive MTP ceiling four. Automatic fit, 1,536 MiB target. The target weights fit the nominal board capacity; the retained log does not establish full GPU residency of every layer and the assistant. Host placement can vary. A later desktop repeat exceeded the guard.

```sh
bash build-llama boosts
# A: Foundry default HIP engine, fixed MTP
GEMMA_ENGINE=default GEMMA_MTP=4 GEMMA_KV=f16 ./run.sh gemma
# B: optional engine and adaptive MTP
GEMMA_ENGINE=boosts-adaptive GEMMA_MTP=4 GEMMA_KV=f16 GEMMA_RESERVE=1536 UBATCH=256 ./run.sh gemma
```

Confirmation order A/B/B/A after screening. Both engine and speculation policy change. This comparison cannot isolate the contribution of adaptive speculation alone. The earlier 204.22 tok/s result came from a separate session.

### Recorded repeat

90.41 tok/s decode (88.36036, 92.45543 rounded) across two fresh 8K launches at 2,304 MiB reserve. Board peaks: 14,951 and 14,947 MiB. These runs used the RDNA Boosts adaptive engine, F16 KV and microbatch 256.

```sh
bash build-llama boosts
GEMMA_ENGINE=boosts-adaptive GEMMA_MTP=4 GEMMA_KV=f16 GEMMA_RESERVE=2304 UBATCH=256 ./run.sh gemma
# Second terminal, after load
python3 benchmark.py
```

Hybrid placement: the engine reported 31/31 target and 5/5 assistant layers offloaded, but the target also had about 2 GiB of ROCm_HostMap buffers. Layer counts alone overstate VRAM residency. To capture the same detail, insert `-lv 4` after `exec "$server"` in the Gemma command in a disposable copy of run.sh. A separate 1,536 MiB trial reached 203.56 tok/s but peaked at 15,876 MiB and was excluded by the 15,850 MiB guard. The historical 211.01 tok/s tuning mean lacks these placement records; it is a separate result.

## Qwen4

Qwen4 35B A3B STQ 3.000 bpw Basalt, Caldera `f2e975e75c55c5888cceed6604e79fa7086ad757`, 32,768 context, DFlash2 width 8, text only, 1,536 MiB reserve. Hybrid placement: the first learned run reported 12.3 GiB of weights on GPU and 1.8 GiB in RAM. Caldera uses the label `cuda0` for this HIP device. The tested profile did not place all weights in VRAM.

First train a fresh profile once with `STQ_PROFILE=learn STQ_RESERVE=1536 ./run.sh qwen4`. In a second terminal run the following, then stop the learning server normally to save the profile. Use the same saved profile for all B launches.

```sh
python3 - <<'PY'
from benchmark import request
model = request('models')['data'][0]['id']
for text in ('Implement a streaming CSV pivot table utility in Python with tests.',
             'Write a dependency graph topological sorting module in Python and unit tests.',
             'Build a Python package for computing rolling percentiles on temperature measurements.'):
    result = request('chat/completions', dict(model=model, temperature=0, seed=42,
                     max_tokens=1024, messages=[dict(role='user', content=text)]))
    print(result['usage']['completion_tokens'])
PY
```

```sh
# A: automatic placement
STQ_PROFILE=off STQ_RESERVE=1536 WIDTH=8 ./run.sh qwen4
# B: learned placement
STQ_PROFILE=use STQ_RESERVE=1536 WIDTH=8 ./run.sh qwen4
```

Order B/A/A/B then A/B/B/A. The coding prompt was held out of learning. The generated programs differed. Short end-to-end throughput declined 4.3% in the broader [comparison](../../docs/OPTIMIZATIONS.md). Automatic placement remains the default.

## Inkling

Inkling 2 Mini AD IQ3_XXS with Q4_K output head and DSpark draft. SaloQT `48cd5b2c`, HIP, 32,768 context, chunk 1,024, high effort and greedy decoding. The token embedding used 0.49 GB pinned host memory; the model did not reside entirely in VRAM. Whole-board peak: 15,028 MiB. Reproduce through adventure with:

```sh
python3 ie-bench.py 32:5:p0.7:verify 32:6:p0.7:verify 32:6:p0.7:verify 32:5:p0.7:verify
```

The development harness also asked a SQLite question after adventure, before the exact-count and context probes. Both coding requests exhausted the budget on reasoning. Greedy depth 6 won here; the [sampled comparison](../../docs/OPTIMIZATIONS.md) favored depth 5.

## Compact

Mistral 5 Nano 95B A7B / NemoChonk [Compact](https://huggingface.co/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata), 2.92 bpw experts, mixed precision trunk, DMTP-5. Strata NCX `1503ce9f`, HIP, 8,192 context, 64 scratch slots. Hybrid: 7.54 GiB GPU expert pool and 30.48 GiB pinned host RAM. Order: stock, 1,024, 2,048, 2,048, 1,024, stock. The development prototype temporarily borrowed 692 slots at 2,048. The published overlay implements that path. The separate launcher check reached 68.9 tok/s.

```sh
python3 build-compact-pool.py
RF_MTP_POOL=1 NCX_SCRATCH_MAX=64 RF_COMPACT_RESERVE=1536 ./run.sh compact
# Second terminal after load
python3 evidence/rx9070xt/replay.py compact
```

The document check followed the five short checks, before adventure. Warm document time fell from 4.842 to 3.149 seconds. Historical board peaks were 15,914–15,916 MiB, above the current guard. Use a higher reserve if needed; label such repeats separately. The 1,024 intermediate setting is historical. Omit `RF_MTP_POOL` for stock.

## Glimmer

Muse Glimmer 1.5 30B EXL3 3.0 bpw with mixed 4.0 bpw DFlash2-15 assistant, ExLlamaV3 `603c31c4`, TabbyAPI `d6c644d4`, RDNA4 recipes `d6d4d913`, 65,536 context, Q6 target KV, Q4 draft KV, low effort. The language model ran on one GPU; draft selector codebooks used pinned RAM and vision was configured for CPU offload. Peak 15,189 MiB. No concurrent requests.

```sh
GLIMMER_VERIFY=1 RF_EXL_SLOTS=1 python3 glimmer-bench.py 64:15:1024:q6
```

Main/development/development/main compared two harness revisions on the same installed engine. Both gave identical text in all four launches. The reported main-script mean is below the earlier 108.25 tok/s run. Use the server's completion rate, since the separately reported rounded timings differ slightly.

## Bolt

Nemotron 3.5 Bolt REAP50 IQ2_XXS (74B parent, 40.94B stored tensor elements), llama.cpp `18e1bd7e` HIP, 8,192 context, microbatch 128, Q8_0 KV and Flash Attention. Experts in the first four layers ran on CPU. LiLiCorr depth 4 peaked at 15,575.65 MiB including desktop. See [Bolt setup](../../docs/BOLT.md) for local weights, prerequisites and file hashes. Their upstream provenance remains unconfirmed.

```sh
BOLT_DIR=/path/to/ggufs BOLT_DEPTH=4 BOLT_CPU_MOE=4 ./run.sh bolt
# Second terminal after load
python3 evidence/rx9070xt/replay.py bolt
```

Launch order 4/2/0 then 0/2/4. Five short checks preceded SQLite and adventure. All 30 short checks passed. After adventure the first three launches also ran a count to 150 and a long recall probe. All three counts hit the 1,024-token cap and failed; all three recall checks passed. The replay ends at adventure. The 56.57 control holds placement fixed; the separate chart baseline used different settings.
