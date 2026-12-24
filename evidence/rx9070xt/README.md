# RX 9070 XT: three single-request decode experiments

Radeon Foundry maintainer measurements on one Linux x86-64 desktop: Radeon RX 9070 XT 16 GB (gfx1201, HIP), Ryzen 7 5800X and 64 GB system RAM. The desktop shared the GPU. These are historical tuning experiments, not independent replications or guaranteed defaults.

| Experiment | Control mean | Candidate runs (decode tok/s) | Candidate mean | Evidence |
|---|---:|---|---:|---|
| [Qwen3.8 Flash Next 122B](#qwen38) | 80.10 | 81.9, 83.6 | **82.75** | [6 launches](qwen38/) |
| [Gemma 4 26B A4B](#gemma) | 193.56 | 211.535355870499, 210.48001170293554 | **211.01** | [4 launches](gemma/) |
| [Qwen4 35B A3B](#qwen4) | 160.60 | 175.7, 182.4, 176.8, 177.5 | **178.10** | [8 launches](qwen4/) |

## What was timed

One server and one request at a time, batch of one, temperature 0, seed 42. Each fresh launch ran the [five short checks](../../prompts.py), then one coding request capped at 1,024 generated tokens. Qwen3.8 also ran four prefix probes before the checks. All 90 short checks passed the harness's expected-substring and stop-condition tests. All 18 coding requests reached the cap. Output may include reasoning. No generated program was executed or graded.

> Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.

Each number is the server-reported `timings.predicted_per_second` for that request, excluding prompt processing. Average the `adventure` rates equally across launches of the same variant; round only at the end. `wall_tok_s` includes prompt processing and client overhead. Context sizes below are configured limits. Different tokenizers and generated answers limit comparisons across models.

Each numbered JSON contains the original six benchmark measurement rows and matching engine log excerpts. File order is launch order within each comparison. The export omits local paths, identifiers, generated messages, later unrelated tasks and other log lines. These are sanitized extracts. Hashes protect the published files from changes; they do not independently establish provenance. From this directory:

```sh
sha256sum -c SHA256SUMS
python3 verify.py
```

## Reproduction

Use the [v0.2 checkout](https://github.com/arunniperk/radeon-foundry/tree/853100e915d2506e9d4c04c543c81d954de1342a) for the public equivalents of the development launchers. See [host prerequisites](../../README.md), [model revisions and hashes](../../models.tsv) and [engine pins](../../engines.tsv). In a fresh checkout, select one profile and review the download plan first:

```sh
profile=qwen4  # or gemma or qwen38
./setup.sh "$profile" --plan
./setup.sh "$profile"
./setup.sh "$profile" --verify
```

Run one listed server command at a time from the project root. Once loaded, run `python3 benchmark.py` in another terminal in the same checkout (additional Qwen3.8 step below). Save the JSON and stop the server before the next launch. Monitor board memory: stop if use exceeds 15,850 MiB. Historical settings can exceed this limit on a busier desktop. Changing reserve or placement creates another experiment.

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

## Gemma

Gemma 4 26B A4B IT QAT Q4_0 with Q4_0 assistant, [RDNA Boosts r595](../../build-llama) `6447e29982630499502115dcbd9c6bc3d7ad1b9c`, 8,192 context, F16 KV, Flash Attention, microbatch 256, adaptive MTP ceiling four. Automatic fit, 1,536 MiB target. The target weights fit the nominal board capacity; the retained log does not establish full GPU residency of every layer and the assistant. Host placement can vary. A later desktop repeat exceeded the guard.

```sh
bash build-llama boosts
# A: Foundry default HIP engine, fixed MTP
GEMMA_ENGINE=default GEMMA_MTP=4 GEMMA_KV=f16 ./run.sh gemma
# B: optional engine and adaptive MTP
GEMMA_ENGINE=boosts-adaptive GEMMA_MTP=4 GEMMA_KV=f16 GEMMA_RESERVE=1536 UBATCH=256 ./run.sh gemma
```

Confirmation order A/B/B/A after screening. Both engine and speculation policy change. This comparison cannot isolate the contribution of adaptive speculation alone. The earlier 204.22 tok/s result came from a separate session.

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

Order B/A/A/B then A/B/B/A. The coding prompt was held out of learning. The generated programs differed. Short end-to-end throughput declined 4.3% in the broader [comparison](../../OPTIMIZATIONS.md). Automatic placement remains the default.
