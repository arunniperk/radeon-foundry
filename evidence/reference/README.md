# Lightweight inference on the RX 9070 XT

Linux x86-64, Ryzen 7 5800X, 64 GB RAM, one RX 9070 XT 16 GB driving the desktop. All three [pinned GGUFs](../../runtime/reference.tsv) use Q4_K_M. The test reused the existing [llama.cpp HIP build](../../runtime/build-llama) at `18e1bd7e513971330432b4d0f5b217cf5237dbc1`, gfx1201. No speculative decoder. These results cover this machine only.

| Model | Baseline median | Trial median | Baseline mean | Trial mean | Exact number, baseline / trial |
|---|---:|---:|---:|---:|---:|
| SmolLM2 135M | 455.55 | 441.59 | 427.11 | 441.85 | 0/6 · 0/6 |
| Qwen2.5 0.5B | 373.97 | 360.03 | 360.41 | 364.56 | 6/6 · 6/6 |
| Qwen3 1.7B | 244.44 | 237.13 | 235.96 | 246.26 | 6/6 · 6/6 |

Each value is decode tokens/s. Compute each launch's rate as `1000 × predicted_n / predicted_ms` in [runs.json](runs.json), then group by model and mode. All launches contributed, including slower runs. The trial had higher arithmetic means and lower medians. The direction varied between launches, so there is no reliable speedup to recommend. Baseline is the default.

**Baseline** uses the standard HIP binary with Flash Attention explicitly disabled, automatic offload and default 512 microbatch. **Trial** uses the same binary with `-fa on -ngl all -ub 128`. Both retain normal HIP kernels. This compares runtime settings, not a GPU stripped of compiler or engine optimizations. Verbose logging in the reverse block confirmed full GPU placement in both modes: 31/31, 25/25 and 29/29 layers respectively. The first block used default logging.

Each launch served one slot on loopback, 4096 context, reasoning off. The first request asks for 2 + 2 with only the number. `tokens`, `finish`, `generation` and `exact_answer` describe that request. All 36 generated nonempty replies. A separate manual check found SmolLM2 replied `2 + 2 = 4`, which fails the exact format. This is a smoke test, not a quality evaluation.

The second request generates 512 tokens about the solar system at temperature 0 and seed 42 with EOS ignored and prompt caching disabled. `prompt_*`, `predicted_*` and `decode_tps` describe that request. Startup and prompt processing are excluded. The forced output length measures throughput only. Do not compare directly to the 1024-token coding benchmark.

## Reproduce from the repository root

Follow the [Linux prerequisites](../../README.md#1-prepare-linux). Use a normal account. Fresh builds need Python 3.12. The normal server listens without authentication at `127.0.0.1:8081`. Stop it with Ctrl+C before benchmarking.

```bash
for key in smol qwen05 qwen17; do ./setup.sh "$key" || exit 1; done
python3 reference_bench.py all
python3 reference_bench.py all --reverse
```

Each block starts a new server for every trial, first ABBAAB and then BAABBA, where A is baseline and B is the trial. Results stay under `logs/reference-*` locally. For one model replace `all` with its key. To try the alternate settings interactively use `RF_REFERENCE=tuned ./run.sh qwen17`. The benchmark uses the same flags as the launchers, with verbose logging now enabled for both blocks.
