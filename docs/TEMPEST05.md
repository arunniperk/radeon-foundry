# Tempest evaluation · RX 9070 XT, Linux

Local development only. [Source](https://github.com/rimuwu1/tempest/tree/a0bc88f8a2717aba16591ded5afc2e0aad81cdfe) compiled for gfx1201 with `bash runtime/build-tempest-local`. The test engine runs in a private home directory on loopback. No installed server, credentials, model weights or desktop defaults are overwritten. The build script assumes the workstation's existing ROCm SDK and Python tools. See [sanitized measurements](../evidence/tempest05.json).

## Qwen4 · same weights

### Local 32K coding settings

The workstation's v0.5 clients share two optional profiles. Select 32K. Other context sizes and high idle VRAM use keep the standard routes. No weights, executables, credentials or selection markers are included in the source package.

| Display name | Configuration | What exceeded 200 decode tok/s |
|---|---|---|
| RF HIP Direct · Qwen4 | NVFP4, width 8, direct text, temperature 0 | 214.63 and 213.48 across 22 changing, 1,024-token replies per session. Controls with reasoning also off: 195.32 and 200.58. Wall rates: 204.60 and 203.58. |
| RF HIP Rapid · Muse | NVFP4, width 16, private eager allocation, dynamic vision, low effort | Short repeated LRU+TTL code: 228.66. Exact copying: 382.60. Six different short coding prompts: 123.35. The longer changing-prompt run flagged growth. Experimental only. |

These are workload-specific selections. The 174.07 and 95.34 tok/s v0.3 reference tasks had different generation settings. Neither score establishes general improvements in reasoning or code correctness. Qwen4 direct mode is text only. Explicit API reasoning settings and manual desktop temperature changes take precedence. Use the standard profile for Qwen4 images or general reasoning.

**Muse changing names:** 72 LRU+TTL variations per session, each with a 184-token prompt and a 320-token output cap, produced 21,084 tokens per session. At 32K capacity the pooled rates were 231.12 decode and 174.17 wall tok/s; at 256K they were 229.67 and 172.87. Only 36/72 finished normally and 58/72 contained a parseable class or function in each session. No generated code was run. Both arithmetic checks passed. Memory was bounded; the last 18 requests slowed by 9.72% and 9.32% vs the first 18. This exceeds the allowed slowdown. The capacity test did not fill either window.

In Control Center v2 or Design Lab, unload the current model, select 32K, then choose Standard or the saved coding profile. Standard applies to that load without clearing the saved coding setting. The loaded profile follows the actual service route, including fallback when idle board use exceeds 800 MiB for Direct or 850 MiB for Rapid.

On the prepared local workstation, with the staged service idle, run `python3 -B runtime/speed200.py coding qwen4-35b muse-glimmer-30b` to verify the binaries and save 32K, or `python3 -B runtime/speed200.py standard qwen4-35b muse-glimmer-30b` to remove the selections. The latter preserves context preferences. An individual model ID also works. Saved windows load at staged service startup; marker changes take effect on the next model load. Port 11438 and the installed service are independent.

Both sides use the existing 3.000 bpw STQ pack, DFlash2 at width 8, NVFP4 KV, 32,768 positions, direct PLE reads, the same learned expert profile, interval 1, decay 0.85 and a 1,536 MiB reserve. Temperature 0, one active request. The machine began each launch with 517 MiB in use. The repeated screen warms up once, then repeats the Adventure request three times per launch. Rates are the server's reported decode rates, including reasoning. They do not measure code correctness. Protocol-inserted tokens and cached prefixes can make the reported completion count differ from actual newly decoded tokens.

| 32K repeated screen | Control | Tempest | Change |
|---|---:|---:|---:|
| Candidate first | 177.64 | 199.20 | +12.14% |
| Control first | 176.71 | 196.72 | +11.32% |

All twelve requests reached the 1,024-token cap. All four arithmetic checks returned 112. The v0.3 reference was 174.07 tok/s. The candidate peaked at 15,340 MiB, with a maximum observed sensor reading of 89 °C. Short repeats alone cannot establish sustained speed.

### Changing requests

The separate repeated Python LRU-cache prompt from `tools/serve_soak.py` measured 194.65 and 194.84 against 190.55 and 190.94. The 1,024-token output cap and existing STQ pack differ from the upstream Swift benchmark. These short measurements do not represent changing prompts.

Each launch produced 16 replies of 1,024 tokens, with a different world name for each request. Against controls at 171.70 and 175.08 tok/s, the new engine reached 182.78 and 183.34 (+6.45% and +4.72%). Wall-clock throughput was 179.13 and 179.65 tok/s. All four arithmetic checks passed. All four memory traces flagged growth: the prompt length changed from 68 to 69 tokens and engine allocation rose about 28 MiB before leveling off. This association alone does not establish the cause. The first comparison is ineligible for automatic selection.

The separate selector build uses `python3 runtime/tempest_threshold05.py`. It scales only the probability cutoff for proposing a draft window and counts windows differing from the original policy. Target verification stays enabled. The local 200 tok/s goal requires both changing-request candidate launches to exceed 200, in addition to the standing paired stability checks.

Five changing requests per launch gave 187.37, 186.42, 182.69, 178.05 and 182.87 tok/s for widths 7, 8, 10, 12 and 16. At width 8, cutoffs of 85%, 100%, 115% and 130% gave 184.71, 186.77, 183.13 and 176.17. The automatic selector initially missed the worker's nested log. Reading the isolated worker logs confirmed 376/2,048, 0/2,048, 409/2,048 and 927/2,304 decisions changed, respectively. Including all four results leaves width 7 first.

**Saved experimental speed profile:** `qwen4:32@tempest-7-nvfp4`, default threshold. After warming both prompt lengths (`RF_SHAPES05=1`), 22 changing requests per launch produced **177.86 and 180.71** against 170.76 and 174.21 (+4.16% and +3.73%). All four launches had bounded memory and returned 112. Both candidates exceeded 174.07, the fixed v0.3 comparison. The 200 tok/s goal remains open. These figures do not establish a width-7 advantage over width 8, which used a different warm-up and request count.

### Width 7 follow-up

Width 8 with both prompt lengths warmed reached 178.14 and 178.99 against 168.23 and 166.44 over 22 changing replies per launch. The gains of 5.89% and 7.54% remain provisional: the first pair started 165 MiB apart, and one candidate and one control had inconclusive memory trends. The 200 tok/s target remains open.

Fourteen launches completed 70 changing coding requests (1,024 tokens each) and 14 arithmetic checks. All memory traces were bounded. The separate width-7 quality run gave the same 3/6 strict scores as width 8, including the exact 29,180-token lookup and Chrome. Peak board use was 15,595 MiB with vision.

| Five-reply screen | Decode tok/s |
|---|---:|
| NVFP4 widths 7 / 6 / 5 | 187.28 / 182.01 / 182.84 |
| Width 7 Q4_0 / K8V5 / INT8 | 188.00 / 174.80 / 181.37 |
| NVFP4 tuning controls, opening / closing | 187.05 / 187.61 |
| Swap limits 8 / 16 | 175.09 / 182.08 |
| Update every two steps / decay 0.70 | 183.41 / 179.86 |
| Suffix disabled / length 8 | 189.34 / 173.15 |

Disabling suffix proposals was 1.22% faster than the opening control and 0.92% faster than the closing control. Neither clears 2%. Length 8 also triggered the slowdown check. Retain the default policy.

### Direct coding · 200 tok/s reached with thinking off

**Quality recheck:** With a system instruction asking for the value alone in plain text, medium and high reasoning each passed six strict checks at both widths 7 and 8 (24/24). These included code tracing, a Python expression, ordering, arithmetic, retrieval at 29,207 tokens and image recognition. The highest observed board use was 15,786.47 MiB, just 63.53 MiB below the guard, and the hottest sensor reached 97 °C. These tests used the vision build with reasoning enabled. The rates below used a different configuration.

The separate width-8 vision diagnostic with thinking off passed **3/6** strict checks: the Python expression, 29,181-token retrieval and browser recognition. The trace and order contained the right answer with extra formatting. The arithmetic result was wrong (23 instead of 52). This test also differed in system instruction from the 24-check run. Use Standard for reasoning. The desktop Direct profile serves text only.

Saved experimental profile: `qwen4:32@tempest-8-nvfp4` with `RF_DIRECT05=1`. Use both warm-up lengths, 22 changing replies and `RF_SOAK=90`. This workload requests visible answers without separate reasoning. It is excluded from automatic promotion and from the v0.3 comparison.

| Launch order | Control | Candidate | Gain | Candidate wall tok/s |
|---|---:|---:|---:|---:|
| Control first | 195.32 | 214.63 | 9.88% | 204.60 |
| Candidate first | 200.58 | 213.48 | 6.43% | 203.58 |

Each candidate completed 22 × 1,024 tokens in about 110 seconds. Both had bounded memory, accepted 16,066 of 22,224 draft tokens and passed the arithmetic check. Peak candidate use was 15,514.22 MiB and 94 °C. Declines of 3.98% and 4.71% remained within the 5% limit. The five-reply screen had a warning in the second pair; all four longer launches passed. These tests measure throughput, not the correctness of generated programs.

## Memory and correctness

The Qwen4 vision run passed three of six strict formatting checks, including exact retrieval at 29,180 prompt tokens and Chrome recognition. The trace and code responses added Markdown fences and the ordering answer included an explanation. Their content matched on inspection; the strict scores remain unchanged. The generated code was not executed.

With Q4_0 KV, all three ledger replies were exact. Keeping the cache in VRAM took 4.364 s end to end; spilling with stride 1 or 2 took 4.487 or 4.443 s. Stride 2 saved about 71 MiB at peak. Its 229.4 tok/s figure covers only 90 generated tokens, so it does not count toward the sustained target.

The HIP build passed the VRAM sizing test, disk-format round trips for INT8, K8V5 and Q4_0 including intentional short reads, and five Q4 attention comparisons (maximum relative L2 error 0.000291). Upstream CMake registers the conversation-store test only for CUDA. Compiling that unchanged CPU test directly against the HIP build’s storage libraries passed, including budget, corruption and restart cases. `tempest05.py` restricts experimental disk KV to Qwen4 with 20,480 resident tokens and a private temporary directory. The harness deletes that directory after the trial. No personal conversations are used.

The header and conversation-memory tests passed, as did 39 checkpoint-transfer checks. **Shared writable prefixes are excluded.** In the Linux HIP `kv_cow_test`, four synthetic sessions initially shared a 16 MiB prefix. After splitting one extent, all four reads returned `99` rather than `23 99 23 23` (hex). The underlying cause remains unresolved. All serving trials use `--max-running 1`, which bypasses Muse sharing, and subsequent launches explicitly set `BASALT_KV_COW=0` as a second precaution.

## Muse · alternative weights

The separate Muse comparison changes both quantization and runtime. The [3.00 bpw pack](https://huggingface.co/florian862-art/Muse-Glimmer-1.5-30B-STQ-Basalt/tree/096ff30a3aaa20442b585d613026d3c4b778af8f) has SHA-256 `5331df43e820378e271b54d5f964c0a4f6859ce45cc21c9a21c9a3fdf40182ed`. The original EXL3 installation remains available. Upstream Windows benchmarks using short structured copies are a different workload.

On three identical 1,024-token requests per launch the new pack reached 146.90 and 117.57 tok/s against 110.98 and 112.61. One 224.6 tok/s reply lifted the first result; the other five ranged from 115.3 to 132.4. This spread makes the higher result unreliable on its own. All six separate quality probes passed, including Chrome recognition and exact retrieval at 29,301 tokens. Quality peak was 13,996 MiB.

The 32K changing-request comparison ran 24 × 1,024 tokens per launch in control/candidate/candidate/control order. Candidate rates were **114.29 and 114.49 tok/s** versus 99.91 and 100.07 (+14.40% and +14.41%); wall rates were 109.14 and 109.30. Each candidate ran for about 225 seconds and stayed below 13,540 MiB at up to 94 °C. Both cleared 100 tok/s and the v0.3 reference of 95.34. Engine VRAM increased in steps by 5.6 MiB on both launches, with one whole-board growth warning. The speed target was reached; automatic selection remains blocked pending stability checks.

**Quarantine:** During a later single-session NVFP4 warm-up with shared prefixes explicitly off, HIP reported a missing page during `__amd_rocclr_fillBufferAligned`. The server returned 503 and no tokens. INT8 did not run in that comparison. The cause is undetermined. The harness rejects new Muse runs with lazy mapping, including graph diagnostics. Only an explicit `-eager` allocation bypassing both virtual-memory sharing and lazy KV is allowed for future investigation. Previous successful runs remain available as historical evidence only.

`BASALT_KV_LAZY_VMM=0` alone still allows `ElasticArray::open` to reserve virtual addresses on Linux. `python3 runtime/tempest_threshold05.py --flat` relinks a separate executable with the HIP branches of `supported()` and `cow_supported()` returning false. The `-eager` launcher requires that executable and disables both flags. This isolates the allocator change without altering the original build.

## Reproduction and scoring

The private allocation comparison at 32K measured 112.63 tok/s with NVFP4 and 110.96 with INT8 in the five-reply screen. In the longer NVFP4 comparison, 24 changing requests per launch produced 114.64 and 113.28 against 99.45 and 98.62. Both candidates triggered the cross-request growth warning. Neither qualifies for automatic use.

The private NVFP4 configuration with dynamic vision passed all six strict checks, including the 29,301-token ledger and Chrome recognition. It peaked at 14,176 MiB and 93 °C. These checks establish correctness on those examples only; the longer memory test remains a separate requirement.

Reducing the private NVFP4 draft to 14 produced **112.32 and 112.30 tok/s** across 24 changing requests each, against 98.67 and 99.62 (+13.83%, +12.73%). Both processes rose from 13,050.9 to 13,056.5 MiB. The board diagnostic flagged one run; the other had bounded board readings. Retain depth 16 for explicit trials only. This observation alone does not distinguish caching from a leak.

For the short coding comparison, `RF_MUSE_CODE05=1` requests `reasoning_effort=none` and records whether a separate reasoning field was returned. It measures six different coding tasks capped at 320 tokens, three LRU+TTL repeats, a 45-row JSON copy and a separate arithmetic check. The exact upstream prompts were unavailable. Only the six different tasks contribute to the coding rate. Parsing Python checks syntax and cannot establish functional correctness. Large context settings measure allocated capacity, not a filled prompt.

| Muse capacity / KV | Six coding tasks | LRU+TTL repeated three times | Exact JSON copy |
|---|---:|---:|---:|
| 32K NVFP4 | 123.35 | 228.66 | 382.60 |
| 64K INT8 | 112.71 | 189.62 | 373.40 |
| 256K NVFP4 | 124.18 | 220.21 | 385.40 |

All columns are pooled decode tok/s including reasoning. The Muse template maps the off request to low effort. One 64K coding reply contained only reasoning at the cap. Arithmetic and copying passed at all capacities. At 256K, draft acceptance was 1,565/5,599 across the six tasks, 857/1,495 on repeated LRU and 613/647 on copying. Only the short repeated task and copy crossed 200 in aggregate. The 256K launch peaked at 14,803 MiB and 92 °C.

Use `RF_WARM_CODING=1 RF_RECHECK=1 RF_MATCH_IDLE05=1` for a matched pair. For sustained trials use `RF_SOAK=90` and `RF_MIN_REPLIES=22` (Qwen4) or `24` (Muse). `RF_SHAPES05=1` warms two Qwen4 prompt lengths; `RF_GRAPH_WARM05=1` warms 12 changing Muse prompts. Apply the same warm-up to both engines. A single GPU lock serializes launches. Each launch has a 585-second limit including setup and warm-up. The 15,850 MiB whole-board and 100 °C limits apply throughout.

The optional `RF_DIRECT05=1` comparison sets `reasoning_effort=none` on **both** Qwen4 engines and rejects responses containing separate reasoning or no visible answer. This measures a separate direct-coding workload. `tempest05.direct_evidence` excludes it from default selection even if it exceeds 200 tok/s. Missing draft counters stay unknown. Neither short peaks nor rates on individual answer segments count as sustained throughput.
