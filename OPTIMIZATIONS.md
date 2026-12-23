# Optimization checklist by source

Scope: local development branch, Linux, one RX 9070 XT 16 GB. **Tested** means a local measurement or functional check exists. **Default** means active in the standard profile, including features already present in the upstream engine. **Optional** means a documented switch or separate build is available. **No** means the experiment was not selected. A successful test does not guarantee a speedup.

See [source and license notes](SOURCES.md), [baseline measurements](TUNING.md), [development results and commands](V02.md) and the [changelog](CHANGELOG.md). Engine revisions are pinned in `engines.tsv` or the referenced build scripts. Local prototypes and reference projects are not bundled upstream code.

## [Niko1221 / Strata](https://github.com/Niko1221/Strata) — Qwen3.8 122B

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| IQ2_XS, automatic expert cache, INT8 KV, 32K, MTP-3 | ✓ | Default | `qwen38.py`, 1,536 MiB reserve, minimum probability 0.5 |
| MTP-4 and probability sweep | ✓ | Optional | `DEPTH=4`; first paired confirmation 80.90 → 86.15 tok/s. Reverse run stopped at 15,947 MiB after 12,369-token recall; no promotion |
| AVX2 gather, 0/1/4 KiB prefetch distances, HIP fast decode | ✓ | No | No repeatable gain over the existing configuration |
| Staged IQ tables, adaptive kernel copies, overlap, lower VRAM reserve | ✓ | No | Unstable throughput or insufficient gain |
| Native MTP embeddings in VRAM | ✓ | No | 80.10 → 80.65 tok/s for 322 MiB extra |
| Recurrent checkpoints, 4,096-token chunks | ✓ | Optional | 24.3% less time for mixed edits; `tune.py qwen38 --documents` |
| 2,048-token checkpoint interval | ✓ | Optional | Changed question took 70.6% less time; changed fact took 11% longer |

## [Strata NCX](https://github.com/Niko1221/Strata/tree/1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2/engine/src/nemochonk/ncx) — Mistral 5 Nano 95B

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| Adaptive DMTP-5, lookup, early GPU launch, 64 scratch slots | ✓ | Default | `run.sh compact`; 67.2 → 69.2 tok/s in scratch comparison |
| NCX expert rows and passes, GEMV rows, output head split, 48 scratch slots | ✓ | No | `rf-compact-speed-round.log`: 80/80 short checks and 16 complete 1,024-token runs. Two W2 passes averaged 67.85 vs 68.50 tok/s for four. With 48 vs 64 scratch slots, 68.75 vs 68.50 (+0.36%), below the 2% threshold. |
| Speculation pricing, retry intervals, gate and margin changes | ✓ | No | Retry means 68.45–68.55 tok/s; retained stock policy |
| Indexed LRU, reuse bonus, warm expert histogram | ✓ | No | Fewer initial misses did not translate into sustained gains |
| GPU L2 prefetch modes and CPU expert arithmetic | ✓ | No | No stable win; CPU arithmetic measured in plain mode only |
| Reallocate expert slots during MTP prefill | ✓ | Optional | `build-compact-pool.py`, `RF_MTP_POOL=1`; 33.7% lower warm document latency |
| Dedicated SSD and 16/24/28 GiB pinned RAM budgets | ✓ | Optional | `offload.py`, `NCX_PIN_GIB`; automatic RAM budget fastest in the comparison |
| RAM-first upload ordering and asynchronous disk worker | ✓ | No | Private prototypes; inconsistent decode and short-response trade-offs |

