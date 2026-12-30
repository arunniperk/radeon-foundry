# v0.4 · Profile B on the RX 9070 XT

## B1 · Qwen4 35B alternatives

Keep the Caldera STQ model and desktop defaults. At 32,768 context neither alternative approached the fresh control or the 174.07 tok/s Adventure reference. The 5% threshold for further validation was not met. No endurance run was warranted.

| Configuration | Adventure | SQLite | Pooled tok/s | Strict answers |
|---|---:|---:|---:|---:|
| Caldera STQ DFlash2-8 | 165.40 | 171.10 | 168.20 | 3/6 |
| E8P12 MTP-2 | 112.24 | 129.17 | 120.11 | 4/6 |
| E8P12 MTP-3 | 106.51 | 126.35 | 115.58 | — |
| E8P12 MTP-4 | 106.80 | 115.18 | 110.83 | — |
| Fast Mix MTP-2 | 110.97 | 113.54 | 112.24 | 4/6 |
| Fast Mix MTP-3 | 109.07 | 107.53 | 108.29 | — |
| Fast Mix MTP-4 | 107.06 | 131.59 | 118.06 | — |

One launch per row, greedy, seed 42, warmup, then two 1,024-token requests. Pooled rate is 2,048 divided by the sum of the two decode times. Engine-specific reasoning budgets differed. These rates include reasoning and cannot measure finished programming work. No generated code was executed.

E8P12 MTP-2 repeated at 118.74 pooled. Lookup (4, maximum 8) reached 118.17, confidence 0.5 reached 106.98, both reached 107.27 and MTP-1 reached 109.89. These single runs support keeping the existing settings.

All three quality screens returned the requested arithmetic answer, retrieved three codes from about 29K tokens and identified Chrome. Both OctaQuanta runs matched the required rotation expression by syntax tree. All three gave the expected trace and ordering with extra formatting or explanation, and Caldera fenced its expression. Strict scores include formatting. A dash means the quality suite was omitted.

The first Fast Mix launch at 2,304 MiB reserve stopped during vision at 15,856.7 MiB, above the 15,850 MiB board limit. Exclude the whole launch. At 3,072 MiB reserve all three depths completed (peak 15,380 MiB, 91 °C). E8P12 and Caldera used 2,304 MiB. OctaQuanta used int8 KV, mapped PLE and CPU vision. The desktop stayed on the RX 9070 XT.

Local sources: `Profiles/B/octa/SOURCES.md`, `Profiles/B/octa/*.log` and `Profiles/B/runs/`. Run `octa_report.py` to rebuild the Performance table. The next Qwen4 work is profiling the existing Caldera path for RDNA4 kernel changes.

## B2 · Caldera STQ kernel trials

The 192-token profiling request used 96 reasoning tokens. Dispatches [30000,70000) spanned 679.34 ms. Paired expert rows accounted for 19.02% of summed kernel duration, dense projections 18.01%. GPU copy intervals covered 1.78 ms. These are instrumented measurements, with possible overlap; they do not predict the achievable end-to-end speedup. See `Profiles/B/caldera-hot.json`.

Text-only A/B screens use the same learned placement, DFlash2 width 8, 32K context and 2,304 MiB reserve. Each candidate uses a private copy of the pinned source. `dense_report.py` checks the logged responses and timings. One pair can reject a change; qualifying candidates still require reverse-order confirmation.

| Change | Control pooled | Trial pooled | Change | Reply differences |
|---|---:|---:|---:|---:|
| Dense projection: four rows per block instead of eight | 163.61 | 161.69 | −1.17% | 0/9 |
| Four tokens per tile for wide K=2048 windows | 164.08 | 181.62 | +10.70% | 5/9 |
| Ordinary weight loads instead of non-temporal loads | 167.48 | 166.38 | −0.66% | 0/9 |
| STQ group grid capped at 32 | 165.52 | 169.24 | +2.25% | 6/9 |
| STQ group grid capped at 48 | 168.80 | 168.88 | +0.05% | 5/9 |
| Four-token tiling, reverse order | 170.84 | 175.21 | +2.56% | 3/9 |

