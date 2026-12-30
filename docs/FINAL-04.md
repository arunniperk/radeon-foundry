# Radeon Foundry 0.4 · local validation

The desktop and inference share one RX 9070 XT (gfx1201). The workstation has a Ryzen 7 5800X and 64 GB RAM. The portable source package excludes private weights, machine-specific compiled workers, desktop service credentials and raw conversations. The published v0.3 configuration stays in place.

## Decisions

**Reopened 32K validation:** use a 1,536 MiB engine reserve or fit target where supported. The board guard still applies independently. The earlier numbers below retain their original settings. The new targets in tok/s are Qwen3.8 85, Bolt 95, Qwen4 180, Inkling 175, Mistral 85, Muse 105 and standalone Gemma 220. EXL3 and Inkling retain their explicit placement settings. Gemma's standalone prototype uses an absolute allocation budget. No reserve flag is inferred for those engines.

The separate [seven-model KV investigation](KV-INVESTIGATION.md) records adapter compatibility and native cache controls.

### 32K reserve recheck

[Sanitized launch evidence](../evidence/recheck1536.json) records the short Adventure coding prompt at 32,768 tokens of capacity, temperature zero, including reasoning. Each server comparison uses A/B/B/A order with three 1,024-token generations per launch. A greeting precedes every launch's measurements. Warm comparisons also discard one full coding response. Rates pool equal-length generations by elapsed decode time. A candidate must improve both adjacent pairs by more than 2%, with at most 128 MiB between the lowest and highest idle VRAM readings. Every completed comparison also checked for the answer 112. Code was not executed.

| Model | A → B | A tok/s | B tok/s | B change by order |
|---|---|---:|---:|---:|
| Qwen3.8 MTP4 | minimum 0.5 → 0.4 | 78.63 | 81.69 | +10.68%, −2.94% |
| Qwen3.8 MTP4, warm | minimum 0.4 → 0.5 | 83.54 | 82.71 | −2.41%, +0.51% |
| Qwen3.8 MTP4, warm (unmatched) | minimum 0.4 → 0.45 | 83.15 | 80.55 | +4.99%, −10.41% |
| Bolt LiLiCorr3, warm | 8 → 6 CPU MoE layers | 83.14 | 83.74 | +1.76%, −0.31% |
| Bolt LiLiCorr3, warm | microbatch 128 → 64 | 81.86 | 83.21 | +2.26%, +1.03% |
| Qwen4 NVFP4 | stock → 115% draft threshold | 175.67 | 175.89 | +0.05%, +0.19% |
| Qwen4 NVFP4, warm | 115% → 115% with tile 4, groups 32 | 176.38 | 173.72 | −2.22%, −0.78% |
| Inkling | DSpark6 → 7 | 171.71 | 171.98 | +0.16%, +0.14% |
| Inkling DSpark6, warm | minimum 0.70 → 0.65 | 165.97 | **182.05** | **+9.46%, +9.92%** |
| Muse, warm | DFlash2 depth 15 → 14 | 101.20 | 102.71 | +2.01%, +0.97% |
| Mistral, warm (unmatched) | split 352 → 344 | 83.51 | 86.32 | +3.19%, +3.53% |
| Mistral, warm reversed (unmatched) | split 352 → 344 | 82.88 | 75.01 | +5.43%, −21.04% |
| Mistral, warm confirmation (unmatched) | split 352 → 344 | 88.84 | 88.63 | +1.55%, −1.96% |

**v0.4 baseline closed before Valinor.** The final Mistral check produced 12 complete replies and four correct arithmetic answers. Idle usage ranged from 415 to 919 MiB. Both splits exceeded 85 tok/s in this run, but neither a matched comparison nor a repeatable improvement was established. Retain split 352. Across the reserve recheck, 14 four-launch comparisons yielded 168 timed generations, plus three standalone Gemma launches. Only Inkling 0.65 cleared the paired gain rule. The original seven-model results include Bolt; Cascade is a separate replacement.

The reverse Mistral run also exceeded the idle-memory tolerance (203 MiB spread). Its final split-344 launch fell to 66.49 tok/s. Keep split 352. For Muse, keep depth 15 because the second comparison gained only 0.97%. Qwen3.8 retains 0.5; the apparent advantage of 0.4 changed direction. Bolt retains eight host layers and microbatch 128. Qwen4 retains 115% on the strength of earlier mixed-workload tests; the new Adventure comparison was effectively tied.

For greedy Inkling, use `INK_SPEC=32:6:p0.65 ./run.sh inkling` or `python3 runtime/inkling_local.py p65` on the development workstation. The previous greedy preset and sampled chat configuration remain available.

In a [separate 95-second check](../evidence/inkling-sustain.json), the same Inkling server produced 16 consecutive 1,024-token replies with different world names. Throughput was 174.73 tok/s during decode and 172.49 tok/s including request overhead. The final answer was 112. Peak board usage reached 13,934 MiB. Memory temperature reached the 90 °C caution threshold; the guard recorded no sustained allocation growth or stop. The 175 tok/s goal was met on the matched short benchmark and narrowly missed on varied prompts.

