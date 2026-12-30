# RadeonFoundry 0.5 local source package

## Workstation validation

### Desktop release candidate

Both v0.5 apps keep multiple chats, folders, pins, drafts and editable references in memory per window. Ctrl+H opens history, Ctrl+N starts a new conversation, Ctrl+E opens the editor and Ctrl+O selects local text. See [Control Center v2](../control-center/README.md) and [Design Lab](../design-lab/README.md) for differences. No generated code is executed. Settings adds sampling presets; Top P is optional and omitted for greedy decoding.

The inspector plots up to 24 completed per-model rates and checks estimated idle VRAM and available RAM. Suggestions remain subject to launch-time checks. Downloads filters the local catalog, reports ready model source bytes and compares file totals with bundled revisions. Repair reuses the verified downloader. Installed revision IDs, live update availability and physical disk consumption are not inferred from sizes.

**Quick find** in Control Center v2 and Design Lab: `Ctrl+L` opens the model picker, `Ctrl+K` includes pages and context sizes. Type a partial name, use ↑/↓ and Enter, or Esc to return. Model selection preserves drafts and does not load or evict weights. Context shortcuts are available while idle. The inspector scopes the last measured decode rate, token count and elapsed time to the selected model. The picker uses recent local measurements only.

Interaction references: [LM Studio model loader](https://lmstudio.ai/docs/app/basics), [Quartermaster](https://github.com/Quartermaster-Labs/Quartermaster), [Strata](https://github.com/Niko1221/Strata) and [Wizza](https://github.com/siriwiz/wizza-engine). Both clients use original implementations with the existing RF Core transport.

[Live desktop evidence](../evidence/desktop05.json): Control Center's Rust client streamed `112` via Qwen4 Direct and Design Lab's Electron bridge streamed `112` via Muse Rapid. Both unloaded successfully. The Electron test used the real IPC and preload handlers with a substitute window. These checks cover the client transports; separate screenshots check the layouts.

The assembled runtime passed 7/7 standard launches at 32K. Each returned the expected arithmetic answer and refused a conflicting load with HTTP 409. The highest board reading was 15,602.53 MiB and the highest temperature was 86 °C. These checks reserve 32,768 positions and use a short prompt. The two opt-in coding routes also passed independently, at peaks of 15,518.41 MiB (Qwen4) and 13,973.31 MiB (Muse).

In Control Center v2 or Design Lab, select Qwen4 or Muse, 32K. On this workstation the coding presets have been selected in the private v0.5 state. Use **Standard** for reasoning, or unload first to change the current profile. Direct code uses text only and disables thinking by default. Rapid code is experimental. The clients show current VRAM use against the admission limit. RF Core falls back to Standard if the fast route cannot be admitted. A clean checkout does not include these private binaries or opt-in markers.

### Sustained 100 tok/s target · 32K

**Mistral reached the target in a new matched test.** Packed AVX2 with 368 CPU experts sustained **104.99 and 105.50 decode tok/s** (101.17 and 101.65 wall) with bounded memory. At 360 the rates rose to 108.58 and 108.00 (+3.43%, +2.37%). All four launches passed arithmetic and completed 16 changing requests of 1,024 tokens each. The second 360 launch allocated another 48 MiB at reply eight and then levelled off. Its memory check was inconclusive. Peak board use was 15,326 MiB at 92 °C. No automatic promotion: 368 is the safer tested option. Long outputs matched on 14/16 repeats at 368, 2/16 at 360 and 0/16 in either cross-setting comparison. No claim of equivalent code quality. See `packed360` in [the measurements](../evidence/target100.json). The 352 screen hit the board limit and was excluded.

The additional Qwen3.8 placement trial did not start: idle desktop use was 732.9 MiB against its 652 MiB admission limit. It contributes no rate.

**Isolated Mistral repeat:** packed AVX2 weights reached 98.37 and 98.39 tok/s versus 83.76 and 83.35 on the two controls (+17.44% and +18.04%). The two comparisons matched 15/16 and 16/16 response hashes. Preserve this option in the experimental profile. Both launches fell short of 100 tok/s.

**32K coding profiles:** see [the separate engine comparison](TEMPEST05.md) for Qwen4 and Muse. The private v0.5 service supports explicit selections with a standard fallback. Qwen4 Direct exceeded 200 tok/s on two sustained coding runs with thinking disabled. Muse Rapid exceeded 200 on short repeated cache code and JSON copying only. Neither is a general-purpose performance guarantee. The installed v0.4 service remains independent.

Muse transition scoring: scaling the learned transition term to 75%, 125%, 50% and 150% produced 94.69, 98.90, 93.69 and 98.39 tok/s against 98.56 unscaled. All 25 changing requests completed. The fastest was only 0.35% ahead. Keep the original weighting.

Mistral's packed fractional CPU weights crossed 100 in both five-reply screens (105.24 and 102.79 tok/s; 84.32 and 88.47 matched controls). Over 16 replies per launch they reached 99.78 and 77.02 versus 89.39 and 65.79. Control drift reached 35.87%, so the sustained result is inconclusive. Packing with AVX2 prefetch reached 77.47 and 77.93 vs 66.47 and 66.06. Keep both experiments isolated. Run `python3 runtime/audit100.py` to recompute pooled speeds and stability from the saved per-reply measurements.

Mistral hybrid suffix trials overlapped CPU load. Four-token suffixes reached 24.59/28.27 against 24.44/33.69. Eight-token suffixes reached 32.90/33.51 against 33.90/32.63. Neither improved both comparisons. Do not compare these loaded runs to idle-desktop throughput.

| 32K comparison (five changing replies per launch) | Matched controls | Candidate tok/s | Gain in each order |
|---|---:|---:|---:|
| Muse: omit redundant masks on interior verification tiles | 98.39 / 99.15 | 96.99 / 96.06 | −1.42% / −3.11% |
| Mistral: AVX2 prefetch four tiles ahead | 88.78 / 89.64 | 89.95 / 90.59 | +1.32% / +1.06% |
| Qwen3.8: double expert promotion margin | 83.76 / 84.02 | 84.67 / 85.32 | +1.08% / +1.55% |
| Qwen3.8: restrict adaptive swaps to 48 | 86.94 / 86.85 | 84.15 / 84.70 | −3.21% / −2.48% |
| Qwen3.8: raise adaptive swaps to 144 | 84.45 / 85.07 | 88.06 / 85.57 | +4.28% / +0.58% |
| Qwen3.8: favor recent experts (decay 0.55) | 86.03 / 87.70 | 88.06 / 89.42 | +2.35% / +1.96% |

Decay 0.55 reduced logical expert reads from 135.30 to 132.49 and 134.15 to 128.85 MB/token. Its reverse-order gain was 1.96375%, below the strict 2% gate. All eight launches in the last two rows showed cross-request memory growth. Their timed response hashes also varied between controls. Keep the current policy.

None passed the two-order improvement requirement. The Muse interior specialization changed all ten matched response hashes, even though the CPU partition test covered the same tile indices. Treat it as non-equivalent. The isolated Mistral extension passed byte-level CPU checks; prompt outputs also varied across stock launches. On Qwen3.8 the stricter swap ceiling increased the miss rate from 15.62% to 17.20% and from 15.47% to 16.50%. The traffic counters include prefill and cached reads, not measured physical PCIe transfers. These tests measure throughput and arithmetic, not generated program correctness.

Muse selector placement: moving the two 98.66 MiB draft codebooks to GPU memory increased peak board usage by 200 MiB. The two tests reached 98.69 and 98.31 tok/s versus 98.73 and 98.63 with host codebooks. All 20 replies matched by prompt and all four arithmetic checks passed. Keep the host layout. [Paired measurements](../evidence/target100.json) include idle usage and rates per reply.

`engine_pair05.py` runs each new 32K experiment in both orders. Each launch warms up on one complete programming prompt before timing five changing 1,024-token requests. A candidate crossing 100 tok/s triggers a second comparison with at least 16 changing requests and 90 seconds per launch. Only sustained results that clear the safety, stability and paired improvement checks can change the recommendation. Diagnostic CPU tests can overlap short screens; confirm gains in isolation. Generated text stays local.

Qwen3.8 coherent-buffer repeat: 88.49 and 86.29 tok/s versus 86.19 and 87.20 (+2.67%, −1.04%). Control drift was 1.16%, and all four launches showed memory growth. Both synchronization repeats passed every arithmetic check. Neither improved throughput by more than 2% in both orders. Across the two Muse pairs, the Mistral pair and the Qwen3.8 screen and repeats, 25 launches completed 125 timed replies. No new candidate cleared the 100 tok/s screen, so none progressed to the longer confirmation.

Qwen3.8 single-store repeat: 87.52 and 87.94 tok/s against 84.31 and 88.40 (+3.81%, −0.53%). The second control caught up. Both controls and both candidates had memory growth warnings. The generated responses varied within each configuration too. Retain the existing synchronization path.

Qwen3.8 CPU/GPU handoff, five 1,024-token generations per setting: control 83.95 tok/s, single notification store 86.91 (+3.52%), coherent buffers 86.79 (+3.38%), asynchronous launch 83.57 and static assignments 73.91. All five arithmetic checks passed. Every run triggered a memory trend warning. The engine process group's reported VRAM rose 7.0–8.6 MiB between the first and fifth reply in every arm, including the control. That observation alone cannot distinguish warming caches from an unbounded leak. The screen records requested options; it does not trace executed instructions. The first attempt inherited an unrelated endpoint variable and stopped before launch; the isolated retry is used here.

Mistral moved 182 of 4,032 expert slots in each candidate launch. It reached 91.38 and 90.20 tok/s versus 90.27 and 90.40 (+1.23%, −0.21%). The candidate had bounded board use; the controls had growth and inconclusive readings respectively. Arithmetic passed four times. None of the ten paired 1,024-token generations matched exactly, and even the repeated control reproduced just one of five. The estimated reduction in uncovered CPU work did not produce a repeatable decode improvement. Retain current placement.

Muse asynchronous readback: 98.12 and 98.10 tok/s against 97.71 and 98.03 (+0.42%, +0.08%). All five responses per launch matched across all four runs, and all four arithmetic checks passed. The first 32 draft windows per candidate passed the token check. At 1,024 windows the CPU had only 12.95–13.27 µs of preparation to overlap with 4.53–4.54 ms of remaining wait. That wait includes outstanding GPU work; it is not a measurement of copy latency alone. Keep the synchronous path.

Muse attention: retaining the tile maximum reached 97.56 and 98.08 tok/s against 97.69 and 97.23 (−0.13%, +0.88%). Idle usage matched and control drift was 0.48%. All four arithmetic checks passed. The 20 timed outputs reached 1,024 tokens, but this run predates the response hashes. No promotion.

The latest comparison isolates four changes. Muse reuses one tile of attention maxima or delays the CPU wait for draft IDs until verification needs them. Mistral reassigns a fixed 4,032 GPU expert slots to reduce the CPU work left after attention. Qwen3.8 tests four native switches separately: a single notification store, coherent verification buffers, asynchronous graph launch and static CPU assignments. For paired screens, `matching_responses` counts equal replies in the first pair, reverse pair, repeated controls and repeated candidates, in that order. The comparison includes reasoning when returned. It measures reproducibility; only the separate arithmetic prompt has a known answer.

Muse split scheduling: draft/verification multipliers 2/2, 1/2, 4/2, 8/2 and 2/4 delivered 98.50, 98.90, 98.69, 98.56 and 94.90 tok/s. All five arithmetic checks and 25 timed generations completed. Every launch logged the configured geometry for five draft and 52 verification layers. Two earlier diagnostic runs lacked that evidence and were excluded. The initial report assumed 64 processors; the installed runtime reports 32. Revalidating the original logs with that count confirmed all 285 layer records. The best result was 0.41% above 2/2, short of both thresholds. No change to the desktop.

Muse’s split multipliers 4 and 6 with draft depths 13 and 15 peaked at 95.10 tok/s on five replies. The four matrix-vector screens reached 97.34, 98.25, 98.29 and 98.20 tok/s. Each showed bounded memory and a slowdown warning. These switches were requested at launch; the timings alone do not establish which kernels ran.

On Muse, WMMA unroll factors 4, 2 and 1 reached 96.48, 93.65 and 81.76 tok/s. Disabling the fused Hadamard transform reached 97.39 with a slowdown warning. All 20 generations completed, with four correct arithmetic checks. Retain the original kernel settings.

The separate greedy sampler experiment batches token selection across verification positions. It keeps the first-token finite check, skips constrained or probability-returning requests and preserves random-number advancement. The report requires an exact token-ID comparison against serial selection on the first 32 eligible windows plus a marker at 1,024 windows. Only private benchmark processes load this overlay.

All 96 checked windows matched. The split-2 and split-4 variants reached 97.51 and 95.06 tok/s. Split 2 with a wider tile reached **99.01** versus **98.20** for serial selection with the original tile (+0.83%). That comparison changes two settings. All four arithmetic checks passed and memory stayed bounded. No candidate cleared 100, so no longer confirmation was started and the desktop path stays unchanged.

Holding the wide tile fixed, serial selection pooled 98.76 and batched selection 98.49 tok/s across two launches each. Idle board use differed by 602 MiB in the first pair (−0.73%); the reverse pair differed by 2 MiB (+0.19%). Neither cleared the required 2% gain. Subsequent confirmations cap admission at 128 MiB above the first launch’s idle reading as well as applying the model limit. The final pairwise check still applies in both directions.

Muse’s fixed draft lengths of 8, 10, 11, 12 and 13 reached 90.88, 92.05, 92.97, 94.52 and 96.95 tok/s respectively with Q4 KV and split 2. All 25 replies reached 1,024 tokens, all five arithmetic checks passed, and memory stayed bounded (14,633.3 MiB peak). Keep depth 15. None of the three models met the sustained 100 tok/s qualification in this round.

Qwen3.8’s follow-up ran eight changing 1,024-token replies per launch, twice in each configuration. The existing depth-4, 0.40 control pooled **88.88 tok/s** vs **88.45** with IQ table staging requested (−1.34%, then +0.37%). Both candidates raised cross-request board-memory warnings. All four arithmetic answers passed. Keep the original dispatch. These 96–98 second runs tested the change in both orders; they do not meet the 16-reply qualification length.

Muse's 8- and 32-candidate selectors reached 98.52 and 98.54 tok/s at split 2. The combined 32-column tile with adaptive draft width reached 99.55 versus fixed 99.21, with a slowdown warning. No switch.

Mistral’s existing saved placement reached 91.28 tok/s on five new prompt suffixes, with a slowdown warning. Replacing its routing counts with the three-promotion run’s histogram gave 70.25 with uniform placement, 69.84 with balanced placement, and 74.61 with eight extra GPU experts per layer on average. The seed and the test shared the same task and warm-up. This is a suffix-change test, not generalization to a new task. The original placement remains in use.

**Follow-up screens.** Muse reached 99.30 tok/s with four warps, a 32-column tile and one stage versus 98.67 with four warps, 16 columns and two stages. Qwen3.8 reached 88.73 with shared IQ table staging requested versus 81.21 for the initial control. Rates rose almost monotonically across the six launches and all six raised board-memory warnings. Treat this as a screening result, not a confirmed kernel speedup.

Mistral’s private pinned-memory runs started without a saved routing histogram. With zero, one, three and six asynchronous promotions allowed per step, decode was 33.91, 64.78, 73.62 and 68.27 tok/s. All four had bounded memory. Moving from three to six raised the last 128 steps’ GPU hit rate from 83.3% to 85.6%, but the scheduling hook grew from 1.45 to 2.29 ms/step. Existing warm placement remains faster.

**Muse prompt-order check.** The same 16 coding requests in reverse order reached 101.00 tok/s, compared with 97.86 and 97.93 in forward order. The fraction of draft tokens accepted rose from 22.15% to 22.73%. Estimated time per verification round stayed close (44.18, 44.15 and 43.65 ms respectively). The measurements point to draft acceptance as a contributor to variation; they cannot isolate thermal effects. The reverse run passed the stability screen but does not qualify the setting. See `order05` in the screen measurements for the per-request draft counts and decode rates.

[Screen measurements](../evidence/target100.json) use five changing 1,024-token coding replies after a full warm-up, including any reasoning. Decode rates pool tokens over generation time. Each launch must also answer 14 × 8 correctly. The coding outputs are not executed. A short screen cannot qualify a preset: both confirmation launches must exceed 100 tok/s over at least 16 replies and 90 seconds each, clear the memory and slowdown checks, and gain over 2% in both orders against matched controls.

Mistral’s initial five launches completed all 25 replies. One draft token and 368 CPU experts reached 89.31 tok/s against the 82.10 v0.3 reference, but the memory trend was inconclusive. With drafting off and 336 CPU experts, the run reached 88.08 tok/s with bounded memory and a 15,426 MiB peak. Neither cleared 100.

The separate [K384 candidate](https://huggingface.co/JackAgentLead/NemoChonk-Diet-95B-A7B-K384-GGUF/tree/bf7de48fd81b675c9a27ad6face767cd93fc871f) has 384 experts per routed layer and still routes ten per token. [Both downloads](../evidence/k384.json) passed SHA-256 verification. The GGUF uses five expert tensor formats, from IQ2_XXS to IQ3_S. The 0.3.6 placement checker rejected this shape before inference: its NemoChonk matcher requires 512 experts. The separate HIP trial requests 21 CPU MoE layers and a CPU vision projector for the image check. Keep results distinct from the existing 512-expert model. The two quantizations have different weights and chat templates.

K384 passed all six strict checks on stock HIP, including retrieval after 29,188 input tokens and recognition of the Chrome icon. The separate 32K Q8-key/Q4-value launch decoded five varying 1,024-token replies at 26.68 tok/s pooled (26.58 end-to-end). The between-request monitor flagged memory growth. Peak usage was 15,418 MiB for speed and 15,543 MiB for quality. Keep the existing Mistral profile.

The [isolated r691 build](../runtime/build-r691-local) targets gfx1201. [Launch records](../evidence/r691.json) separate failed starts from completed screens. K384 with 21 CPU MoE layers rejected mixed Q8/Q4 KV; matching Q8 exceeded the 15,850 MiB guard. With 25 CPU MoE layers and the GPU expert cache disabled, Q8 reached 27.00 tok/s (14,264 MiB peak) and Q4 reached 27.64 (13,315 MiB). Both answered 14 × 8 correctly. Q8 showed cross-request memory growth and the Q4 trend was inconclusive. These runs do not establish a repeatable improvement. The six quality checks above apply only to the stock build.

Matching the **first** 25 CPU MoE layers and Q8 KV gave stock 30.27 tok/s at 12,982 MiB versus r691 28.21 tok/s at 13,404 MiB (−6.81%). Idle board usage differed by 2 MiB. Stock showed cross-request growth; r691 had bounded memory. The earlier 27.00 tok/s r691 result used its default **last** 25 layers. These are single screens, each with five changing replies and a correct arithmetic check. Neither justifies a replacement.

Qwen3.8's installed `qwen4exp-mtp` assistant was rejected by r691. It stores separate embedding and hidden projections. The r691 Qwen4 branch expects a next-token layer with a combined projection. Renaming the architecture alone would not make that layout compatible. The original assistant and both target shards remain unchanged.

Without the assistant, Qwen3.8 completed five changing replies at 41.73 tok/s pooled (40.54 end-to-end). The 6,090 MiB GPU expert cache served 75.84–76.82% of measured lookups. Memory was bounded, but the 15,733 MiB board peak left just 117 MiB below the safety limit. Peak temperature was 82°C. The v0.3 reference of 82.77 tok/s used MTP; the comparison measures the available configurations, not an isolated engine effect. Keep the existing Qwen3.8 route.

Muse split multiplier 4 with Q4 KV and depth 15 screened at 100.47 tok/s. Confirmation fell to 92.60 and 83.30 versus 91.99 and 92.97 in the controls. Idle VRAM also differed by more than 128 MiB. No selection change.

Muse adaptive draft widths reached 99.69 tok/s versus 98.80 for the fixed control (+0.90%). Cost weights 0.5 and 1.5 reached 99.61 and 98.33. All four launches had bounded memory; internal timing counters confirmed that all three experimental policies ran. Mistral with 360 CPU experts and one draft token reached 60.38, 87.91, 88.84 and 65.62 tok/s with five through eight CPU workers. Only five workers showed bounded memory. The first eight-worker admission timed out before inference and was repeated. Neither screen qualified for promotion.

The Mistral experiment inspired by Sienna checked a 2 or 5 ms deadline between expert swaps. All 18 logged sweeps exceeded their budget; even one swap can overrun it. With drafting on, the trials measured 26.03 and 25.34 tok/s respectively versus 66.57 for stock in that batch. Without drafting the 5 ms trial reached 26.61. This rejects this synchronous implementation; it does not isolate the effect of placement from the cost of maintaining the swaps.

`mmcut.sh` compared five synthetic matrix shapes at 1–10 columns on gfx1201. The best common Q4_K split (MMVQ through five columns) took 1,716.88 µs summed versus 1,488.08 µs for stock. For IQ2_XS, 40 of 50 forced MMQ cases exceeded the difference tolerance against stock, although sampled CPU relative L2 remained below 0.02. The program correctly returned failure. Retain stock dispatch. These are kernel timings, not model speeds.

Muse reached 102.75 tok/s on five replies with Q4 KV, split multiplier 2 and draft depth 15. Across 16 replies per launch, it measured 97.86 and 97.93 against 95.84 and 95.95 for the full-vocabulary control. The improvements (+2.10%, +2.06%) are recorded, but both trials slowed by about 9.9% between the first and last thirds. The same prompts showed similar variation in both passes. Memory stayed bounded. Keep this option experimental.

Qwen3.8 peaked at 85.17 tok/s among six speculation settings, using depth 4 and a 0.40 probability threshold. Each launch passed the arithmetic check and completed five full replies. All six raised board-memory growth warnings. Those readings include the desktop and do not isolate the model process.

Draft fusion screened at 85.47 tok/s. With two warm-ups and matched idle VRAM, it reached 73.25 and 72.78 versus controls of 70.74 and 72.29 (+3.54%, +0.68%). All 20 changing replies reached 1,024 tokens and all four arithmetic checks passed. Neither direction met the v0.3 reference of 82.77. Three launches flagged board-memory growth and one was inconclusive. Leave fusion disabled.

### Final 32K selections · first four models

| Model | Standard desktop route | Fastest retained option | Sustained decode vs v0.3 (tok/s) |
|---|---|---|---|
| Qwen4 35B | Original width 8 with verified profile and sufficient headroom; conservative fallback otherwise | Keep standard. | 169.25 vs 174.07; below reference |
| Inkling 2 Mini | Standard sampling; greedy depth 6 at 0.70 | Greedy 0.65 by explicit request only | 181.28 vs 168.84; earlier sustained slowdown prevents automatic switching |
| Cascade-3 30B | IQ4_XS standard | Capped Q4 assistant, 9,728 MiB cache request, opt-in | 129.22; no v0.3 result |
| Gemma 4 26B | Standard general chat | Persistent greedy text worker, opt-in | 226.32 vs 223.67 standalone; different delivery paths |

These are retained configurations, not a claim that all four cleared automatic selection. Keep 1,536 MiB reserve where supported. No experimental path overrides the original automatically. Evidence: [restored](../evidence/restored05.json), [readiness](../evidence/readiness05.json), [stability](../evidence/stability05.json), [worker](../evidence/worker05.json).

All seven models loaded through the assembled runtime with historical launcher fallback disabled. Each exposed 32,768 tokens, refused a conflicting load with HTTP 409, returned exactly 112 for 14 × 8 and unloaded. Peak board use across these checks was 15,326.40 MiB; the hottest reading was 86 °C. These short checks verify capacity and routing only.

The temporary TLS relay listed seven models and streamed the correct Qwen4 answer in 17 packets. The relay refused a management request (404), an idle request (409) and an attempt to switch models (409). The test used fresh credentials on loopback. It did not test a physical laptop, LAN reachability or the user's firewall.

The [installer check](../runtime/clean_setup05.py) covers seven empty-home scenarios, one per model. It exercises the setup and receipt code using local fixtures, with simulated network, dependency installation, builds and conversions. The Rust CLI also found all seven bundles with a custom root containing the assembled runtime and no legacy checkout. [TLS testing](LAPTOP-05.md) is confined to loopback. The installed desktop and LAN services remain separate.

Control Center v2 (`bash core05.sh rust2`) ports the Design Lab desktop workflow to the native Rust client. The original Rust layout and Electron remain separately launchable. Offline pointer tests exercise tab selection, per-model drafts, context choice and theme switching. Shared transport tests cover loading, refusal to replace a running model, streamed Unicode, reasoning and unloading.

Both desktop builds expose [first-run setup and optional model downloads](DOWNLOADS-05.md). The local audit checked 51 file sizes and SHA-256 hashes (195,152,811,313 bytes), with downloads disabled. All seven engine components were found locally. This validates reuse of the workstation files; a complete installation from an empty machine remains untested.

Run [RF Core](../rf-core/README.md) separately from the installed v0.4 service. All measurements use the same desktop RX 9070 XT on PCI 0d:00.0. A GPU lock serializes launches. Each test has a timeout below ten minutes, a 15,850 MiB whole-board limit, a 100 °C stop threshold and a 2 GiB available RAM floor.

## 32K decode versus v0.3

### Restored Qwen profiles

At 32K, the staged desktop service selects the original Profile A settings when there is sufficient memory. Qwen4 uses the original drafter, width 8, NVFP4 KV, direct PLE, automatic swaps, decay 0.85 and interval 1. It requires the local SHA-256 verified expert profile and at most 800 MiB idle board usage. Qwen3.8 uses MTP-4, minimum probability 0.5, 4,096-token chunks and checkpoints, and at most 652 MiB idle board usage. Both reserve 1,536 MiB. Higher memory pressure or larger contexts keep the conservative settings. The private expert file is not distributed.

`python3 -B runtime/check_qwen03.py` runs the two original workloads three times each. Qwen4 uses a greeting then two timed replies. Qwen3.8 uses four document checks and five short questions before one timed reply. Each launch ends with a separate arithmetic check. These are short-prompt measurements; the earlier sustained results below are different tests.

[Staged 32K sustained recheck](../evidence/restored05.json): after two coding warm-ups Qwen4 generated 20 × 1,024 tokens at 169.25 tok/s (−2.77% vs 174.07), peaking at 15,833 MiB. Muse generated 12 × 1,024 at 95.49 (+0.15% vs 95.34) but slowed 9.33% between thirds. Both reached 93 °C and triggered whole-board memory warnings. The corresponding end-of-reply process counters changed by under 2 MiB each, so these warnings do not establish a model memory leak. Both arithmetic checks passed. Qwen3.8 missed its 652 MiB idle limit twice before loading. No promotion.

[Replay measurements](../evidence/qwen03.json): the initial alternating session used a greeting for both models. Qwen4 pooled 148.69 tok/s including its first 86.3 tok/s request. Qwen3.8 pooled 79.86 tok/s. The original Qwen3.8 document warm-up yielded 74.1, 83.7 and 87.6 tok/s (arithmetic mean 81.80 vs 82.77, −1.17%). All 12 document, 15 short and three additional arithmetic checks passed. Peak 15,249 MiB and 80 °C.

Qwen3.8's separate MTP-3 fallback with 2,304 MiB reserved passed arithmetic and generated nine complete replies at 78.28 tok/s vs 82.77. Peak 15,037 MiB and 84 °C. It did not clear the stability gate and does not fill the missing MTP-4 result. See the [RDNA 4 review](RDNA4-REVIEW.md) for independent kernel research.

Three consecutive Qwen4 launches pooled 161.24 tok/s across six generations vs 174.07 (−7.37%). The first replies pooled 145.81, the second 180.33. The second replies alone exceed the baseline but are not the original metric. All three arithmetic checks passed, peak 15,315 MiB rounded up and 85 °C. Neither Qwen replay establishes parity.

### Release candidate recheck

All 62 timed replies reached 1,024 tokens, and all six arithmetic checks passed. Two of five configurations cleared the sustained check. The earlier Inkling slowdown and Mistral control drift still preclude automatic selection. Keep safe routing as the default.

| Model | v0.3 tok/s | Sustained tok/s | Replies | Last vs first third | Peak MiB | Check |
|---|---:|---:|---:|---:|---:|---|
| Muse | 95.34 | 96.66 | 9 | -6.18% | 14,550 | slowdown |
| Inkling | 168.84 | 181.28 | 16 | -4.77% | 13,981 | passed |
| Qwen3.8 | 82.77 | 81.13 | 7 | +4.95% | 15,233 | below v0.3, memory warning |
| Mistral | 82.10 | 83.57 | 8 | +4.25% | 14,313 | passed |
| Qwen3.8 | 82.77 | 77.87 | 7 | +21.39% | 15,224 | below v0.3, memory warning |
| Qwen4 | 174.07 | 166.16 | 15 | -3.96% | 15,361 | below v0.3, memory warning |

One Qwen4 launch was refused before loading. Its retry waited for the stricter idle limit. Engine VRAM grew in two steps totaling 18.73 MiB on Qwen4 and rose 6.65 MiB on the second Qwen3.8 run. The first Qwen3.8 run recorded board telemetry only. Neither profile is qualified for automatic use.

The [runtime, relay and sustained evidence](../evidence/readiness05.json) contains only measured fields. Each timing loop used two full coding warm-ups, varied the world name in the prompt, generated 1,024 tokens per reply for at least 90 seconds, then checked arithmetic. The reference is the fixed v0.3 short-prompt result. A pass here still requires separate matched comparisons before a default changes.

Board readings include the desktop. Where available, `drm_end_mib` separately records the engine's GPU allocations after each reply, deduplicated by DRM client. It is diagnostic only. The whole-board limits and growth check remain active. A memory warning alone cannot establish a leak.

Reproduce the table from private measurements with `python3 -B runtime/readiness05.py FIRST_RUN runtime.jsonl tls.json --resume NEXT_RUN --markdown`. Omit `--markdown` for the JSON export. A Qwen4 preflight blocked by idle VRAM has no generation measurements and is counted separately. All completed repeats are retained.

### Sustained checks after desktop integration

The [optional Gemma worker](../evidence/worker05.json) served 27 streamed 1,024-token replies in one process at 32K, after correct answers to 14 × 8 and a follow-up adding 7. The second turn used a non-streaming request. Pooled decode was **226.32 tok/s** over a 123.42 s request loop, +1.18% versus the v0.3 standalone rate of 223.67. First-to-last thirds changed −0.15%. Peak board usage reached 15,438 MiB and the hottest sensor reached 92 °C. The service recorded usage and unloaded the process. This measures generation including reasoning, without grading the code.

`RF_GEMMA_FAST=1` on the staged service opts into the local worker for greedy 32K text. It requires the separately built worker, local ranking file and sufficient idle VRAM. The source ZIP does not bundle those artifacts. Other settings use the regular route. The measured gain did not clear the 2% promotion threshold.

[Per-response telemetry](../evidence/replies05.json) covers 53 complete 1,024-token replies with varying world names. All three arithmetic checks passed. Compare these sustained rates to the short v0.3 reference with caution.

| Model | v0.3 reference | Sustained tok/s | Seconds | Last vs first third | Peak board MiB |
|---|---:|---:|---:|---:|---:|
| Qwen3.8 | 82.77 | 81.28 | 159.6 | −0.41% | 15,527 |
| Inkling | 168.84 | 180.39 | 154.8 | −12.57% | 14,356 |
| Muse | 95.34 | 94.50 | 154.4 | −4.64% | 14,909 |

Qwen3.8 triggered the cross-request growth guard. The other two had inconclusive board-memory excursions; GPU measurements include desktop allocations. No automatic promotion. Following this check the 32K greedy Inkling p65 route also requires explicit `RF_INKLING_P65_TRIAL=1` on the service.

### Initial paired screens

Use [v0.3 Profile A](PROFILE-A.md) for every version comparison. These are short Adventure coding prompts with 1,024 generated tokens including reasoning. Context is reserved capacity. Warm-up, software and placement differ between releases. Gemma’s v0.3 result used a standalone prototype; v0.5 used a server. Cascade replaced Bolt and has no v0.3 measurement.

For models with a v0.3 measurement, both candidate launches must individually match or exceed that rate before promotion. Paired wins against a slower control alone cannot qualify. A missing historical result is marked N/A.

| Model | v0.3 base tok/s | v0.5 trial tok/s | vs v0.3 |
|---|---:|---:|---:|
| Qwen4 | 174.07 | 173.40 | -0.39% |
| Inkling | 168.84 | 184.35 | +9.19% |
| Qwen3.8 | 82.77 | 73.18 | -11.59% |
| Mistral | 82.10 | 84.56 | +2.99% |
| Muse | 95.34 | 101.16 | +6.11% |
| Gemma | 223.67 | 194.08 | -13.23% |
| Cascade | N/A | 124.36 | N/A |

Rates are pooled by decode time. The [six replay trials](../evidence/replay05.json) and the capped Cascade confirmation are measurements, not guarantees of a stable default. The initial short warm-up screen and live matched controls are diagnostic only. The controls measure run-to-run variation and check whether the candidate beats the current launcher in both orders.

### 32K follow-up measurements

Qwen4 passed the 174.07 floor in both launches (175.53, 174.50; pooled 175.02). All 12 timed responses reached 1,024 tokens and all four arithmetic checks passed. With 0.33% control drift, the 115% profile gained only 0.96% and 0.70% over the matched packed control. Keep it experimental. Peak board usage reached 15,755.57 MiB and 90 °C.

The [rechecks](../evidence/floor05.json) preserve unsuccessful runs. Qwen3.8 MTP4 at 0.40 with 1,536 MiB reserved reached 81.55 and 83.61 tok/s (pooled 82.57). It beat MTP3 in both orders but missed the 82.77 floor on one launch. All four launches flagged ten consecutive rises in VRAM after warm-up. This is a warning, not proof of a leak. Calibration now checks equal warm-up counts and reports each candidate rate separately.

With two full coding warm-ups, Qwen3.8 at 0.40 pooled 85.25 tok/s (82.72 and 87.93). The 0.35 trial averaged 83.92 and lost in both orders. The controls drifted 6.29%, and the largest flagged rise was only 0.81 MiB. No automatic promotion.

Gemma’s standalone 32K path with 3,702 GPU experts averaged 222.11 tok/s on Adventure and 250.45 on SQLite across three launches. All 18 answer checks passed. The 223.67 baseline applies to Adventure only. Peak usage was 15,429 MiB at up to 84 °C. Keep this result separate from HTTP serving.

At 13,984 MiB the standalone Gemma test held 3,752 experts on the GPU. Adventure reached 225.90 and 228.29 tok/s (mean 227.09, +1.53% vs v0.3). Matched gains were 1.64% and 2.09%. SQLite fell from 251.46 to 246.31. All 24 checks passed, though token sequences changed. The faster Adventure profile remains experimental because the first gain missed 2%.

Qwen3.8 retained its 4,096-token prefill chunk: 86.78 and 88.17 tok/s, pooled 87.47 (+5.67% vs v0.3). The 2,048-token trial reached 84.71 and 84.16. All four launches passed arithmetic. Each timed prompt was just 92 tokens; this does not measure long prefill speed. A growth warning remained, with flagged rises under 0.88 MiB. Keep automatic settings unchanged.

Increasing the budget again to 14,048 MiB placed 3,772 experts on the GPU but reduced Adventure to 220.65 tok/s and SQLite to 242.27. All 24 checks passed. Retain 13,984 MiB for standalone Adventure follow-up.

Qwen3.8’s 91.47-second variable-prompt check returned seven complete generations and correct arithmetic. Pooled decode was 82.66 tok/s, 0.11 below the v0.3 fixed-prompt reference. Whole-board VRAM ended 6.61 MiB higher, with a largest flagged consecutive rise of 0.42 MiB. The growth check blocked automatic promotion despite improving throughput during the test.

Standalone Gemma at 13,984 MiB completed 34 cycles in 329.07 seconds (373.77 seconds including startup and checks). The Adventure median reached 228.18 tok/s (+2.02% vs v0.3); SQLite reached 247.21. All 40 checks passed, repeated token sequences matched, and the combined median changed +0.04% from the first to the last third. Peak VRAM was 15,602 MiB and both temperature sensors peaked at 92 °C. This qualifies the standalone stability test only.

Qwen3.8’s longer confirmation completed 15 × 1,024 tokens in 190.30 seconds at 85.37 tok/s (+3.15% vs the fixed v0.3 reference) with correct arithmetic and a 1.62% slowdown. Peak board use was 15,673.76 MiB at up to 88 °C. Board usage rose 6.37 MiB net; the largest flagged consecutive rise was 1.11 MiB. This warning persisted at both durations, so stability remains unqualified. These counters include desktop activity and cannot identify a memory leak.

### Runtime diagnostics

The [32K repeats](../evidence/confirm05.json) reached 174.71 tok/s on Qwen4 (+0.37% vs v0.3) and 82.65 on Mistral (+0.67%). Neither cleared 2%. Control drift was 11.66% and 15.38% respectively, and Mistral’s idle memory differed too much. Gemma's 1,536 MiB reserve failed the separate quality check: the board guard stopped the trial before any answers. Keep this profile out of automatic selection.

The six sustained checks lasted 90–97 seconds each. Qwen4, Mistral and Gemma passed. Inkling and Muse slowed by 11.08% and 8.37% between the first and last thirds. Qwen3.8 flagged memory growth. Gemma peaked at 15,833 MiB, only 17 MiB below the board limit. Cascade’s first confirmation had 15.34% control drift. Its [reverse confirmation and sustained run](../evidence/stability05.json) passed: 3.31% drift, 124.36 tok/s paired and 129.22 tok/s over 12 replies in 96.61 seconds. Peak usage was 15,121.18 MiB at 88 °C with no sustained growth. The capped route is opt-in at 32K.

The first Cascade comparison used Valinor/native/native/Valinor. At 32K the Q4 DFlash2 draft with a 9,728 MiB cache request reached 110.50 tok/s pooled versus 49.54 native. The engine logged a 9,764 MiB expert pool. A separate run passed all five checks including three keys retrieved from 29,172 prompt tokens. Peak board use across those runs was 14,726.23 MiB, maximum sensor temperature 83 °C. The reserve field was absent in native metadata even though both commands contain `--fit-target 1536`. Whole-launch telemetry flagged growth during these runs; the confirmation records a second interval after warm-up. The initial result alone cannot enable auto-routing.

Use `check_core05.py` with a new `--output` JSONL file for each service regression. It tests reported capacity, active-session conflict handling and a short answer. `context_evidence05.py` validates a complete set of 28 model/window combinations. `replay05.py` previews paired trials by default; `--run NEW_DIRECTORY` starts them. `stability05.py` performs the last sustained check with a 90-second minimum by default. Rates from short and warmed or sustained workloads must be interpreted separately.

The six paired trials ran control, candidate, candidate, control. Each launch passed arithmetic and completed two timed generations after a full coding warm-up. A repeatable improvement requires over 2% in both orders, idle VRAM within 128 MiB, control drift at most 5% and no sustained growth after warm-up. Inkling and Gemma passed this initial screen. Qwen4 and Mistral had excessive drift; Muse and Qwen3.8 lost in reverse. These checks do not change the version comparison above.

### Context matrix

[All 28 combinations](../evidence/context05.json) passed on the first attempt, including the active-model conflict check, reported capacity and exact arithmetic answer. The highest board usage was 15,340.21 MiB (Gemma at 32K), and the highest sensor reading was 78 °C (Muse). The 32K runs selected the greedy-speed policy; only Inkling used the p65 route. The three larger windows selected the chat policy. All arithmetic probes used temperature zero. This checks service configuration and a short reply, not retrieval through a filled window.

| Models | 32K | 64K | 128K | 256K |
|---|---:|---:|---:|---:|
| Qwen4, Inkling, Gemma, Cascade, Qwen3.8 | 32,768 | 65,536 | 131,072 | 262,144 |
| Muse, Mistral | 32,768 | 65,280 | 130,816 | 261,888 |

EXL3 reserves 256 tokens. At 32K the launcher adds an extra cache page so all seven routes expose the full minimum.

## Packaging

A separate offline rebuild from the extracted candidate sources compiled RF Core and Control Center with locked Rust dependencies and bundled Design Lab from a clean `npm ci --offline --ignore-scripts` installation. All 29 offline Rust and nine Electron tests passed. Two opt-in live Rust tests were skipped. The dependency caches were already available. The Electron executable is a separate first-use download.

Run these commands from the repository root. The first checks the packaging
rules offline with temporary synthetic archives and the local RF Core manifests.

```sh
python3 -B -S -m unittest -v tests.test_release_local
```

For a local build **after reviewing and committing the complete 0.5 tree**:

```sh
python3 -B release_local.py --output build/release
(cd build/release && sha256sum -c RadeonFoundry-0.5-source.zip.sha256)
```

The builder reads one committed Git HEAD, requires `VERSION` to contain `0.5`,
and ignores staged, modified and untracked work. Use a complete local checkout
with trusted code. It prints the commit, ZIP and checksum paths. It replaces
same-named outputs after the extracted Python suite succeeds. The checksum
detects changes; it does not authenticate the publisher.

Keep the `RadeonFoundry-0.5/` layout intact. RF Core uses `rf-core/engines.json`,
`rf-core/models.json`, the shared `control-center/src/service.rs` transport and
top-level notices. Desktop service sources live under `rf-core/desktop/service/`
with routing helpers in `rf-core/desktop/`. Packaging does not install, start
or update a service. To check Rust separately from the extracted root with a
cached toolchain and dependencies, run:

```sh
cargo test --manifest-path rf-core/Cargo.toml --locked --offline
```

The ZIP check runs Python unittest discovery from the extracted root, desktop and service directories with a
temporary home and restricted environment. It does not enforce network isolation,
compile Rust, run live service or GPU checks, or certify model performance.

Only selected regular Git files qualify. Exclusions cover local credentials,
private and unlisted evidence, build outputs, engine binaries, weights, symlinks
and LFS pointers. Four named PNG/RGBA artwork assets are binary exceptions.
The evidence list preserves the repository's existing reports and test inputs.
Filename and content checks catch common credential patterns only. Review the
actual committed contents, including patches, artwork and evidence, before sharing.
See [RF Core provenance](../rf-core/PROVENANCE.md) for outstanding third-party
licensing checks. This command produces local files only.

## Additional private validation

[RDNA 4 trials](RDNA4-REVIEW.md) use temporary binaries and synthetic prompts.

The workstation-only `python3 -B runtime/check_clients05.py` check requires both prepared coding binaries and a free GPU. It runs Rust's HTTP client and the Electron preload/IPC handlers against a temporary service with a random key, isolated state and an ephemeral loopback port. The Electron test substitutes the window and renderer. It checks actual generation, streaming, the numeric answer and unloading; it does not verify mouse input or physical laptop access. The regular tests skip live generation.
