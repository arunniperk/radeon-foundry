# Radeon Foundry changelog

## v0.5 · Release candidate 2

### Control Center

- Restored Console in the Local sidebar and Ctrl+K search. Open Requests, Slots, Hardware or Logs while chat continues. The existing Dashboard and Chat pages remain available.
- Added a navigation test for switching during a reply with an unsent draft, plus installer checks for both the Console and Chat windows.

### RF Connect long prompts

- Qwen4 uses smaller prompt chunks at 64K and above. Gemma Standard uses explicit memory placement for long contexts on the RX 9070 XT.
- RF Connect distinguishes oversized prompts from inactive models and reports available token counts when supplied by the engine. The model catalogue marks the loaded model.
- The [OpenCode laptop launcher](docs/RF-CONNECT.md#opencode-on-a-linux-laptop) refreshes context limits at startup using a private agent export. The guide includes long-input checks for all seven models.

## v0.5 · Release candidate 1

RF Core brings model installation, launch settings and GPU management into one local service for the desktop and CLI. The seven-model catalog now includes **Nemotron Cascade-3 in place of Bolt**. [Read the v0.5 release notes](docs/RELEASE-NOTES-0.5.md) for setup, profile choices and performance limits.

### Desktop and downloads

One **Radeon Foundry** entry remembers your Local or Remote Client choice. Change modes from Settings. Enable LAN Access only on a trusted network, verify the server fingerprint and pair each device separately. Remote Client skips local inference setup. Settings also opens Open WebUI if available locally.

- Add six Linux x86-64 distribution formats: Debian, RPM, Arch, AppImage, a self-installing `.run` and a portable `.tar.gz`. Each includes RF Core and both desktop clients. [Installation and removal](docs/LINUX-INSTALLERS.md).

- Add Control Center v2 alongside classic Control Center and Design Lab. In v2 and Design Lab, switch models without loading weights or losing a draft, organize chats with folders and pins, and edit local text references. Chat history lives in memory for the current window.
- Open the model picker with `Ctrl+L` or search pages and context sizes with `Ctrl+K`. The inspector shows recent decode rates for the selected model, token counts, elapsed time and memory estimates.
- Start RF Core and engine setup on desktop launch. Model downloads remain opt-in. Resume interrupted downloads, verify files against pinned revisions and SHA-256 checksums, and reuse the installer for repairs.
- Check public Hugging Face and GitHub metadata daily while the service runs, or select **Check for updates** in Downloads. RF Core reports model and engine revision changes and checks the latest application release. Results are advisory: a changed revision requires compatibility review, and an unavailable source stays unknown. Checks leave installed files and pins untouched.

### Per-model profiles and launch safeguards

- Save one of four profiles per model. **Standard**, **Maximum Speed** and **Maximum Quality** start at 32K. **Long Context** requests 256K. All four reuse the same verified model files. A manual context selection takes precedence; 32K tuning only applies at 32K.
- Check GPU memory, available system RAM and storage before launch. RF Core can fall back to standard settings at the requested capacity or explain why the load was refused. Unload the active model before changing idle-only settings.
- Keep optional workers local. RF HIP Direct disables thinking by default for Qwen4 coding; RF HIP Rapid uses low reasoning for Muse and remains experimental. The Gemma greedy text worker and Cascade draft assistant also require verified local files. A clean checkout does not provide these prepared workers.
- Isolate the v0.5 loopback service with its own credentials and saved contexts. Share the GPU lock with the earlier service. Verify authenticated streaming through the loopback TLS relay and check all seven standard routes at 32K for arithmetic and conflicting-load refusal.

### Upgrading from v0.4

- The desktop service uses `127.0.0.1:11440`. The earlier service can keep its credentials on port 11438. Unload any active model there before switching.
- Keep `setup.sh`, `run.sh` and `community-test.sh` as root entry points. Direct scripts and manifests now live in `runtime/`, guides in `docs/` and offline checks in `tests/`. Update scripted paths before upgrading. Legacy CLI installs use the `runtime/` directory for their local files.
- Keep the original Qwen4 model and both Muse paths. The experimental looped Qwen4 adapter has been removed. Prior benchmark evidence remains available.

### 32K decode on the RX 9070 XT

[Performance gallery for all seven models](README.md#model-performance) · [Five high-speed workload cards](README.md#additional-high-speed-results) · [Benchmark methodology and safety checks](docs/RELEASE-05.md)

Rates are generated tokens per second. Short trials used fixed prompts and 1,024 generated tokens including reasoning. The reference is v0.3 Profile A. Sustained checks were separate runs; the first five lasted 91–102 seconds per launch.

| Model | v0.3 | v0.5 trial | v0.5 sustained service | Interpretation |
|---|---:|---:|---:|---|
| Qwen4 | 174.07 | 175.02 | 166.16 | Below reference with a memory warning |
| Inkling | 168.84 | 184.35 | 181.28 | Passed recheck after an earlier slowdown |
| Qwen3.8 | 82.77 | 87.47 | 81.13 / 77.87 | Both below reference with memory warnings |
| Mistral | 82.10 | 82.65 | 83.57 | Paired controls varied |
| Muse | 95.34 | 101.16 | 96.66 | Slowed 6.18% within the run |
| Gemma | 223.67 | 227.09 | 226.32 | Standalone reference and trial; optional worker for 27 streamed replies |
| Cascade | — | 124.36 | 129.22 | New model; opt-in service test over 12 replies |

Gemma’s initial HTTP result was 194.08 tok/s. Separate changing-request tests covered packed Mistral, RF HIP Direct and RF HIP Rapid. Their workloads differ from Profile A. No trial automatically changed a serving default. See [measurements and conditions](docs/RELEASE-05.md) and the [download guide](docs/DOWNLOADS-05.md).

## v0.4 — Local source package · Profile B

![Matched decode comparisons](assets/profile-b.svg)

- Add the `p65` greedy Inkling profile. At 32K, DSpark6 at 0.65 reached 182.05 tok/s versus 165.97 at 0.70. Both launch orders improved by more than 9%. Sampled chat stays unchanged.
- Use a 1,536 MiB reserve or fit target on supported engines. Record the [32K recheck](docs/FINAL-04.md#32k-reserve-recheck) separately from the first 20-launch screen. Qwen4 completed 15 consecutive 1,024-token replies at 164.65 decode tok/s over 95.8 seconds in the earlier stability test.

- Package React Design Lab as a standalone Electron desktop client alongside the Rust Control Center. Both use the workstation model service. React supports 32K–256K selection, streaming, per-model chats, generation settings, activity and board telemetry.

- Compare Qwen4 STQ draft thresholds, kernels, expert placement and storage. Local calibration selected `fixed115` for all three workload choices. No additional variant beat that control by more than 2% on pooled throughput in both launch orders.
- Compare Gemma 4 26B KVMem with native rolling attention. Long-prompt decode improved 8.16% while mean whole-launch time increased by 0.14 seconds. The 256K capacity test used a 24,052-token recall prompt.
- Add checks for GPU identity, board memory, temperature and available host RAM to local validation. The experiment scripts depend on workstation paths, private builds and saved measurements outside the portable setup. All seven serving defaults remain unchanged.

[Profile B experiments](docs/PROFILE-B.md) · [Final v0.4 validation](docs/FINAL-04.md)

## v0.3 — 32K experiments and community testing

- Compare seven Profile A experiments with their earlier desktop measurements. Qwen4 reached 174.07 tok/s (+13.9%), Inkling 168.84 (+11.3%) and Bolt 83.13 (+56.0%). Muse dipped 0.5%. Gemma’s 223.67 tok/s came from a standalone prototype. These are separate runs, not guaranteed gains after upgrading.
- Run `./community-test.sh hardware` for a local inventory, then choose a fixed reference benchmark or adaptive diagnostic. The catalog lists 43 configurations. Only the RX 9070 XT has been tested by the maintainer.
- Validate consent and measurements on reference issues. Contributor credit and leaderboard approval still require human review.
- Add desktop memory planning, benchmark comparison and trace analysis tools. Keep all seven serving defaults and the original Caldera STQ drafter. Block the unsafe Inkling disk restore combination.

![Profile A decode rates](assets/profile-a.svg)

[Results and limitations](README.md#profile-a-at-32k) · [Final Qwen4 comparison](docs/PROFILE-A.md)

## v0.2 — 2026-12-23

### Download menu · December 24 update on main

Three individual HIP launchers (`smol`, `qwen05`, `qwen17`) now include checksum checks, a local generation check and a [36-launch baseline versus tuning comparison](evidence/reference/README.md). Baseline had higher median throughput on all three.

`./setup.sh downloads` lists 15 packs by size, including three lightweight reference models. Use `--files` for 49 individual destinations or choose `hardware` for an offline AMD inventory. This addition leaves the original v0.2 archive and benchmark profiles unchanged.

### Local measurement tools

- `tune.py` records available engine fingerprints and GPU identity and rejects a comparison if they change. `--max-mean-watts` filters measured recommendations without altering GPU power settings. See [tuning and rollback](docs/TUNING.md).
- Gemma and Qwen3.8 can now request additional desktop memory headroom. Regression logs include explicit placement overrides, board memory peaks and sampled whole-trial power.

### Follow-up speed tests

- **Nemotron 3.5 Bolt:** added an optional [local REAP50 profile](docs/BOLT.md) with LiLiCorr-4 and CPU vision. Compared with the same Q8 KV and CPU placement without drafting, adventure rose from 56.57 to 95.22 tok/s and SQLite from 56.80 to 88.63. There was no v0.1 Bolt profile.

- **Qwen4 STQ:** opt-in learned expert placement improved sustained coding on held-out prompts at 32K with 1,536 MiB reserve. Across eight launches, adventure rose from 160.60 to 178.10 tok/s and SQLite from 170.58 to 206.93. Short end-to-end throughput fell 4.3%. Automatic placement stays the default. See [learning instructions](docs/OPTIMIZATIONS.md) before using `python3 runtime/tune.py qwen4 --learned-profile --run`.

- **Inkling:** `python3 runtime/tune.py inkling --run` now compares greedy DSpark depths 5 and 6 at the same 0.7 threshold. Depth 6 gained 4.0% and 10.0% on two 1,024-token reasoning workloads. Keep depth 5 for the default sampled server; the sampled comparison did not reproduce both gains.
- **Gemma:** the optional RDNA Boosts adaptive profile with a four-token draft ceiling averaged 211.01 vs 193.56 tok/s (+9.0%) in a repeat comparison. A six-token ceiling averaged 210.98. These runs used the adventure prompt and 8K F16 KV. The earlier comparison below is a separate session.
- **Gemma extended confirmation:** adventure improved from 192.60 to 207.33 tok/s and SQLite from 193.24 to 215.55. Peak board memory rose by 153 MiB. After `bash runtime/build-llama boosts`, use `python3 runtime/tune.py gemma --boosts-adaptive --run` to compare the two engines on the standard adventure benchmark.
- **Qwen3.8, Mistral, Qwen4 and Glimmer:** retained existing generation settings. See the [optimization checklist](docs/OPTIMIZATIONS.md) for paired results, memory limits and trade-offs.

### Generation speed compared with v0.1

RX 9070 XT 16 GB, Ryzen 7 5800X, 64 GB RAM, Linux. Each release uses its selected performance result on the same adventure coding prompt, capped at 1,024 tokens including reasoning. Changes compare separate sessions. See the [original baselines and chart](README.md#decode-tokens-per-second-original-through-v02) and [desktop stability checks](docs/PLAN.md#8-integration-and-local-release-checks).

| Model | v0.1 tok/s | v0.2 (tuned) tok/s | Change | v0.2 configuration |
|---|---:|---:|---:|---|
| Qwen4 35B-A3B | 172.20 | **178.10** | +3.4% | 32K DFlash2-8, learned expert placement |
| Inkling 2 Mini | 171.50 | **174.95** | +2.0% | 32K greedy DSpark-6 |
| Gemma 4 26B-A4B | 191.44 | **211.01** | +10.2% | 8K RDNA Boosts adaptive MTP |
| Qwen3.8 Flash Next 122B | 82.30 | **82.75** | +0.5% | 32K MTP-3, checkpoint pool |
| Mistral 5 Nano 95B / NemoChonk Compact | 69.20 | **69.30** | +0.1% | 8K DMTP-5, dynamic prefill pool |
| Muse Glimmer 1.5 30B | 108.25 | **101.52** | -6.2% | 64K DFlash2-15, 1,024-token prefill chunks |
| Nemotron 3.5 Bolt REAP50 | — | **95.22** | New | 8K LiLiCorr-4, four CPU expert layers |

### Workload-specific results

Each row compares settings on the same workload. Lower times and higher token rates are better. These options are workload dependent and do not change the six default profiles.

| Model and workload | Control | Tuned | Change |
|---|---:|---:|---:|
| Qwen4, learned placement on adventure | 160.60 tok/s | 178.10 tok/s | +10.9% |
| Bolt, LiLiCorr-4 at fixed CPU placement | 56.57 tok/s | 95.22 tok/s | +68.3% |
| Inkling, prompt checkpoint reused after restart | 4,951 ms | 150 ms | 97.0% less time |
| Qwen3.8, changed question only | 5.55 s | 1.63 s | 70.6% less time |
| Glimmer, two concurrent requests at 128K | 87.84 tok/s | 132.31 tok/s | +50.6% aggregate |
| Mistral, warm 3,871-token prefill | 4.139 s | 2.322 s | 43.9% less time |
| Mistral, two warm document requests | 11.94 s | 7.91 s | 33.7% less time |
| Inkling, short prompt at 128K capacity | 119.00 tok/s | 154.05 tok/s | +29.4% |
| Qwen3.8, mixed question and fact edits | 10.57 s | 8.00 s | 24.3% less time |
| Gemma, adaptive MTP (repeat) | 193.56 tok/s | 211.01 tok/s | +9.0% |
| Gemma, adaptive MTP (earlier session) | 189.54 tok/s | 204.22 tok/s | +7.7% |
| Inkling, short prompt at 96K capacity | 170.70 tok/s | 181.25 tok/s | +6.2% |
| Glimmer, 60,584-token recall | 33.71 s | 31.71 s | 5.9% less time |

**Trade-offs:** Inkling's 120-slot cache slowed 120K recall from 55.13 to 81.51 seconds. Its 96K verification option also slowed filled-context decode. Qwen3.8's question-only setting showed run-to-run variation and made fact edits 11% slower. Gemma's adaptive profile left about 530 MiB of board memory free.

**Extended context:** Mistral's optional EXL3 profile passed recall at 120,863 tokens with 128K capacity, and Glimmer passed at 241,832 tokens with 256K capacity. Qwen4 stays on Caldera STQ because the EXL3 trials exceeded the desktop memory guard. See [test details and launch settings](docs/V02.md).

## v0.1

- Compare two settings on any of the six HIP profiles with `tune.py`. Four trials alternate the starting order. The tool prints a launch command and leaves your defaults unchanged.
- For Glimmer long documents, `GLIMMER_SPEC=64:15:1024:q6 ./run.sh glimmer` cut mean response time from 38.42 to 33.45 seconds on a 60,584-token synthetic recall test. Peak board memory increased by 580 MiB.
- Stage checksum-verified Qwen4 and Compact model copies on a separate mounted SSD. Use `storage_probe.py` for read-only comparisons. The dedicated Gen3 drive matched the system Gen4 drive within 1% on average Qwen4 decode in the reference test.
- Limit Compact's pinned expert memory with `NCX_PIN_GIB`. On the reference machine, 28 GiB saved 2.48 GiB of pinned memory at a cost of about 1% in decode speed. Automatic allocation remains the default.
- Restore the Strata source link on resumed setup, allow VRAM to drain between tuning trials, and report failed standalone benchmarks through their exit status.

The six default decode profiles remain unchanged. See [TUNING.md](docs/TUNING.md) for paired results and [README.md](README.md) for hardware, setup, and test limitations.
