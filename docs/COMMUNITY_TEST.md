# Local AMD community benchmark

From a Linux checkout run `./community-test.sh`. The menu is interactive; noninteractive runs require an explicit tier. Use a normal account. No automatic uploads. The shell inventory works without Python; inference uses Python 3.11+ and fresh managed builds require the [Python 3.12 setup prerequisites](../README.md#1-prepare-linux).

| Command suffix | Model | Model bytes (decimal) | Launches | Free VRAM preflight |
|---|---|---:|---:|---:|
| `hardware` | Local inventory only | 0 | 0 | — |
| `quick` | SmolLM2 135M | 105.45 MB | 1 | 1024 MiB |
| `basic` | Qwen2.5 0.5B | 491.40 MB | 3 | 1536 MiB |
| `standard` | Qwen3 1.7B | 1.28 GB | 3 | 3072 MiB |
| `extended` | Qwen3 1.7B | 1.28 GB | 10 | 3072 MiB |

These thresholds are conservative estimates. No claim of support follows from detection alone. Close other compute workloads and stop services on port 8081. Allow extra disk for engine dependencies. A missing engine or model prompts for setup; `--offline` requires existing local files.

```bash
./community-test.sh hardware
./community-test.sh standard
./community-test.sh extended --offline
```

The managed path uses the validated RX 9070 XT and pinned llama.cpp build. Other AMD users can opt into a local experiment with **one** AMD GPU and a trusted HIP build for their architecture. Use an absolute executable path. This runs that executable as your account. No automatic build, architecture spoofing or driver change is performed by this path.

```bash
./community-test.sh quick --server /absolute/path/to/llama-server
./community-test.sh standard --server /absolute/path/to/llama-server
```

Use a build compatible with llama.cpp `18e1bd7e513971330432b4d0f5b217cf5237dbc1`, including `--list-devices`, the OpenAI-compatible server and verbose placement logs. Incompatible log formats can fail verification. A community trial does not enable the production profiles. Reported executable hashes do not identify every linked library.

## Scoring and privacy

The server listens locally without authentication. Every launch starts fresh, warms up with arithmetic and generates 512 tokens at temperature zero. All models use Q4_K_M, one slot, 4096 context, Flash Attention off and 512 microbatch. A score requires full GPU offload and the expected PCI device in every server log. Compare the median engine decode rate within the same tier. Startup and prompt processing are excluded. The exact-answer check expects just `4`; an explanatory answer can fail this format check despite correct arithmetic. See [the reference protocol](../evidence/reference/README.md).

Review `logs/community-*/report.json` and `report.md` before sharing. Raw server logs can include paths or prompts; keep the rest of the folder private. The reports omit generated text, hostnames, user names, GPU serials and PCI addresses. Only a completed run produces a summary.

## Adaptive runs and stability

These two local modes use `rf-adaptive-v1`. Keep them separate from the fixed HIP scores above.

```bash
./community-test.sh optimized --offline
./community-test.sh optimized --offline --vulkan-server /absolute/path/to/llama-server
./community-test.sh stability --minutes 15 --offline
./community-test.sh stability --backend hip --minutes 30 --model qwen05 --offline
```

Install a reference engine and weights first (for example, `./setup.sh qwen17`). The managed HIP server is limited to the validated RX 9070 XT. `--server` supplies an experimental HIP executable; `--vulkan-server` supplies a Vulkan executable. Only supply trusted local binaries. Automatic selection compares available engines; `--backend hip` or `--backend vulkan` restricts the trial. No automatic driver or engine installation. One visible AMD card with readable KFD, DRM, VRAM and thermal sensors is required. The selected PCI address, layer count and context, batch, microbatch and attention settings must match the startup log.

The planner reserves at least 512 MiB or 6% of VRAM, whichever is larger. Remaining free space of 2560 MiB selects Qwen3, 1152 MiB selects Qwen2.5, and smaller budgets select SmolLM2 down to a 256 MiB floor. These are planning heuristics. Override with `--model smol|qwen05|qwen17`. The planner reduces context from 4096 to 2048, adjusts batches and moves layers to CPU under memory pressure. A startup allocation error allows one smaller retry with half the GPU layers if host memory permits. A crash or timeout gets one fresh attempt; placement mismatches and safety stops never trigger a retry. An interrupted stability run starts the full interval over on retry.

Use `--mobile` for laptops or `--shared` for integrated GPUs if automatic detection misses them. The planner recognizes BAT devices and selected integrated GFX IDs. These modes cap the working budget and require at least 3 GiB available host RAM. Connect AC power. Systems without usable dedicated VRAM counters may be refused. Other GPUs and actual mobile/APU operation need community validation.

Each candidate warms up with arithmetic, recalls an early number in a prompt filling at least half the context and generates the same 512-token response three times in a single process. Selected RDNA 3/3.5/4 targets also try Flash Attention with a smaller microbatch. Exact arithmetic, recall and repeatable output are required. SmolLM2 may return correct arithmetic in the wrong format; diagnostic timings remain available. Prefer the longest validated context, then highest median decode. This is a local screening result; it does not automatically edit presets.

Stability repeats generation for at least 15 (default), 30 or 60 minutes after screening and repeats recall at the end. The 250 ms monitor stops the server on missing required readings, loss of AC on detected batteries, VRAM above the desktop ceiling, or temperatures reaching 85 °C edge, 98 °C junction, 96 °C memory or a lower limit five degrees below reported critical temperature. The VRAM ceiling leaves 3% or 256 MiB free, whichever is greater, with an additional 15,850 MiB cap on device 0x7550. These are software checks; transient spikes can go unobserved.

Reports include prompt and decode rates, first streamed text latency, output consistency, temperatures, busy counters, clocks and estimated board energy where available. Board readings include desktop use. Energy integrates reported watts over the generation loop, including prompt processing. With at least six responses, compare medians of the first and last quarters (minimum three): speed loss above 10% or VRAM growth above 128 MiB disqualifies a recommendation. Coincident heat and falling clocks flag possible throttling. These are warning signs; they cannot establish a leak or a hardware throttle event. Failed trials can leave diagnostic reports. Only share reviewed reports.

## Review a report

```bash
python3 -B runtime/validate_report.py logs/community-TIMESTAMP/report.json
```

Substitute the actual folder. Pass multiple reports together to reject duplicate measurement sets. This offline tool checks known fields, model hashes against the pinned manifest, engine hash **format**, GPU metadata, placement counts and score arithmetic. Fixed rates are recomputed from recorded milliseconds. Adaptive reports retain rates rather than raw decode milliseconds; the reviewer checks medians, consistency counts, duration plausibility and trends. Failed or interrupted adaptive reports remain local. Keep raw logs private. Verify engine provenance, physical placement and independent launches manually before accepting any claim. A report can be fabricated; a fingerprint only identifies matching measurement data.

Review the JSON personally. Use the [reference issue template](../.github/ISSUE_TEMPLATE/reference.md) only if you agree to publish the data. Nothing is uploaded automatically. In a private review, record the printed fingerprint with the evidence link and compare against earlier submissions.

### Maintainer observations: RX 9070 XT

Qwen3 1.7B at 4096 context, three 512-token completions per screen: HIP 244.33 → 270.52 tok/s and external Vulkan 290.86 → 307.60 tok/s with attention off/512 versus on/128 microbatch. Vulkan on/128 then sustained a median **310.28 tok/s** for 901.12 seconds. All 541 outputs matched, both 2,764-token recall checks passed, peak board memory was 2,133 MiB, mean power 277 W and peak edge/junction/memory temperatures 65/89/92 °C. No warning flags. The 30- and 60-minute modes remain unverified.

Separate 2048-context HIP checks used constrained settings on this desktop, two outputs per launch. Qwen2.5 0.5B passed exact arithmetic and 1,413-token recall at 25/25 and 12/25 GPU layers (371.01 and 145.20 tok/s). SmolLM2 repeated its outputs but failed exact arithmetic format and 1,643-token recall at 31/31 and 15/31 layers (448.29 and 294.63 tok/s, diagnostic only). Batch/microbatch also changed from 512/128 to 256/64. These checks exercised fallback settings directly; they do not demonstrate physical memory exhaustion or qualify a laptop or integrated GPU.

## Separate local optimization experiment

On the RX 9070 XT, toggling `GGML_CUDA_GRAPH_OPT` from 0 to 1 with the baseline settings reduced median decode tokens/s from 366.01 to 92.37 (SmolLM2), 341.52 to 109.26 (Qwen2.5) and 231.09 to 81.35 (Qwen3). Four launches per setting, ABBA then BAAB, same 512-token workload. Leave graph overrides unset. Treat these as a separate session from the published comparison.
