# Radeon Foundry v0.5 · Release candidate 2

**New in RC2:** In Local mode, choose **Console** directly below **Chat** in the left sidebar for live decode and prefill graphs, memory usage, requests, slots, hardware and logs. Chat remains the default. Switch between the two without losing your draft or interrupting a response. Press Ctrl+B if the sidebar is hidden.

Install a model once, then choose how to run it. Radeon Foundry v0.5 gives each of seven models four launch profiles that share verified files. RF Core manages downloads, engine setup and GPU access across Control Center, Control Center v2, Design Lab and the CLI. **Nemotron Cascade-3 replaces Bolt** in the current catalog.

## Getting started on Linux

For a prebuilt desktop, follow the [Linux installer guide](LINUX-INSTALLERS.md). Choose one of the six x86-64 installer formats. The following steps also cover the source distribution.

The reference system uses one Radeon RX 9070 XT with 16 GB VRAM and 64 GB of system RAM. The source package contains no compiled desktop apps or model weights. Start with **RF Core setup** in the [documentation index](README.md) and check the [download sizes and prerequisites](DOWNLOADS-05.md) before choosing a model.

1. Run `bash core05.sh` and choose **Local** or **Remote Client**. Server sharing is optional in Local → Settings / Server.
2. Open **Downloads** and choose a model. The installer pairs it with the required engine and preparation tools. Downloads can resume after interruption. Repair uses the same pinned revisions and SHA-256 verification.
3. Start with **Standard**. Unload the active model before changing its profile or context. If you also run the earlier desktop service, unload there first: the two services have separate credentials and share the GPU lock.

Closing a desktop window leaves RF Core available for background setup. Chats, folders, pins, drafts and editable references live in that window’s memory. Save anything you need before closing it.

## Four profiles, one set of model files

| Profile | Starting context | When to use it |
|---|---:|---|
| **Standard** | 32K | Everyday chat and reasoning. Choose this for Qwen4 when you want thinking enabled. |
| **Maximum Speed** | 32K | Try model-specific drafting, expert placement or an available coding worker. Some settings reduce reasoning. |
| **Maximum Quality** | 32K | Favor higher-precision caches, more reasoning or native decoding where supported. Output quality depends on the task. |
| **Long Context** | 256K | Request room for longer documents or conversations, subject to available memory. |

RF Core saves the profile per model. You can override the context manually while idle. A manual setting takes precedence, and moving away from 32K skips the 32K-specific tuning. The capacity is an allocation request; a successful launch alone tells you little about recall or speed with a full window.

RF Core checks GPU memory, available system RAM and storage at launch. If a faster configuration cannot fit, it can use standard settings at the requested context. If the context itself cannot fit, RF Core explains the refusal and leaves the requested size intact.

**Optional workers require separate local preparation.** RF HIP Direct is text-only and turns thinking off by default for Qwen4. RF HIP Rapid uses low reasoning for Muse and remains experimental. Gemma’s greedy text worker and Cascade’s draft assistant also depend on verified local files. Selecting Maximum Speed does not install private binaries or guarantee that a worker will run.

## Desktop changes

One **Radeon Foundry** entry remembers your Local or Remote Client choice. Change modes from Settings. Enable LAN Access only on a trusted network, verify the server fingerprint and pair each device separately. Remote Client skips local inference setup. Settings also opens Open WebUI if available locally.

In Control Center v2 and Design Lab, press `Ctrl+L` to find a model or `Ctrl+K` to search models, pages and context sizes. Selecting a model keeps its draft and leaves loaded weights alone. Use `Ctrl+H` for history, `Ctrl+N` for a new chat, `Ctrl+O` to select local text and `Ctrl+E` to edit a reference.

The inspector shows the selected model’s recent decode rates, token count and elapsed time alongside memory estimates. Settings includes sampling presets. Local Server gives you access to the shared service from the desktop.

### Update checks are advisory

While RF Core runs, it checks public metadata daily. Choose **Downloads → Check for updates** to refresh manually. RF Core compares Hugging Face model revisions and GitHub engine commits or releases with the bundled pins, and checks the latest Radeon Foundry release against the local version.

A changed upstream revision may require compatibility work. If a source cannot be reached, its status remains unknown. Checking never replaces installed files, changes pins or starts a model download.

## Performance on one RX 9070 XT

All seven standard routes launched at 32K, answered a short arithmetic question and rejected a conflicting load. These checks reserved 32,768 positions. The speed tests below used short prompts and measured **decode tokens per second**, including reasoning tokens.

### Short trials and sustained service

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

### Changing requests at 32K

These tests varied the requests within each launch. Each pair shows two runs of the same configuration. The fixed-prompt results above cannot establish a version-to-version gain for these workloads.

| Configuration | Decode tok/s | Conditions per launch |
|---|---:|---|
| Mistral 5 Nano, packed | 104.99 / 105.50 | 368 CPU experts, 16 changing replies; memory stayed bounded in both runs |
| Qwen4 with RF HIP Direct | 214.63 / 213.48 | 22 changing coding requests, thinking disabled |
| Muse with RF HIP Rapid | 114.64 / 113.28 | 24 changing coding requests; memory growth flagged |

Mistral reached 108.58 and 108.00 tok/s at 360 CPU experts, with one inconclusive memory check. Muse reached 231.12 tok/s on short LRU cache variants, but only 36 of 72 finished before the limit. Neither result establishes typical chat performance. No benchmark automatically changed a serving default.

[Detailed validation and limitations](RELEASE-05.md) · [Changelog](../CHANGELOG.md)

## Model performance

Each card compares a selected sustained 32K test with the frozen v0.3 reference where available. The service rechecks above used different runs. In particular, Qwen4’s 169.25 tok/s was a restored-profile run and Qwen3.8’s 85.37 tok/s was a 190-second trial with a memory warning. Coding-only results have their own workload labels.

![Qwen4 35B A3B: 32K decode throughput and test conditions](../assets/performance/qwen4.svg)

![Inkling 2 Mini: 32K decode throughput and test conditions](../assets/performance/inkling.svg)

![Gemma 4 26B A4B: 32K decode throughput and test conditions](../assets/performance/gemma.svg)

![Nemotron Cascade-3 30B A3B: 32K decode throughput and test conditions](../assets/performance/cascade.svg)

![Qwen3.8 Flash Next 122B: 32K decode throughput and test conditions](../assets/performance/qwen38.svg)

![Muse Glimmer 1.5 30B: 32K decode throughput and test conditions](../assets/performance/muse.svg)

![Mistral 5 Nano 95B: 32K decode throughput and test conditions](../assets/performance/mistral.svg)

## Additional high-speed results

These 32K tests measure different tasks. Compare the runs within each card. The headline is the faster decode run for paired coding tests, the pooled rate for short LRU prompts and the Adventure median for standalone Gemma.

![Qwen4 35B A3B · Direct coding · 214.63 decode tok/s](../assets/performance/qwen4-direct.svg)

![Muse Glimmer 1.5 30B · Short LRU cache prompts · 231.12 decode tok/s](../assets/performance/muse-lru.svg)

![Muse Glimmer 1.5 30B · Sustained coding · 114.64 decode tok/s](../assets/performance/muse-coding.svg)

![Mistral 5 Nano 95B · Packed CPU experts · 105.50 decode tok/s](../assets/performance/mistral-packed.svg)

![Gemma 4 26B A4B · Standalone median · 228.18 decode tok/s](../assets/performance/gemma-standalone.svg)