## [SaloQT / rdna4-amd-infer](https://github.com/SaloQT/rdna4-amd-infer) — Inkling 2 Mini

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| IQ3_XXS, Q4_K head, DSpark-5, shortlist, GPU top-k | ✓ | Default | `build-ie-eval`, `ie-bench.py`; GPU top-k 175.95 vs CPU 170.70 tok/s |
| DSpark-6 at minimum probability 0.7 | ✓ | Optional | `INK_SPEC=32:6:p0.7 ./run.sh inkling` for greedy generation. `tune.py inkling --run` compares depths 5 and 6. See the paired results below. |
| Rotated 96K KV and 128K expert slots | ✓ | Optional | 120 slots: 119 → 154 tok/s on short prompts, slower long recall |
| Segmented LRU percentage overrides | ✓ | No | 75% protected gained 1.47%; retained upstream automatic policy |
| Persistent SSD checkpoints, per-profile isolation and purge | ✓ | Optional | `ink_cache.py`; 4,951 → 150 ms on a matching prefix |
| Linux threaded read-ahead | ✓ | Optional | `build-ink-reader.py`; 225 ms restore vs 150 ms, disabled by default |
| FLUTE verification override | ✓ | No | 171.78 → 171.90 tok/s |
| Q4 verification at 96K | ✓ | Optional | `IE_INK_R17_Q4_VER=1`; faster short prompts, slower filled context |
| Token segment cache and warmup changes | ✓ | No | No consistent first-token improvement |
| Static kernel metadata and runtime trace | ✓ | Optional | `kernel_audit.py` and benchmark tracing; diagnostic only |
| Q8 vision projector | ✓ | Optional | Chrome icon recognized; `INK_SPEC=32:5:p0.7:vision` |
| Native Linux io_uring reader | — | No | Threaded pread was tested separately |

## [Caldera](https://github.com/yassinsolim/caldera) — Qwen4 35B-A3B

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| STQ 3-bit, DFlash2-8, automatic prefill | ✓ | Default | 32K, 172.2 tok/s historical result |
| DFlash2 widths 6/8/10, NVFP4 KV, swap limits 4/16 | ✓ | No change | `rf-qwen4-speed-round.log`, 1,536 MiB reserve: 80/80 short checks; width 10 averaged 169.70 vs 169.30 tok/s for width 8. NVFP4 with 16 swaps varied from 154.9 to 174.7 tok/s in confirmation. |
| PLE storage on dedicated Gen3 SSD | ✓ | Optional | `offload.py`; within 1% of system Gen4 decode in the private-pack comparison |
| Fused batched PLE gate normalization and gated RMS | ✓ | No | Mixed paired results; isolated build only |
| Private uncensored attention pack | ✓ | No | Separate local experiment; standard weights unchanged |
| Port SaloQT verification kernels to STQ | — | No | Different engine and tensor layout; no direct port tested |

## [llama.cpp](https://github.com/ggml-org/llama.cpp) and [stew675 RDNA Boosts](https://github.com/stew675/llama-cpp-rdna-boosts) — Gemma 4

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| HIP flash attention, assistant MTP-4, 8K F16 KV | ✓ | Default | 191.44 tok/s historical result |
| Foundry single-wave Q4_0 and multi-token MoE overlay | ✓ | Default | `build-rdna4-mmvq.py`; separate from the Boosts build |
| r595 fixed and adaptive MTP | ✓ | Optional | `build-llama boosts`; adaptive 189.54 → 204.22 tok/s with 530 MiB headroom |
| Individual block 0011 fusions and head-512 WMMA contribution | — | Unconfirmed | Full fork tested; no isolated attribution to either kernel |

## [RDNA4 recipes](https://github.com/parth-thakre/exl3-rdna4-recipes), [ExLlamaV3](https://github.com/turboderp-org/exllamav3) and [TabbyAPI](https://github.com/theroyallab/tabbyAPI)

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| Glimmer 3 bpw EXL3, Q6 KV, DFlash2-15, 64K | ✓ | Default | `glimmer-bench.py`; 108.25 tok/s historical result |
| Glimmer adaptive draft confidence | ✓ | No | Slower than fixed depth |
| Glimmer larger prefill chunks and 256K Q4 KV | ✓ | Optional | Recall passed at 241,832 tokens; limited VRAM headroom |
| Glimmer two concurrent slots at 128K Q6 | ✓ | Optional | 87.84 → 132.31 aggregate tok/s; not single-user speed |
| Compact EXL3 2.60 bpw, 128K Q4 KV | ✓ | Optional | `COMPACT_ENGINE=exl3`; recall passed at 120,863 tokens |
| Compact EXL3 fixed MTP-1 | ✓ | Optional | 71.74 vs 70.53 tok/s, unstable; speculation off for this profile |
| Qwen4 EXL3 expert splits and draft depths | ✓ | No | 121K recall exceeded desktop memory guard; retain Caldera |

## Design references and local tooling