Standalone Gemma with MTP3, a 13,824 MiB allocation budget, 3,702 resident experts and batch 64 produced 225.07, 227.38 and 224.49 tok/s on Adventure (225.64 pooled). SQLite pooled 250.41 tok/s. All 18 checks passed. Board use peaked at 14,942 MiB and temperature at 86 °C. This is a separate one-shot engine result.

Exclude the initial Mistral series and the first warmed series from decisions because starting VRAM differed by more than 128 MiB. In the warmed series, the last control started at 823 MiB versus 397 MiB on the first three launches. Exclude the initial Bolt logs with truncated launch arguments. Muse's depth 16 was incompatible with this draft model and is now rejected before loading.

- **Mistral:** keep EXL3 2.60 bpw. In the separate 32K [3.12 bpw trial](../evidence/nemo312.json), the 2.60 control pooled 83.71 tok/s. The 3.12 model reached 42.60 without drafting, 36.30 with MTP1, 30.99 and 30.65 with MTP2, and 25.10 with MTP3. The new engine and quantization changed together. Vision, tracing, the Python expression and arithmetic passed; ordering failed. An initial long-prompt attempt exited with signal 13. The text-only retry with 512-token prefill chunks, prompt caching disabled and 3,072 MiB reserve retrieved all three codes at 29,165 tokens.

- **Qwen4:** retain the 115% DFlash2 threshold. The two matched pooled gains were 6.69% and 5.81%. The 168.44 tok/s replay combined Adventure and SQLite. The older 174.07 tok/s Adventure-only reference used a different workload.
- **Gemma:** keep KVMem available for long-prompt decode, +8.16% pooled after 24,066 tokens. Keep the native rolling window for short replies. The 32K–256K capacity sweep used 24,052 actual input tokens. See [Profile B](PROFILE-B.md) for placement, time to answer and limits.

## Five further 32K comparisons

For each pair use A/B/B/A order, one warm-up per launch and two greedy 1,024-token Adventure generations. Compute a harmonic mean for each launch, and compare B against its adjacent A in each direction. Retain only gains strictly above 2% in both directions. The engine rates include reasoning. Arithmetic checks verify 14 × 8; they do not establish code correctness. No generated programs were executed. Use `python3 -B runtime/final_screen.py /path/to/final` on the workstation to inspect the underlying results. The private logs point to their corresponding run directories.

The 15,850 MiB board ceiling includes the display. Workers stop at 100 °C junction or memory and have a ten-minute launch limit. The original Mistral harness enforced the board guard but did not save temperature peaks. `BOLT_CTX=32768` enables the larger Bolt CLI context; `RF_EXL_FULL32=1` reserves the extra EXL3 page for a usable 32,768 tokens at the 32K setting.

| Model | A → B | A, B, B, A (decode tokens/s) | Paired change |
|---|---|---|---|
| Mistral 5 Nano 2.60 bpw | split 352 → 344 | 74.20, 82.15, 82.95, 82.28 | +10.71%, +0.81% |
| Qwen3.8 | MTP4 minimum 0.5 → 0.4 | 66.09, 63.49, 69.30, 71.03 | −3.93%, −2.43% |
| Nemotron Bolt | LiLiCorr4 minimum 0 → 0.15 | 80.06, 79.80, 78.43, 78.66 | −0.33%, −0.29% |
| Muse Glimmer | DFlash2 depth 15 → 14 | 101.29, 101.44, 101.69, 101.99 | +0.15%, −0.30% |
| Inkling | DSpark6 default → R17 | 167.91, 168.31, 168.36, 167.96 | +0.24%, +0.24% |

None of the five candidates cleared 2% in both directions. The [sanitized results](../evidence/final-04.json) cover 20 accepted launches and 40 timed generations. The first Muse comparison was excluded because two launches started above the 1,200 MiB idle limit. The final Gemma check retrieved LARCH exactly from 24,052 prompt tokens with a 4,096-token GPU budget, 12,112 MiB peak board use and 76 °C peak temperature.

## Final Qwen4 run

With the 115% threshold at 32K, one server generated 15 replies of 1,024 tokens over 95.8 seconds. I varied the adventure world name each time. Harmonic mean decode was 164.65 tok/s, with 160.34 tok/s including request overhead. Peak board use was 14,476 MiB and the hottest reading was 92 °C. The final arithmetic reply was exactly 112. This short stability check does not establish longer-term thermal behavior.

## Desktop clients

[Rust Control Center](../control-center/) and [React Design Lab](../design-lab/) are separate desktop applications. The React client runs in a packaged Electron window. The desktop process holds the service credential and the renderer uses a restricted set of model and monitoring commands. Both applications use the same active model. The source archive includes application code and artwork; local builds require their toolchains and dependencies.

React passed all 28 model/context selector checks, activity navigation and prompt composition. An isolated client exercised the live desktop interface at Qwen4 256K capacity: load, 14 streamed updates, answer 112 and successful unload. This was a short prompt, not a full 256K retrieval test.

## Local package checks

Run `python3 -B -m unittest discover` and `python3 -B release_local.py` from the source worktree. The latter selects committed sources, creates a deterministic ZIP and checksum, and runs tests against an extracted copy. This does not create a Git tag, remote release or deployment.