All seven checked visible answers matched in each pair. Both coding outputs changed for tiling and group caps; stock launches also produced different code across pairs. These measurements cannot isolate kernel speed from generation differences.

### Retention rule

Retain every safe gain strictly above 2% against a matched control, including task-specific results. Compare before rounding. Keep results from slower runs too. Retention does not automatically change the production launcher. The previous 5% rule applied to the earlier screens.

`Profiles/B/kernel-gains.json` records the six pairs. From the local workspace, use `./rf-test kernel tile4` to preview and `./rf-test --run kernel tile4` for an isolated comparison. Also retained: `groups32` and `groups48`. The latter gained 11.27% on SQLite but lost on Adventure. Only tiling exceeded 2% pooled in both orders. Rebuild a candidate with `python3 -B build/rf-v04/dense_trial.py NAME`.

## B3 · Qwen4 DFlash2 selection threshold

Lock the development threshold multiplier to **115%** for subsequent kernel and cache comparisons. This multiplies the threshold used by Caldera to select the draft window. It does not prescribe a throughput gain. The historical calibration used width 8, context 32,768, learned expert placement and 2,304 MiB reserve. New Profile B launches use **1,536 MiB**. Historical gains need fresh verification at that reserve. Stable desktop settings are unchanged.

The 115% run increased pooled Adventure and SQLite throughput from 167.53 to 178.75 tok/s (+6.69%); the reversed pair rose from 157.00 to 166.11 (+5.81%). Both gains were driven by Adventure. All seven checked visible answers matched in both pairs. Long generations differed, and the fresh Adventure scores did not beat the 174.07 historical reference by 2%.

`Profiles/B/draft-screen.json` retains the entire sweep. Other pooled increases above 2%: 105 (+3.31%), 120 (+3.02%), 140 (+2.38%). Additionally retain the Adventure gain at 125 and the SQLite gains at 130 and 150. These single pairs have no reverse confirmation.

`./rf-test --run kernel draft115-tile4` compares the saved 115% binary with the same setting plus four-token tiling. Add `-groups32` or `-groups48` to the variant name to include a group cap. `./rf-test --run cache interval` compares expert-update cadence; `decay` and `swaps` screen the other two cache controls individually. `--reverse` reverses launch order while preserving the reported control.

### B3 combined kernels

Against 115% alone, adding tiling lost 8.64% pooled. Adding tiling with 32 groups lost 0.18% pooled but gained 5.16% on Adventure. With 48 groups the pooled gain fell from 3.38% to 0.76% in reverse. SQLite gained 10.64% initially but lost 4.32% in reverse; Adventure changed from −2.99% to +5.76%. Keep these observations and binaries, with 115% alone as the next control. All 56 checked answers passed. Generated coding sequences differed.

## B4 · Expert placement at 115%

At 32K and a 2,304 MiB reserve, changing the cache update interval from one to two rounds lost 0.89% pooled, changing decay from 0.85 to 0.70 lost 2.66%, and forcing 16 swaps lost 2.63% against automatic placement. No individual workload improved by more than 2%. All 42 checked answers passed. Retain the learned starting placement, interval 1, decay 0.85 and automatic swaps.

## B5 · PLE storage at 115%

Use `./rf-test --run cache ram`, `rows` or `drive` and repeat with `--reverse` before `cache`. Measure the same standard STQ weights. The drive test uses a SHA-256 verified copy on the mounted GIGABYTE SSD; the existing uncensored model is separate. `--ple-io ram` loads the 10.7 GiB n-gram table at startup, subject to 24 GiB available before launch. `rows` tests the requested direct-read cache size, not observed occupancy. Drive counters cover the whole device during the request suite and exclude loading and verification. Pooled rates cover equal 1,024-token Adventure and SQLite generations, including reasoning.

| PLE comparison | Forward control → candidate (tok/s) | Reverse control → candidate (tok/s) |
|---|---:|---:|
| Direct → host RAM | 163.12 → 185.38 (+13.64%) | 167.25 → 163.86 (−2.03%) |
| 1,048,576 → 4,194,304 rows | 173.18 → 160.55 (−7.29%) | 174.07 → 163.51 (−6.07%) |
| System Gen4 → dedicated Gen3 | 162.97 → 164.71 (+1.07%) | 175.62 → 176.64 (+0.58%) |