| Source | Tested | Incorporated | Scope |
|---|:---:|---|---|
| [Magnitude](https://github.com/magnitudedev/magnitude) | Local replay | No upstream code | Predictive prefetch covered 0.42% of miss bytes at the conservative threshold; three-tier tests used NCX |
| [llama-smie](https://github.com/MontyMcK/llama-smie) | Local analog | No upstream code | Existing NCX early launch retained; Vulkan implementation not benchmarked |
| [tlee933 gfx1201](https://github.com/tlee933/llama.cpp-rdna4-gfx1201) | Review only | No | Native HIP build comparison; no fork-specific benchmark |
| [Awesome RDNA](https://github.com/1337hero/awesome-rdna) | Review only | No | Discovery index; BetterBench and R9V remain research leads |
| Foundry tuning and regression | ✓ | Optional | `tune.py`, `regression.py`, `storage_probe.py`; recommendations leave defaults unchanged |

## Sequential speed review

Inkling (`rf-ink-speed-round.log`, `rf-ink-speed-confirm.log`): 32K, 1,024 generated tokens, seed 42. Greedy depth 5 → 6: adventure 168.20 → 174.95, SQLite 156.60 → 172.30 tok/s. Both greedy requests spent the token budget on reasoning. Sampled low-effort depth 5 → 6: 172.35 → 148.60 and 163.60 → 162.90 tok/s. Text differed by depth. All 56 confirmation checks passed, including eight 30,120-token recall requests. Peak 15,028 MiB.

Check a model only after recording the settings, correctness results, memory use and final decision for this round.

- [x] Qwen3.8 Flash Next 122B — retain 32K MTP-3, pmin 0.5, 1,536 MiB reserve. At a private 2,304 MiB reserve, MTP-3 vs MTP-4 averaged 78.70 vs 76.90 tok/s on adventure and 80.90 vs 81.05 on SQLite. All four runs passed five short checks, exact counting and 12,369-token recall; highest peak 15,481 MiB. The two long prompts measure throughput, not code correctness. Evidence: `rf-q38-speed-round.log`, `rf-q38-confirm.log`, `rf-q38-confirm-reserve.log`.
- [x] Mistral 5 Nano 95B — retain NCX DMTP-5, 64 scratch slots. At 64 vs 48 slots, adventure averaged 68.50 vs 68.35 and SQLite 69.10 vs 69.20 tok/s. Four runs passed short checks, exact counting and context recall. Peak 15,667 MiB. Evidence: `rf-compact-confirm.log`.
- [x] Qwen4 35B-A3B STQ — retain DFlash2-8. At 1,536 MiB reserve, widths 8 vs 10 averaged 167.65 vs 160.25 on adventure and 180.25 vs 176.35 tok/s on SQLite. All four extended runs passed short checks, exact count and recall. Peak 15,360 MiB. The standard 1,024 MiB reserve was not compared here. Evidence: `rf-qwen4-confirm.log`.
- [x] Muse Glimmer 1.5 30B — retain 64K DFlash2-15 Q6, chunk 512. Depths 11/13/14, ungrouped and packed variants did not beat the control across both prompts. Q6 vs Q8: 101.37 vs 107.81 adventure, 158.06 vs 143.60 SQLite, 123.52 vs 123.15 combined tok/s (equal token counts, total decode time). Different outputs; all four 60K recall checks passed. Peak 14,399 vs 14,456 MiB. `GLIMMER_SPEC=64:15:512:q8` remains optional. Evidence: `rf-glimmer-speed-round.log`, `rf-glimmer-confirm.log`.
- [x] Inkling 2 Mini — retain sampled DSpark-5; offer greedy DSpark-6. On two extended sampled coding requests per depth (seeds 42/43), depth 5 vs 6 delivered approximately 177.2 vs 185.4 tok/s weighted by decode time, but each won one seed and output lengths varied from 4,531 to 14,197 tokens. All four Python syntax and four literal-list function checks passed; generated programs were not executed. Evidence: `rf-ink-speed-visible.log`.
- [x] Gemma 4 26B-A4B — prefer `GEMMA_ENGINE=boosts-adaptive ./run.sh gemma` with MTP ceiling 4 after `bash build-llama boosts`. Standard vs adaptive extended means: 192.60 → 207.33 adventure (+7.65%), 193.24 → 215.55 SQLite (+11.54%) and 167.47 → 192.14 short end-to-end tok/s. Peak 15,459 → 15,612 MiB. All four runs passed five short checks, exact count and 4,141-token recall; each generated 1,024 tokens on each coding prompt. Evidence: `rf-gemma-speed-round.log`, `rf-gemma-confirm.log`. Use `python3 tune.py gemma --boosts-adaptive --run` for the direct adventure comparison.
