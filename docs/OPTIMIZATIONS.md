# Optimization checklist by source

[Seven-model release chart](../README.md#decode-tokens-per-second-original-through-v02) · [v0.1 to v0.2 changes](../CHANGELOG.md#generation-speed-compared-with-v01)

The tables below document individual trials. Settings and workloads vary.

Scope: local development branch, Linux, one RX 9070 XT 16 GB. **Tested** means a local measurement or functional check exists. **Default** means active in the standard profile, including features already present in the upstream engine. **Optional** means a documented switch or separate build is available. **No** means the experiment was not selected. A successful test does not guarantee a speedup.

See [source and license notes](SOURCES.md), [baseline measurements](TUNING.md), [development results and commands](V02.md) and the [changelog](../CHANGELOG.md). Engine revisions are pinned in `engines.tsv` or the referenced build scripts. Local prototypes and reference projects are not bundled upstream code.

## [Niko1221 / Strata](https://github.com/Niko1221/Strata) — Qwen3.8 122B

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| IQ2_XS, automatic expert cache, INT8 KV, 32K, MTP-3 | ✓ | Default | `qwen38.py`, 1,536 MiB reserve, minimum probability 0.5 |
| MTP-4 and probability sweep | ✓ | Optional | `DEPTH=4`; first paired confirmation 80.90 → 86.15 tok/s. Reverse run stopped at 15,947 MiB after 12,369-token recall; no promotion |
| AVX2 gather, 0/1/4 KiB prefetch distances, HIP fast decode | ✓ | No | No repeatable gain over the existing configuration |
| Staged IQ tables, adaptive kernel copies, overlap, lower VRAM reserve | ✓ | No | Unstable throughput or insufficient gain |
| Mid-coverage cache (`STRATA_ADAPT_MID=1`) | ✓ | No | `rf-q38-mid.log`, 32K MTP-3, 2,304 MiB reserve. Engine confirmed 6,483/24,576 slots, interval 4 → 2, swaps 96 → 192, decay 0.70 → 0.92. Four runs: adventure 79.60 → 78.55, SQLite 81.10 → 81.30 tok/s. SQLite control drift exceeded 5%. All 20 short, four count and four recall checks passed; peak 14,770 MiB. |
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

## Nemotron 3.5 Bolt — [local REAP50 IQ2_XXS](BOLT.md)

| Experiment | Tested | Adopted | Evidence on RX 9070 XT |
|---|---|---|---|
| llama.cpp HIP, 8K, microbatch 128 | ✓ | Reference | Initial adventure 60.81 tok/s without draft, 96.62 with LiLiCorr-4. The latter used 15,817 MiB and reducing microbatch to 64 crossed the 15,850 MiB guard. |
| Q8 KV, automatic placement, requested 2,816 MiB reserve | ✓ | No | Depth 4: 95.31 adventure / 97.82 SQLite with only 2.34 MiB below the guard. Depth 7: 43.38 / 49.82. |
| Q8 KV, three CPU expert layers | ✓ | No | Depth 4: 100.47 / 96.56 in one screen. Depth 6 crossed the guard. |
| Q8 KV, four CPU expert layers | ✓ | Local profile | Five short checks and 6,044-token exact recall passed at depths 0, 2 and 4. The 1–150 count exhausted 1,024 tokens before a visible answer in all three cases. Isolated retries at a 4,096-token cap passed exact counting at all depths (2,735 / 3,345 / 2,018 generated tokens respectively). |
| CPU vision projector | ✓ | Optional | Chrome icon recognized without draft and with LiLiCorr-4. This single icon does not test general visual accuracy. |

## [SaloQT / rdna4-amd-infer](https://github.com/SaloQT/rdna4-amd-infer) — Inkling 2 Mini

**Linux checkpoint restore.** An isolated `io_uring` reader ran on the dedicated Gen3 SSD at 96K. With engine RAM caching enabled only one queued read appeared across two experimental launches; discard that timing comparison. With engine RAM caching disabled and the same three-block lookahead, streaming and host-to-device pipeline on both paths, the two experimental launches logged 24 reads each (436,682,752 bytes per launch). After initial population, synchronous / ring / ring / synchronous restart prompt times were 287 / 288 / 268 / 272 ms. The 279.5 → 278 ms mean difference was smaller than control drift. All four reused 24,039 of 24,040 tokens. Changing the first key produced zero reuse and the correct replacement in all five launches, including population. All 15 responses passed. Linux page cache was left intact; these are warm checkpoint results, not raw SSD bandwidth. Retain synchronous reads. Evidence: `rf-ink-cache-ring.log`, `rf-ink-cache-stream.log`.

32K greedy DSpark-5 scheduling screen (`rf-ink-kernel-screen.log`, pmin 0.7). All 35 short checks passed and the saved replies on both capped prompts also matched. The two control launches bracket the five single trials. No candidate cleared 2% on both prompts. Keep the default.

| Setting | Adventure tok/s | SQLite tok/s |
|---|---:|---:|
| Default, before / after | 171.7 / 170.9 | 159.9 / 158.7 |
| Same-stream context overlap, mode 3 | 171.4 | 158.6 |
| Multi-stream overlap, mode 2 | 118.1 | 112.7 |
| Multi-stream overlap, mode 1 | 118.3 | 113.5 |
| `IE_INK_FLUTE_L0LUT=1` | 170.8 | 159.0 |
| `IE_DS_SHORTLIST_TIER2=0` | 171.2 | 159.2 |

Sampled 32K DSpark-5, low effort, temperature 1, seed 42 (`rf-ink-sampled-rot.log`, A/B/C/C/B/A): default KV averaged 175.55 / 166.30 tok/s on adventure / SQLite, rotated Q4 145.75 / 165.65, and rotated Q4 with `IE_INK_R17_Q4_VER=1` 143.80 / 174.05. All 30 short checks passed. Both R17 adventure requests spent all 1,024 tokens on reasoning. Keep the sampled default; the previous 96K greedy gain did not generalize.

The 32K greedy DSpark-5 trace (`1798031095597871084`, count prompt, dispatches `[10000,35000)`) spent 19.21% of summed kernel time in IQ3_XXS compact FLUTE, 13.82% in IQ4_NL wave verification and 11.42% in fused QKV/convolution/KV. The first two used 256 threads, 88 and 80 VGPRs respectively, 1,536 B LDS and no reported scratch. Single-token IQ3 and IQ4 paths added 4.32% and 3.00%. Dispatches occupied 456.50 ms of the 577.06 ms trace window. Gaps include profiler overhead; the trace cannot establish achievable speedup.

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
| `STQ_EVERY=2` vs explicit interval 1 | ✓ | Optional | `rf-every-live.log`, `rf-every-reverse.log`, reserve 1,536 MiB: 154.00 → 162.23 adventure, 171.38 → 186.78 SQLite. Peak 15,800 MiB. Five visible short answers, count and recall matched in reverse runs; coding outputs differed. Compare against automatic settings before promotion. |
| Interval 2 at the shipping 1,024 MiB reserve | ✓ | Rejected | `rf-q4-default-interval.log`: first extended run reached 16,090 MiB including desktop. Stopped before control; no speed comparison. `tune.py` and `regression.py` now sample board memory every 150 ms and stop after an over-budget trial. This is a sampled acceptance check, not a hard memory cap. |
| DFlash2 widths 6/8/10, NVFP4 KV, swap limits 4/16 | ✓ | No change | `rf-qwen4-speed-round.log`, 1,536 MiB reserve: 80/80 short checks; width 10 averaged 169.70 vs 169.30 tok/s for width 8. NVFP4 with 16 swaps varied from 154.9 to 174.7 tok/s in confirmation. |
| PLE storage on dedicated Gen3 SSD | ✓ | Optional | `offload.py`; within 1% of system Gen4 decode in the private-pack comparison |
| Fused batched PLE gate normalization and gated RMS | ✓ | No | Mixed paired results; isolated build only |
| Private uncensored attention pack | ✓ | No | Separate local experiment; standard weights unchanged |
| Faster expert frequency decay (0.85 → 0.55) | ✓ | No | `rf-decay-live.log`: adventure 160.25 → 162.10, SQLite 174.75 → 190.50. Adventure improvement below 2%. |
| 128K NVFP4 vision with DFlash2-6 | ✓ | Optional | `rf-q4-vision.log`: Chrome identified, exact code after 121,842 prompt tokens, 5/5 short answers and 145.2 tok/s on subsequent adventure generation. Separate workload from 32K text. |
| Caldera paired STQ projections specialized for 2,048 × 512 and reverse | ✓ | No | `rf-pair-live.log`, B/A/A/B, 1,536 MiB reserve. Adventure 161.10 → 162.35, SQLite 177.35 → 175.80 tok/s. All 20 short checks, four counts and four recall checks passed. Speed varied across runs; neither prompt met the adoption threshold. |
| Port SaloQT verification kernels to STQ | — | No | Different engine and tensor layout; no direct port tested |

## [llama.cpp](https://github.com/ggml-org/llama.cpp) and [stew675 RDNA Boosts](https://github.com/stew675/llama-cpp-rdna-boosts) — Gemma 4

**Document tests, adaptive Boosts, 8K F16.** The first trial at 1,536 MiB reserve and microbatch 256 reached 16,000 MiB and was rejected. The repeat used 2,304 MiB and microbatch 128 throughout. The engine logged CPU placement overrides. All 24 exact ledger replies at 2,108 and 5,708 prompt tokens passed. The highest board reading was 15,300 MiB. This safer configuration cost considerable decode speed; the results apply only to this placement.

| Setting, forward then reverse | Combined wall seconds for both ledgers | Adventure tok/s, mean |
|---|---:|---:|
| WMMA head cap 576 | 11.33 / 9.69 | 92.08 |
| WMMA head cap 256 | 10.31 / 10.21 | 88.30 |
| WMMA head cap 128 | 10.24 / 9.86 | 90.39 |
| MMQ maximum width 128 | 9.68 / 9.69 | 92.08 |
| MMQ maximum width 64 | 9.52 / 9.56 | 92.25 |
| MMQ maximum width 32 | 9.56 / 9.63 | 92.47 |

The WMMA control drifted, and the MMQ width changes saved under 2% end to end. Keep both upstream choices. These are caps on eligible kernels; individual dispatch selection was not traced during timing.

The isolated [R9700](https://github.com/vectorweft/r9700-gemma4) 2–8 column wave/row schedule on top of the local MoE build gave 188.77 → 190.20 adventure and 191.79 → 201.68 SQLite tok/s (B/A/A/B, 8K F16 MTP-4). Short wall throughput fell from 164.87 to 162.57. All 28 checked responses matched, the two capped generations varied, and peak board usage reached 15,813 MiB. Keep the existing schedule: adventure gained only 0.8%.

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| HIP flash attention, assistant MTP-4, 8K F16 KV | ✓ | Default | 191.44 tok/s historical result |
| Foundry single-wave Q4_0 and multi-token MoE overlay | ✓ | Default | `build-rdna4-mmvq.py`; separate from the Boosts build |
| r595 fixed and adaptive MTP | ✓ | Optional | `build-llama boosts`; adaptive 189.54 → 204.22 tok/s with 530 MiB headroom in the earlier trial; 193.56 → **211.01** in the release comparison |
| Individual block 0011 fusions and head-512 WMMA contribution | — | Unconfirmed | Full fork tested; no isolated attribution to either kernel |

## Kernel research and measurement

| Source and technique | Tested | Incorporated | Evidence or next comparison |
|---|:---:|---|---|
| [HIP performance guidelines](https://rocm.docs.amd.com/projects/HIP/en/latest/how-to/performance_guidelines.html): rank kernel time, register requirements and copies | ✓ | Diagnostic | `trace_report.py` on Qwen4, detailed below |
| [vLLM #28649](https://github.com/vllm-project/vllm/issues/28649): tune each matrix and MoE shape on gfx1201 | Partial | Method only | Author retracted the need for the FP8 dispatch patch. Group traces by actual launch geometry, compare warmed dispatch distributions, then confirm throughput and correctness. Current weights and engines differ from the reported FP8 setup. |
| [Post-load graph checks](https://github.com/vllm-project/vllm/issues/28649#issuecomment-5023524556) and [AITER #5286](https://github.com/ROCm/aiter/issues/5286) | Partial | Validation | Repeat exact answers after long generations. For concurrent profiles repeat after batching. For split-K kernels requiring whole tiles, verify partition alignment or use the fallback. No AITER override or graph change. |
| [GPUOpen RDNA4](https://gpuopen.com/learn/using_matrix_core_amd_rdna4/): matrix fragment layouts | — | Pending | Compare tiled verification with vector kernels at the actual batch sizes; include padding cost |
| [Hipfire](https://github.com/warpfront/hipfire): decode-share | — | Pending | Compare temporary borrowing of cold expert memory with existing prefill pools. Include second-token latency. |
| Hipfire: workload-specific hot sets | — | Pending | Compare separate prefill and decode rankings against current caches on held-out prompts |
| [r9700-gemma4](https://github.com/vectorweft/r9700-gemma4): MMVQ 2–8 columns, MMQ scheduling, Q4_0 WMMA and attention 256/512 | — | Pending | Isolate changes on the 26B MoE; published 31B R9700 numbers do not transfer directly |
| [whirl-llm](https://github.com/yaafi183307/whirl-llm) | — | Excluded | Reviewed tree lacked a verifiable inference implementation |

Run `python3 runtime/trace_report.py PATH_TO_kernel_trace.csv --from-kernel exl3_pair_rows_v8_dev_kernel` on an engine-process rocprofv3 CSV capture (`--kernel-trace --memory-copy-trace --stats -f csv`). The optional substring starts at the first matching dispatch in file order. Paired memory copy CSV must be beside the kernel file with the same prefix. Shares use summed dispatch time, so concurrent work can overlap. Copy times exclude mapped host accesses; these fields cannot establish PCIe bytes, physical bandwidth or occupancy.

Qwen4 STQ 32K DFlash2-8, 1,536 MiB reserve, 62-token prompt and 192 generated tokens, trace `1798021565360734879`: from the first paired expert projection, the 8,192 and 16,384 X grids used 11.03% and 7.39% of summed kernel time, 136 VGPRs each. `dm_combine4` used 6.58%, including potential CPU completion waits. Recorded explicit copies in this window: 271 H2D (10.86 ms), 56 D2H (4.93 ms). Profile timings only guide experiments; speed comparisons run without tracing.

## [RDNA4 recipes](https://github.com/parth-thakre/exl3-rdna4-recipes), [ExLlamaV3](https://github.com/turboderp-org/exllamav3) and [TabbyAPI](https://github.com/theroyallab/tabbyAPI)

| Optimization | Tested | Incorporated | Evidence or decision |
|---|:---:|---|---|
| Glimmer 3 bpw EXL3, Q6 KV, DFlash2-15, 64K | ✓ | Default | `glimmer-bench.py`; 108.25 tok/s historical result |
| Glimmer adaptive draft confidence | ✓ | No | Slower than fixed depth |
| Glimmer 32K Q6 paired confirmation | ✓ | No | Grouped split multiplier 2 raised adventure from 95.61 to 108.74 tok/s but SQLite fell from 148.84 to 147.95. At fixed low effort, Q4 → Q6 draft KV changed adventure from 95.74 to 95.54 and SQLite from 149.30 to 148.41. Two launches per setting; retain default attention and Q4 draft. |
| Glimmer 64K attention and selector codebook screen | ✓ | No | Control 101.28/157.23 adventure/SQLite tok/s; GPU codebooks 100.02/156.23, split multiplier 2 with grouping retained 114.87/154.70, 32-wide single-stage tiles 89.46/151.70. All four passed vision, counting, arithmetic and recall. Repeat control stopped at 15,858 MiB. Single observations only; exclude the draft-KV run that also changed reasoning effort. |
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

See [the next optimization pass](PLAN.md) for source-specific experiments and adoption criteria.

## Sequential speed review

Qwen3.8 cache pinning (`rf-q38-pin.log`, 32K MTP-3, 2,304 MiB reserve): both `STRATA_CACHE_PIN_FRAC=0.25` launches confirmed 1,623 of 6,495 profile experts protected from eviction. Compared with zero pinning, mean reported hits across the four long requests per setting fell from 83.60% to 82.48%. Adventure dropped from 79.90 to 76.15 tok/s, SQLite from 82.25 to 80.35, and short wall throughput from 38.46 to 37.40. All 28 checked responses matched, capped coding outputs varied, peak 14,839 MiB. Leave pinning unforced.

Qwen3.8 `STRATA_HIP_MMVQ_IL` 0 → 1 at the same settings (`rf-q38-il.log`): adventure 78.30 → 75.30, SQLite 83.05 → 81.65, short wall 35.07 → 38.15 tok/s. All 28 checked answers matched; four distinct generations for each coding prompt. Peak 14,840 MiB. Do not force this flag. Different cache hit rates and outputs prevent attributing the difference solely to the kernel.

Qwen3.8 staging (`rf-q38-staging.log`, 32K MTP-3, 2,304 MiB reserve): 12 launches, 84 checked answers matched within comparisons. The capped coding outputs varied. Peak 14,838 MiB. These are requested settings; the engine did not confirm dispatch for every switch. No change cleared 2% on both prompts. Keep the existing settings.

| Requested setting | Adventure tok/s | SQLite tok/s |
|---|---:|---:|
| `STRATA_COLD_OVERLAP` 0 → 4 | 80.05 → 81.25 | 80.85 → 82.90 |
| `STRATA_MTP_MULTI_COPY` 1 → 0 | 81.80 → 80.65 | 83.00 → 82.45 |
| `STRATA_ADAPT_LAG` 1 → 2 | 80.90 → 79.40 | 82.20 → 84.15 |

Qwen3.8 stream probe (`latency-1798025505829745299.log`, 32K MTP-3, 2,304 MiB reserve): one line, 480 lines, then the same 480 lines with a changed approval number. All three exact answers passed. First text arrived after 819 / 3,749 / 2,844 ms, followed by the next chunk 45 / 35 / 23 ms later. Expert hit rates were 60.6 / 75.2 / 82.8%. The server reported reading 3,425 of 3,430 prompt tokens on both longer requests. This single sequence cannot isolate prefix reuse. Run `python3 runtime/stream_latency.py` against a running server; arrivals include reasoning and may batch tokens.

The `families` section of `trace_report.py` combines launch geometries and template variants using demangled name prefixes. In the Qwen3.8 middle window below, mapped row copies accounted for 41.915%, multi-column MMVQ 8.830%, fused gate/up 6.003%, IQ4_XS MMVQ 5.356%, and `wait_copy_i32_kernel` 4.849% of summed kernel duration. Wait and mapped-copy kernels may spend time waiting for host signals. The CSV did not include transferred byte counts. Use the full `kernels` list for individual dispatch decisions.

Qwen3.8 32K MTP-3 transfer tests (`rf-q38-transfer.log`), paired candidate/control/control/candidate with 2,304 MiB reserve. Rates are mean generated tokens/s per 1,024-token request. The 16 launches passed 80 short checks, 16 exact counts and 16 document recalls. Peak 14,811 MiB. The engine appends to its log; only inspect records after the final `engine started:` for each launch.

| Setting, control → candidate | Adventure | SQLite |
|---|---:|---:|
| `STRATA_ADAPT_FETCH` 0 → 2 | 80.90 → 77.25 | 81.55 → 84.35 |
| `--pcie-frac` automatic → 0.30 | 78.95 → 76.20 | 81.25 → 82.30 |
| `--pool-workers` 7 → 6 | 75.90 → 78.45 | 82.00 → 78.35 |
| `STRATA_PCIE_AUTO_SPLIT` 0 → 1 | 82.00 → 78.65 | 81.85 → 79.90 |

Retain all four defaults. No candidate improved both workloads; adventure controls also varied by more than 5% in the fixed-share and worker comparisons. These are isolated settings tests, not measurements at the shipping reserve.

Qwen3.8 warm adaptation (`rf-q38-warm.log`, same reserve): requested `STRATA_SPEC_ADAPT_EVERY=1`, `STRATA_SPEC_ADAPT_WARM=0` → `32`. Adventure 75.05 → 76.30 (+1.67%), SQLite 78.95 → 81.20 (+2.85%), short end-to-end 36.83 → 40.16 tok/s. Candidate adventure runs ranged from 72.0 to 80.6. All 20 short checks, four exact counts and four recalls passed. Peak 14,852 MiB. The engine did not log the effective warm interval; shorter answers varied in length. Keep the default because the adventure gain fell below 2% and reversed in one pair.

Qwen4 prompt CPU share (`rf-q4-ppcpu.log`): 32K DFlash2-8, reserve 1,792 MiB. At requested shares 0.6 / 0 / 0.3 and then reversed, mean prefill for 4,634 tokens was 1,190 / 1,198 / 1,147 ms respectively. For 18,404 tokens it was 2,915 / 2,892 / 2,915 ms. All 12 approval numbers matched exactly, with no cached tokens. Peak 15,337 MiB. The 0.3 setting lost the shorter prefill in the reverse comparison; the longer prefill varied by under 1% across means. Leave unchanged. The fact was at the end of each prompt, so this checks document processing and answer format rather than retrieval from the middle.

At 1,792 MiB reserve, automatic placement → interval 2 across eight extended Qwen4 runs: adventure 154.93 → 162.58 tok/s, SQLite 181.65 → 170.68, short end-to-end 102.27 → 101.11. All answer checks passed. Peak 15,327 MiB. At 1,024 MiB the candidate exceeded the guard (16,090 MiB). Keep automatic placement. Evidence: `rf-q4-1792-interval.log`, `rf-q4-1792-reverse.log`. `tune.py qwen4 --cache-interval` and `--learned-profile` compare one setting at a time with at least 1,536 MiB reserve. Add `--run` for the adventure benchmark.

Qwen4 STQ learned ranking (`rf-q4-hot.log`, `rf-q4-hot-reverse.log`): Caldera collected expert usage on three separate 1,024-token Python requests (CSV pivot tables, dependency sorting, rolling percentiles). Held-out requests used 32K DFlash2-8 and 1,536 MiB reserve throughout. A = automatic, B = learned. Rates in tok/s, automatic → learned:

| Order | Adventure decode | SQLite decode | Short end-to-end |
|---|---:|---:|---:|
| B/A/A/B | 156.75 → 179.05 | 167.10 → 199.25 | 99.85 → 99.64 |
| A/B/B/A | 164.45 → 177.15 | 174.05 → 214.60 | 104.27 → 95.68 |
| Both | 160.60 → 178.10 (+10.9%) | 170.58 → 206.93 (+21.3%) | 102.06 → 97.66 (−4.3%) |

Keep this optional for sustained coding. Every paired comparison improved both long prompts, but short performance fell and controls varied by over 5% across sessions. All eight launches passed the same five short checks, exact count and recall with identical visible answers. Each coding prompt produced seven distinct visible responses across eight runs; 1,024-token speeds do not establish code correctness. Peak 15,679 MiB. No extrapolation to 128K, other weights or other workloads.

Experimental local workflow: `STQ_PROFILE=learn ./run.sh qwen4`, send representative requests, then shut down gracefully so Caldera saves the ranking. `STQ_PROFILE=use ./run.sh qwen4` loads it without updating. Both modes default to 1,536 MiB reserve. Compare against `STQ_RESERVE=1536 ./run.sh qwen4`. Keep `build/caldera/home/qwen4-stq-experts.bin` private; it reflects workload characteristics. Move it aside before learning again or changing packs. Omit `STQ_PROFILE` to disable both saving and loading.

Caldera `f2e975e` vs `52bef0b` (`rf-q4-next.log`): 32K STQ, DFlash2-8, 1,536 MiB reserve. Adventure 146.35 → 162.75 tok/s, SQLite 189.25 → 174.60, short end-to-end 96.26 → 97.83. The control drifted from 135.0 to 157.7 on adventure. Four runs passed five short checks, exact counting and recall; completion lengths varied. Peak 15,596 MiB. Keep the existing pin: no repeatable gain across prompts. This tests the complete revision; individual kernel effects cannot be inferred.

Qwen3.8 trace `1798022695587763975`: `trace_report.py TRACE --first 40000 --stop 190000` selects a middle decode window after the prefill kernels end at dispatch 12,446. Mapped reads account for 42.07% of summed kernel time (three row-copy geometries alone: 41.92%). In 3,184 ms of traced time, kernels cover 2,328 ms and explicit copies cover 85 ms, overlapping by 2.9 ms. The remainder includes host scheduling and profiler overhead. The complete 192-token request reported 79.7% expert cache hits. Do not infer transfer bandwidth or uninstrumented speed from this trace.

Inkling (`rf-ink-speed-round.log`, `rf-ink-speed-confirm.log`): 32K, 1,024 generated tokens, seed 42. Greedy depth 5 → 6: adventure 168.20 → 174.95, SQLite 156.60 → 172.30 tok/s. Both greedy requests spent the token budget on reasoning. Sampled low-effort depth 5 → 6: 172.35 → 148.60 and 163.60 → 162.90 tok/s. Text differed by depth. All 56 confirmation checks passed, including eight 30,120-token recall requests. Peak 15,028 MiB.

Compact trace `1798027036531660206` (56 prompt, 192 generated, 191 reasoning): dispatch 40,520 lasted 1.353 s. The Q8 trunk family accounts for 73.45% of summed kernel time over `[35000,155000)`. Inspecting `[50000,155000)` separately gives 53.88%; three K=3072 single-row variants together account for 42.68%. Explicit host-to-device copies covered 512.61 ms, including 328.15 ms concurrent with kernels. The reason for the outlier is unknown. `trace_report.py` retains every selected dispatch and reports the largest duration and original zero-based CSV dispatch index per geometry.

Compact desktop headroom: one draft top-k 6 trial peaked at 15,973 MiB. A separate prefill cancellation test also crossed the board limit before cancellation. Both used a 1,536 MiB reserve and were rejected. `RF_COMPACT_RESERVE=2304 ./run.sh compact` requests a larger NCX reserve, reducing expert capacity. Allowed values in MiB: 1536 (unchanged default), 2048, 2304 and 3072. Keep the reserve identical for both arms. The engine's planning reserve does not guarantee that much unused VRAM during requests.

Compact 8K DMTP5, 2,304 MiB reserve, candidate/control/control/candidate. Rates are mean decode tok/s for two capped 1,024-token outputs per setting and prompt. The private wave overlay changes only K=3072, M=1 launch width and corresponding row indexing. The shared-memory test uses the stock binary.

| Trial | Adventure control → trial | SQLite control → trial | Decision |
|---|---:|---:|---|
| 8 → 4 waves | 64.40 → 41.55 | 63.15 → 43.35 | Unstable: first trial 19.1/22.5, second 64.0/64.2; cause unknown |
| 8 → 2 waves | 62.05 → 64.05 | 62.70 → 63.75 | Adventure control drift above 5%; first pair tied at 64.1 |
| `NCX_DM_SMEM=0` → `1` | 64.40 → 63.40 | 63.00 → 64.85 | SQLite improved, adventure and short wall rate fell |

Keep the stock 8-wave global-memory path. Peak 15,078 MiB. All 84 short/count/recall checks passed with matching visible answers within each series. Some coding outputs differed. Evidence: `compact-confirm-1798027905482404810`, `1798028430077161170`, `1798028845195867259`.

At the same 2,304 MiB reserve, `NCX_MTP_TOPK=10` → `6` averaged 63.45 → 63.85 adventure and 64.05 → 64.90 SQLite tok/s. Neither reached 2%. All 28 short/count/recall checks matched; peak 15,044 MiB. Keep 10. The `NCX_SPIN=0` vs `1` series stopped after three launches: the second control reached 15,857 MiB, above the 15,850 MiB guard. Discard the incomplete comparison and leave spin unchanged. Evidence: `compact-confirm-1798029258745438670`, `1798029668118500169`.

Check a model only after recording the settings, correctness results, memory use and final decision for this round.

Compact prompt-pool cancellation (`rf-compact-stop-2304.log`): 28 GiB pinned, 2,304 MiB reserve, 2,514 hot slots. Sent `STOP` at first progress on each of two distinct 7,000-token synthetic prompts. The engine reported restoring all 679 borrowed expert slots before each stopped `DONE`, emitted zero tokens and reproduced the initial 16 token IDs on an unrelated 47-token prompt after each cancellation. The 14 and 7 ms figures measure restoration submission only. This tests cooperative cancellation, not process crashes.

Compact Linux storage experiment (`rf-ring-test.cpp`, private): a bounded io_uring reader issued 31 one-MiB reads at depths 1, 2, 4, 8 and 16 per drive. Every byte matched `pread` on both the system Gen4 and dedicated Gen3 pack. A 17th simultaneous request was rejected. A final two-read batch correctly flagged a deliberate short read five bytes from EOF and accepted its valid neighbor. The engine prototype drains submissions before reusing the staging slots and retries short completions synchronously. Setup failure falls back to the ordinary loader; fatal submission or completion-queue failures terminate the experimental process. These buffered checks include page-cache hits and do not measure physical SSD speed.

Dedicated Gen3 inference (`compact-confirm-1798027386184869575`): NCX 8K DMTP5, 2,304 MiB reserve, 24.00 GiB pinned, 2,514 hot slots in all four launches. Synchronous → queue depth 4: adventure 60.35 → 52.35, SQLite 60.05 → 54.65 decode tok/s; short wall 34.52 → 29.30 tok/s. Both queued runs lost on both prompts, with substantial drift (adventure 47.2 and 57.5). They completed 100,521 queued reads in 56,373 batches with zero short-read retries. These are logical reads. Peak 15,020 MiB. The 28 short/count/recall checks passed with identical visible answers; SQLite produced two distinct capped outputs. Retain synchronous reads. The interrupted run before this series is excluded.

System Gen4 screen (`compact-confirm-1798030027586472223`): same settings and capacity, queue depth 4 first then synchronous. Synchronous → queued: 58.7 → 50.1 adventure, 57.4 → 51.1 SQLite, 33.10 → 20.22 short wall tok/s. All 14 short/count/recall checks passed. Peak 15,512 MiB. Queued: 57,481 logical reads, 29,814 batches, zero retries. Whole-system namespace reads were 32,518 MiB synchronous and 37,466 MiB queued, including startup. No reverse pair after both scores fell. Retain synchronous reads; cache state and startup differences preclude a drive-speed ranking.

- [x] Qwen3.8 Flash Next 122B — retain 32K MTP-3, pmin 0.5, 1,536 MiB reserve. At a private 2,304 MiB reserve, MTP-3 vs MTP-4 averaged 78.70 vs 76.90 tok/s on adventure and 80.90 vs 81.05 on SQLite. All four runs passed five short checks, exact counting and 12,369-token recall; highest peak 15,481 MiB. The two long prompts measure throughput, not code correctness. Evidence: `rf-q38-speed-round.log`, `rf-q38-confirm.log`, `rf-q38-confirm-reserve.log`.
- [x] Mistral 5 Nano 95B — retain NCX DMTP-5, 64 scratch slots. At 64 vs 48 slots, adventure averaged 68.50 vs 68.35 and SQLite 69.10 vs 69.20 tok/s. Four runs passed short checks, exact counting and context recall. Peak 15,667 MiB. Evidence: `rf-compact-confirm.log`.
- [x] Qwen4 35B-A3B STQ — retain DFlash2-8. At 1,536 MiB reserve, widths 8 vs 10 averaged 167.65 vs 160.25 on adventure and 180.25 vs 176.35 tok/s on SQLite. All four extended runs passed short checks, exact count and recall. Peak 15,360 MiB. The standard 1,024 MiB reserve was not compared here. Evidence: `rf-qwen4-confirm.log`.
- [x] Muse Glimmer 1.5 30B — retain 64K DFlash2-15 Q6, chunk 512. Depths 11/13/14, ungrouped and packed variants did not beat the control across both prompts. Q6 vs Q8: 101.37 vs 107.81 adventure, 158.06 vs 143.60 SQLite, 123.52 vs 123.15 combined tok/s (equal token counts, total decode time). Different outputs; all four 60K recall checks passed. Peak 14,399 vs 14,456 MiB. `GLIMMER_SPEC=64:15:512:q8` remains optional. Evidence: `rf-glimmer-speed-round.log`, `rf-glimmer-confirm.log`.
- [x] Inkling 2 Mini — retain sampled DSpark-5; offer greedy DSpark-6. On two extended sampled coding requests per depth (seeds 42/43), depth 5 vs 6 delivered approximately 177.2 vs 185.4 tok/s weighted by decode time, but each won one seed and output lengths varied from 4,531 to 14,197 tokens. All four Python syntax and four literal-list function checks passed; generated programs were not executed. Evidence: `rf-ink-speed-visible.log`.
- [x] Gemma 4 26B-A4B — prefer `GEMMA_ENGINE=boosts-adaptive ./run.sh gemma` with MTP ceiling 4 after `bash runtime/build-llama boosts`. Standard vs adaptive extended means: 192.60 → 207.33 adventure (+7.65%), 193.24 → 215.55 SQLite (+11.54%) and 167.47 → 192.14 short end-to-end tok/s. Peak 15,459 → 15,612 MiB. All four runs passed five short checks, exact count and 4,141-token recall; each generated 1,024 tokens on each coding prompt. Evidence: `rf-gemma-speed-round.log`, `rf-gemma-confirm.log`. Use `python3 runtime/tune.py gemma --boosts-adaptive --run` for the direct adventure comparison.