All 84 B5 answers passed. RAM reduced system-drive reads from 167–168 MiB to below 1 MiB in each request suite. The dedicated copy shifted 160–164 MiB to the other device. Neither repeated a >2% throughput improvement on the same workload. Keep RAM as an optional way to reduce storage traffic. For speed, retain direct reads, the system NVMe and 1,048,576 rows. No deployment change.

`python3 -B build/rf-v04/profile115.py` audits the locked-scale comparisons and saves `Profiles/B/profile115.json`. The 26 launches across B3 combinations, B4 and B5 passed 182 checked answers and both 1,024-token generations per launch; code was not executed. Maximum whole-board use was 14,693 MiB and maximum measured junction or memory temperature was 86 °C. No combination earned a repeated >2% pooled gain over 115% alone.

## B6 · KVMem on Gemma 4 26B

The [seven-model follow-up](KV-INVESTIGATION.md) separates direct KVMem measurements from native cache experiments. Inkling's no-draft PolyStrata worker also improved decode in both orders (+7.18% pooled after 6,064 input tokens). Desktop profiles remain unchanged.

All four GPU budget settings passed a separate 24,052-token recall sweep. Peak whole-board usage was 12,393 / 12,441 / 12,522 / 12,608 MiB at 2K / 4K / 8K / 16K respectively. Peak temperature across the sweep was 76 °C. Every run verified the PCI device, slot budget, iSWA mode, host storage and zero disk KV budget, disk bytes and storage errors.

