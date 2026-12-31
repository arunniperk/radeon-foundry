# Radeon Foundry v0.5

**New in RC2:** In Local mode, choose **Console** directly below **Chat** in the left sidebar for live decode and prefill graphs, memory usage, requests, slots, hardware and logs. Chat remains the default. Switch between the two without losing your draft or interrupting a response. Press Ctrl+B if the sidebar is hidden.

**Run local language models on AMD Radeon.** Linux · RX 9070 XT · 16 GB VRAM · Release candidate 2

Start with the [RF Core setup guide](rf-core/README.md) for Linux on the RX 9070 XT. Control Center, Control Center v2 and Design Lab share one local service. Choose a [tested model](docs/DOWNLOADS-05.md) to install its matching engine, weights and preparation tools. The current seven include Cascade-3 in place of Bolt. See the [release checks and v0.3 comparisons](docs/RELEASE-05.md) for measured performance and experimental profiles.

[Documentation index](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

[Release notes](docs/RELEASE-NOTES-0.5.md) · [Earlier versions](docs/LEGACY.md) · [Website](https://arunniperk.github.io/radeon-foundry/) · [Discussions](https://github.com/arunniperk/radeon-foundry/discussions)

## Start on Linux

**[Download v0.5 RC2 for Linux](https://github.com/arunniperk/radeon-foundry/releases/tag/v0.5-rc2)** · [Choose DEB, RPM, Arch, AppImage, a per-user installer or a portable archive](docs/LINUX-INSTALLERS.md). These are separate downloads. The instructions below are for the source ZIP.

1. [Build the desktop clients](rf-core/README.md) from a permanent directory without spaces. This package contains source code. Model weights and compiled apps are separate.
2. Run `bash core05.sh` and choose **Local** or **Remote Client**. See [RF Connect](docs/RF-CONNECT.md) for LAN sharing.
   For coding from a laptop, see [OpenCode setup and long-prompt checks](docs/RF-CONNECT.md#opencode-on-a-linux-laptop).
3. Open **Downloads**, select a model and start with **Standard**. RF Core verifies the matching engine and weights, reusing existing files. Choose **Maximum Speed**, **Maximum Quality** or **Long Context** per model. Upstream update checks are advisory.

## 32K decode on one RX 9070 XT

The reference is the fixed v0.3 Profile A result. Each short trial generated 1,024 tokens. The percentage compares the trial with that reference only. Sustained service was measured separately over 91–102 seconds per launch for the first five models. Gemma and Cascade used earlier service tests.

| Model | v0.3 reference | v0.5 trial | Trial change | v0.5 sustained service |
|---|---:|---:|---:|---:|
| Qwen4 | 174.07 | 175.02 | +0.54% | 166.16 |
| Inkling | 168.84 | 184.35 | +9.19% | 181.28 |
| Qwen3.8 | 82.77 | 87.47 | +5.67% | 81.13 / 77.87 |
| Mistral | 82.10 | 82.65 | +0.67% | 83.57 |
| Muse | 95.34 | 101.16 | +6.11% | 96.66 |
| Gemma | 223.67 | 227.09 | +1.53% | 226.32 |
| Cascade | — | 124.36 | — | 129.22 |

- **Qwen4 and Qwen3.8** fell below their references in the service rechecks and triggered memory warnings. Separate tests restoring the v0.3 profiles in v0.5 averaged 161.24 and 81.80 tok/s respectively across three launches each.
- **Inkling** passed its recheck after an earlier slowdown. **Mistral** also passed, though its paired controls varied. **Muse** slowed by 6.18% during the run.
- **Gemma** compares standalone runs in the first two columns. Initial HTTP serving reached 194.08 tok/s. The optional worker delivered 226.32 tok/s over 27 streamed replies. A separate 34-cycle standalone test recorded a median of 228.18 tok/s on Adventure.
- **Cascade** completed 12 replies in its opt-in service test. Bolt’s earlier results belong to a different model, so Cascade has no v0.3 baseline.

## Model performance

Each card compares a selected sustained 32K test with the frozen v0.3 reference where available. The service rechecks above used different runs. In particular, Qwen4’s 169.25 tok/s was a restored-profile run and Qwen3.8’s 85.37 tok/s was a 190-second trial with a memory warning. Coding-only results have their own workload labels.

![Qwen4 35B A3B: 32K decode throughput and test conditions](assets/performance/qwen4.svg)

![Inkling 2 Mini: 32K decode throughput and test conditions](assets/performance/inkling.svg)

![Gemma 4 26B A4B: 32K decode throughput and test conditions](assets/performance/gemma.svg)

![Nemotron Cascade-3 30B A3B: 32K decode throughput and test conditions](assets/performance/cascade.svg)

![Qwen3.8 Flash Next 122B: 32K decode throughput and test conditions](assets/performance/qwen38.svg)

![Muse Glimmer 1.5 30B: 32K decode throughput and test conditions](assets/performance/muse.svg)

![Mistral 5 Nano 95B: 32K decode throughput and test conditions](assets/performance/mistral.svg)

## Additional high-speed results

These 32K tests measure different tasks. Compare the runs within each card. The headline is the faster decode run for paired coding tests, the pooled rate for short LRU prompts and the Adventure median for standalone Gemma.

![Qwen4 35B A3B · Direct coding · 214.63 decode tok/s](assets/performance/qwen4-direct.svg)

![Muse Glimmer 1.5 30B · Short LRU cache prompts · 231.12 decode tok/s](assets/performance/muse-lru.svg)

![Muse Glimmer 1.5 30B · Sustained coding · 114.64 decode tok/s](assets/performance/muse-coding.svg)

![Mistral 5 Nano 95B · Packed CPU experts · 105.50 decode tok/s](assets/performance/mistral-packed.svg)

![Gemma 4 26B A4B · Standalone median · 228.18 decode tok/s](assets/performance/gemma-standalone.svg)

## Repository guide

- `rf-core/`, `control-center/`, `design-lab/` — shared service, CLI and desktop clients.
- `runtime/` — launchers, engine setup, model manifests and benchmark tools.
- `docs/`, `evidence/`, `assets/performance/` — guides, sanitized results and model graphics.
- `tests/`, `scripts/` — offline checks and chart generation. Run `python3 -B -m unittest discover` and `python3 scripts/performance_charts.py` from the repository root.

See [upstream credits](docs/SOURCES.md), [third-party notices](THIRD_PARTY_NOTICES.md) and the [license](LICENSE).
