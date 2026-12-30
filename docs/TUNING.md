# Tuning decisions

[Seven-model release chart](../README.md#decode-tokens-per-second-original-through-v02) · [v0.1 to v0.2 changes](../CHANGELOG.md#generation-speed-compared-with-v01)

The tables below document individual trials. Settings and workloads vary.

Use one profile at a time. The reference setup shared 16 GB of VRAM with the desktop. All figures below are decode tokens/s unless indicated otherwise.

## Choosing a workload

The regression runner waits up to 40 seconds before each launch for board memory use to fall to 1,536 MiB or less. If the desktop or another application keeps it above that threshold, the runner records the blocked model in `logs/regression-*/results.json` and stops. Resume by passing the remaining model names to `regression.py --run`. A placement override applies only after launch. During benchmarking, a sampled peak above 15,850 MiB disqualifies the trial. Glimmer can terminate a server mid-request; check `guard.json` if a connection closes unexpectedly.

If the desktop is using more VRAM, try `GEMMA_RESERVE=2304 UBATCH=128 ./run.sh gemma` or `QWEN38_RESERVE=2304 ./run.sh qwen38`. Both profiles still request 1,536 MiB by default. A larger reserve can move work off the GPU and affect speed. It is a placement request, not a guarantee of available memory. Benchmark records include selected explicit placement overrides under `whole_trial.launch_overrides`.

Run `tools/native-python/bin/python runtime/tune.py MODEL` to preview the comparison. Append `--run` to measure it. Use `--documents` for verified recall latency on Compact, Qwen3.8, Inkling or Glimmer, or `--concurrent` for Glimmer's combined throughput. `--screen` stops an unpromising comparison after two launches without recommending a change.

`--max-mean-watts 220` filters stable results by mean **board** power across each whole trial, including loading, requests and cleanup. Both repeats must meet the budget. If only one setting qualifies, it can win even if slower. Missing power samples or two over-budget settings prevent a recommendation. This does not set a hardware power limit. Omit `--screen` and `--expert-cache` for this comparison.

The tuner records `identity.json` with the GPU PCI address, device ID, VRAM capacity and hashes of available engine artifacts. Glimmer fingerprints selected Python entry points; the list does not identify every runtime dependency or prove which libraries were loaded. Changes during a comparison invalidate its recommendation. Regression records a separate identity for each model. The tuner prints a one-command override; rerun `./run.sh MODEL` without it to return to the previous settings. No settings are persisted.

## v0.1 follow-up trials

Each row compares two runs per setting on the same 1,024-token generation task, in A/B/B/A order. The tuner requires a gain above 2% in both pairs and rejects runs with more than 5% drift within either setting. These are short screening trials on one machine. The Qwen4, Gemma, Glimmer and Compact comparisons overlapped host compilation.

| Model | A / B | A → B | B → A | Decision |
|---|---|---:|---:|---|
| Qwen4 | DFlash2 width 8 / 6 | 170.3 → 170.8 | 173.8 → 168.8 | Keep 8; first pair below threshold |
| Inkling | Greedy DSpark pmin 0.7 / 0.6 | 172.0 → 164.6 | 164.7 → 171.9 | Keep 0.7 |
| Gemma | MTP 4 / 3 | 190.52 → 180.04 | 182.10 → 189.29 | Keep 4 |
| Qwen3.8 | Standard / HIP adaptive kernel copy | 79.4 → 84.3 | 79.1 → 84.3 | Unstable; keep standard |
| Compact | Scratch slots 64 / 32 | 69.0 → 68.7 | 68.7 → 69.5 | Keep 64 |
| Glimmer | Chunk 512 / 1,024 | 108.51 → 108.11 | 107.99 → 107.91 | Keep 512 for generation |

Glimmer's 1,024-token chunks reduced **long-document** response time by 12.9% in a separate recall test. See the README for the preset and Compact's pinned-memory tradeoffs.

### Qwen4 35B-A3B

Caldera uses the STQ 3.000 bpw 16 GB pack with built-in drafting. DFlash2 adapts its window up to eight tokens. Automatic prefill reached about 5,550 prompt tokens/s, compared with 3,614 at a fixed 4,096 chunk, so automatic prefill stayed enabled. The 32K profile peaked near 15,880 MiB of board memory.

```bash
# Optional vision profile, 128K, about 166.8 tok/s averaged across two coding trials
STQ_VISION=1 STQ_CTX=131072 WIDTH=6 STQ_RESERVE=1536 STQ_KV=nvfp4 STQ_PLE=direct ./run.sh qwen4
```

### Inkling 2 Mini

The original IQ3_XXS file is preserved. Conversion creates a second copy with only `output.weight` changed from Q8 to Q4_K. The other 703 tensors matched in the reference conversion. The repack is lossy. DSpark uses a separate converted assistant, split execution, a vocabulary shortlist and a 0.7 probability threshold.

At 32K the original IQ3 model without a draft reached 109.2 in the dedicated engine, versus 171.5 for the tuned greedy run. Earlier IQ3 llama.cpp DSpark-4 reached 79.0. Greedy runs often spent the response budget on reasoning. The serving profile uses temperature 1, top-k 20, DRY 0.8 and low effort. With a 16,384-token client budget, four completed long requests averaged **181.8 tok/s** weighted by generation time. Four scripts and three test blocks parsed; they were not executed. This result is separate from the capped table.

```bash
INK_SPEC=32:5:p0.7 ./run.sh inkling    # greedy comparison
```

### Gemma 4 26B-A4B

`build-rdna4-mmvq.py moe` uses the pinned Ninja compile and link commands to build a separate `libggml-hip.so.1`. It selects a single wave for single-column Q4_0 and eight rows per block for two matched multi-token expert shapes. The launcher loads this overlay only for Gemma. Stock binaries remain available. With MTP-4, F16 KV averaged 191.44 versus 186.15 for Q8 and consumed about 175 MiB more. Reasoning remains enabled with a 768-token budget after a direct-answer arithmetic failure.

```bash
GEMMA_WAVES=8 GEMMA_MTP=0 GEMMA_KV=q8_0 ./run.sh gemma  # stock comparison
GEMMA_KV=q8_0 ./run.sh gemma                            # keep MTP and overlay
```

An additional packaging smoke test reused the existing Gemma binaries and weights with `run.sh` and `benchmark.py`. All five short checks passed, the MoE overlay was mapped into the running server and decode reached 193.81 tok/s for 1,024 tokens. The README retains the earlier average.

### Qwen3.8 Flash Next

The profile uses 32K, MTP-3, INT8 KV, automatic expert caching, seven pool workers and a 1,536 MiB reserve. Repeated threshold trials averaged 82.1 at 0.3 versus 82.3 at 0.5. No change justified. Disable drafting with `DEPTH=0 ./run.sh qwen38`.

### Mistral 5 Nano / NemoChonk Compact

NCX starts resident expert work early and uses DMTP-5 with lookup. Reducing scratch slots from 128 to 64 grew the hot pool from 2,749 to 2,835 slots and improved paired runs from 67.2 to 69.2. Long-prompt prefill was not validated at this setting. Reuse bonuses increased traffic and predictive prefetch covered too few bytes. These experimental policies are excluded. Compare with `NCX_SCRATCH_MAX=128 ./run.sh compact`.

### Muse Glimmer 1.5 30B

The patched ExLlamaV3 profile uses 64K cache capacity, one slot, Q6 target KV, Q4 draft KV, DFlash2 depth 15, 512-token chunks and host callbacks. HIP graphs are disabled. Two runs averaged 108.25 on the adventure prompt and 147.33 on a separate SQLite prompt. The latter is not used for the table. Fixed drafting outperformed dynamic thresholds on both tasks. The 128K profile is available via `GLIMMER_SPEC=128:15:512:q6 ./run.sh glimmer`.