The local [KVMem](https://github.com/kvmem/kvmem/tree/10c129296b8c23c2b211823914c0679175efb160) build uses llama.cpp `a946eb541a6d` and 22 verified patches. `bash build/rf-v04/prepare-kvmem-local` stages a fresh tree once; `bash build/rf-v04/build-kvmem-local` builds the HIP CLI and server on this workstation. The 53 host tests and shared-cache, snapshot and conversation-store checks passed. Only the CLI ran inference. No model service was replaced.

Run `python3 -B build/rf-v04/kvmem_probe.py --budget 4096 --rows 4800` with the desktop models unloaded. This uses Gemma Q4_0 with 24 GPU layers, 32K context, Q8 global KV, 512 extra generation slots and native sliding attention. The GPU budget applies to global attention only. Host storage is capped at 4 GiB. Disk KV is disabled. Inspect `Profiles/B/kvmem/runs/` for synthetic prompts, logs, answers and counters.

At 4,096 tokens the first three prompts (132, 6,052 and 24,052 tokens) returned the exact middle marker. The longest test used 261,468,160 host-cache bytes and peaked at 12,422 MiB board usage. Retrieval took 1,296.55 ms and replay of 64 tokens took 142.71 ms. These repetitive prompts test one fact; no general quality or speed gain is established. The Rust KV memory page runs the guarded probe. The separate Design Lab simulates capacity, including optional SSD storage, offline.

### Matched controls

The unmodified CLI sets `swa_full=true`. Its 64K native launch failed to allocate a 5,168 MiB sliding cache. Exclude that failure from timing and skip larger allocations in this mode. The separate `build-window-control.py` rebuilds just the CLI with `swa_full=false`, leaving the installed executable untouched. This isolates the effect of a rolling sliding window from retrieval on the global layers.

Use `kv_matrix.py` first without flags, then `--reverse`, `--spill`, `--window` and `--decode` separately. The synthetic spill test uses a temporary directory only on the mounted dedicated drive. Run `kv_summary.py` after collecting the corresponding `kv-{safe,reverse,spill,window,decode}.log` files under `Profiles/B/`. Capacity trials test allocation and a fixed 24,052-token prompt. The two-token marker reply cannot establish sustained generation speed.

At 32K, the two unmodified native runs each took 33.11 s. KVMem took 26.40 and 26.39 s (20.3% less elapsed time, including startup) and reduced peak board use from 15,091 to 12,358 MiB. These figures include the benefit of reducing sliding-window allocation. KVMem retrieved the exact answer in both orders at 32K, 64K, 128K and 256K. Only 24,052 tokens were populated at each capacity.

The separate SSD run capped host KV at 64 MiB. The engine recorded 185.71 MiB written, 16.93 MiB read, zero storage errors, exact recall and 26.47 s elapsed. These are application counters; filesystem caching can reduce physical I/O. Temporary data was removed. Do not infer a disk speedup or enable persistent storage for chats.

The rolling native control also passed all eight recalls. Both native and KVMem used 24 GPU layers. The table gives maximum whole-board MiB and mean elapsed seconds over two launches per configuration.

| Capacity | Native rolling MiB | KVMem MiB | Native seconds | KVMem seconds |
|---|---:|---:|---:|---:|
| 32K | 12,501 | 12,358 | 25.09 | 26.40 |
| 64K | 12,859 | 12,364 | 25.24 | 26.27 |
| 128K | 13,787 | 12,358 | 25.29 | 26.28 |
| 256K | 15,694 | 12,358 | 25.18 | 26.11 |

For 32K generation after the same 24,066-token coding prompt, four launches in native/KVMem/KVMem/native order produced 384 tokens each. KVMem improved pooled generation from 30.691 to 33.194 tok/s (+8.16%; +11.12% and +5.18% in the two orders). Retain this long-prompt decode option. Mean whole-launch time was 37.56 s versus 37.42 s native; keep the rolling window for short answers. This is a separate workload from the 223.67 tok/s short-prompt experimental benchmark. Code quality and fully populated 256K remain untested. The rolling control saved most of the 32K memory without retrieval; KVMem saved a further 3,336.5 MiB at 256K capacity.

## B7 · Runtime protection

The private `rf-final-validation` harness uses `runtime115.py` for guarded Profile B confirmation runs. `runtime115.patch` records the changes against the saved `Profiles/B/validation115/` scripts. It checks PCI identity, samples the whole board and available host memory every 150 ms and stops the process group for invalid readings, VRAM above 15,850 MiB, junction or memory at 100 °C or available RAM below 2 GiB. The 570-second trial alarm leaves cleanup time inside the ten-minute limit.

Warnings begin at 15,000 MiB, 90 °C or 3 GiB available. They clear only at 14,500 MiB or less, both temperatures at most 85 °C and at least 4 GiB available. Ten consecutive increases flag growth for review. A load ramp can also trigger this indicator. This does not automatically resize an active model.

## B8 · Qwen4 automatic calibration

`./rf-test auto pooled` previews a local Qwen4 decision. Replace `pooled` with `adventure` or `sqlite` for task-specific selection. `./rf-test --run auto pooled` takes the GPU lock, verifies the saved evidence and engine checksums, launches the chosen profile once and writes the plan, sensor summary, benchmark and responses to a private run directory. Admission requires no more than 1,100 MiB idle board usage and at least 18 GiB available RAM (24 GiB for RAM PLE).

Calibration compares all nine B3–B5 variants on the saved platform. Keep single-order observations in the evidence. Select a change only if the same task improves **strictly more than 2% in both orders**, with safe telemetry and matching checked answers. Rank by the lower of the two gains. Never stack independent winners. All three workloads chose `fixed115`.

Live pooled replay `1798428277735695616-auto`: 162.1 Adventure and 175.3 SQLite, **168.44 tok/s pooled** from the two displayed rates. Both supplied 1,024 output tokens including reasoning; seven answer checks passed. All 228 sensor samples were below warning levels. Peak board use 14,692.89 MiB; junction 84 °C; memory 80 °C; minimum available RAM 41,878.82 MiB. This confirms the launch path and does not establish a new speed gain. Stable v0.3 is unchanged.

Run `sha256sum -c verification-b8.sha256` in `Profiles/B/` to check the 110 local evidence files. `verify_b8.py` reconstructs the manifest after validating the replay and matrix. The calibration scope is Qwen4; Gemma's separate KV measurements do not automatically change routing.
