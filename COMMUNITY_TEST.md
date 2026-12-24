# Local AMD community benchmark

From a Linux checkout run `./community-test.sh`. The menu is interactive; noninteractive runs require an explicit tier. Use a normal account. No automatic uploads. The shell inventory works without Python; inference uses Python 3.11+ and fresh managed builds require the [Python 3.12 setup prerequisites](README.md#1-prepare-linux).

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

The server listens locally without authentication. Every launch starts fresh, warms up with arithmetic and generates 512 tokens at temperature zero. All models use Q4_K_M, one slot, 4096 context, Flash Attention off and 512 microbatch. A score requires full GPU offload and the expected PCI device in every server log. Compare the median engine decode rate within the same tier. Startup and prompt processing are excluded. The exact-answer check expects just `4`; an explanatory answer can fail this format check despite correct arithmetic. See [the reference protocol](evidence/reference/README.md).

Review `logs/community-*/report.json` and `report.md` before sharing. Raw server logs can include paths or prompts; keep the rest of the folder private. The reports omit generated text, hostnames, user names, GPU serials and PCI addresses. Only a completed run produces a summary.

## Separate local optimization experiment

On the RX 9070 XT, toggling `GGML_CUDA_GRAPH_OPT` from 0 to 1 with the baseline settings reduced median decode tokens/s from 366.01 to 92.37 (SmolLM2), 341.52 to 109.26 (Qwen2.5) and 231.09 to 81.35 (Qwen3). Four launches per setting, ABBA then BAAB, same 512-token workload. Leave graph overrides unset. Treat these as a separate session from the published comparison.
