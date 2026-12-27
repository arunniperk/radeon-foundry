# Desktop inference at 32K and above

Local v0.3 • RX 9070 XT, gfx1201 • 27 December 2026

The minimum is 32,768 usable input and output tokens combined. Muse and Mistral allocate 33,024 cache positions at 32K so their reserved 256-token page fits. Larger EXL3 windows continue to report their actual limits. Never reduce context to satisfy a memory budget. Keep 15,850 MiB as the whole-board cutoff and 100 °C as the junction and memory cutoff.

## Screens

Use `desktop_policy.EXPERIMENTAL` for all improvement percentages. The frozen 32K baselines in tok/s are Mistral 82.10, Qwen3.8 82.77, Bolt 83.13, Muse 95.34, Inkling 168.84, Qwen4 174.07 and Gemma 223.67 (standalone). Require ≥5% over that baseline on both candidate launches and the final retest. A faster fresh control raises the threshold; a slow control can never lower it. Reject old calibration files without this baseline. Do not reset the comparison between launches.

Qwen4 wave specialization: 179.05 tok/s vs 172.70 in the paired control (+3.68%) and 174.07 in the previous experiment (+2.86%). Peak 15,766 MiB. Both wave launches passed arithmetic but only one exceeded 182.77 tok/s. Do not promote. The separate acceptance build returned 167.38 vs 168.80; no prefix-check counter was found in its captured log, so execution of that path remains unverified.

Retest order by previous desktop decode rate: Bolt (53.30), Qwen3.8 (72.26), Mistral (77.40), Gemma (86.30), Muse (95.84), Inkling (151.72), Qwen4 (152.81). Run the desktop setting first and last, with each candidate tested twice in reverse order. Use `build/rf-rollout32.py` to compare, then start a new process through the launcher plan and repeat both generations. Save only a confirmed winner; leave the desktop fallback when the winner cannot be replicated. A historical result or standalone prototype is never treated as a new server control.

Adventure: a short coding prompt, temperature zero, 1,024 generated tokens including reasoning. Pool equal token counts by decode time. This measures allocated capacity, not performance with a full prompt. Correct arithmetic and safe VRAM are necessary but insufficient for endurance qualification.

| Model | Evidence so far | Decision |
|---|---|---|
| Qwen4 STQ | Packed 174.07 tok/s over three launches; current desktop 169.55 over two. Control drift and 15,846 MiB packed peak. | Keep desktop. |
| Inkling IQ3 | Greedy DSpark-6 168.84 tok/s over three launches, 14,488 MiB peak. | Compare a fresh control. |
| Gemma QAT | Ranked Mofumofu MTP3 223.67 tok/s over three launches, 18/18 checks, 15,505 MiB peak. Server at 1,536 MiB reserve stopped at 15,861.6 MiB. | Save ranked CLI separately; keep server fallback. |
| Bolt | First depth 3 result 83.13. Matched retest with eight CPU layers: depth 3 pooled 79.51 (−4.4%), depth 4 pooled 77.25 (−7.1%). Desktop 53.68. | Six checks passed; neither reached 87.29. |
| Qwen3.8 | At 1,536 MiB reserve, depth 3 gave 69.18 and 71.40 tok/s. Depth 4 stopped at 15,901 MiB. The two controls also differed by more than 10%. | Exclude the round and use 2,304 MiB reserve. |
| Mistral | Full 32,768: split 352 pooled 82.10 vs split 368 at 78.89 tok/s. Four launches, four arithmetic passes. | Compare split 352 to fresh desktop. |
| Muse | Full 32,768: 95.34 tok/s, 14,769 MiB peak. | Keep existing draft depth. |

## Completed desktop recovery run

`rf-32-recovery.log` retained all desktop fallbacks. Mistral split 344 gave 85.05 and 85.83 tok/s (85.44 pooled, +4.1%, below 86.205). Qwen3.8 MTP4 with 2,304 MiB reserve gave 68.53 and 66.97. Muse dynamic returned 41.86 once; idle VRAM checks excluded five other launches. Mistral also skipped two launches. Inkling greedy returned 155.71 and 171.34. Gemma server at 2,048 MiB reserve gave 81.52 and 86.19. Qwen4 packed gave 166.25 and 160.62, balanced 165.00 and 164.52. No qualifying improvements. The Qwen4 desktop replay gave 156.9 then 37.7 despite 94.8% expert hits on the second request; 60.79 pooled is unstable. Arithmetic passed. The cause is unknown.

## Engineering work

The Bolt launcher replay returned 54.31 tok/s on the fallback with the expected answer. The launcher replay check now uses both raw timings, requires 32,768 tokens and verifies the measured idle and peak memory against the proposed profile. A board cutoff ends the full test batch, including when teardown has already cleared the engine's stop reason.

1. Benchmark the five requested models at 32K; preserve arithmetic failures and startup exclusions.
2. Test isolated Caldera expert wave scheduling and Gemma attention split limits on gfx1201. Krater's Windows gfx1100 build is a design reference only.
3. Compare draft depths and CPU-checked GPU acceptance. Shadow checks measure agreement; they still pay CPU verification costs. Adaptive selection needs stable accepted-token timings.
4. Reuse learned Qwen4 and Gemma expert rankings. Compare Mistral GPU/CPU splits. QEngine's CUDA layouts do not interchange with these weights.
5. `desktop_policy.py` consumes explicit completed benchmark logs. Compare two or more launches against fresh controls, reject >10% rate spread, require every candidate launch ≥5% ahead of the median control. Record the best median by model. Wizza inspired the calibration approach.
6. Use observed board growth by profile, a 128 MiB margin below the stop threshold, per-engine idle bounds and the explicit EXL3 page reservation. This policy is specific to this machine.
7. Select eligible 32K profiles at load. Fall back to desktop settings for other contexts or insufficient headroom. Benchmark scripts bypass calibration.
8. Enforce the thermal and memory guards continuously. Stop rather than restart a live request with a different context.
9. Bolt-only experimental disk prompt cache: opt-in via `~/.local/share/rf-launcher/enable-bolt-cache` before loading. Dedicated mounted SSD, owner-private `rf-private-bolt-kv`, 512 MiB RAM and 4 GiB disk target. Files can contain sensitive prompt material. Removing the marker disables future loads; existing files remain. Disabled by default. Never use Inkling persistent restore here.
10. Monitor shows selected profile and MiB remaining before the guard. It retains no message bodies.
11. Check model files for the seven approved families in `~/Models` when opening the picker. This is presence detection, not integrity verification or execution of unknown models.
12. Native desktop picker combines model, window, active model and VRAM status in one view. The classic two-dialog fallback remains available with `RF_CLASSIC_MENU=1`. Quartermaster informed the memory and launcher design.

Runtime files live under `~/.local/share/rf-launcher` and `~/RadeonFoundry/build`. No public release or tag is involved. All endurance tests are deferred until after the screens.
