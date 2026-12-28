# Radeon Foundry v0.4 · Profile B

[Website](https://arunniperk.github.io/radeon-foundry/) · [Benchmarks](https://arunniperk.github.io/radeon-foundry/#benchmarks) · [Reddit: u/radeonfoundry](https://www.reddit.com/user/radeonfoundry/)

[Community leaderboard](LEADERBOARD.md) · [Submit a result](CONTRIBUTING.md) · [Discussions](https://github.com/arunniperk/radeon-foundry/discussions) · [How 122B runs on a 16 GB GPU](https://github.com/arunniperk/radeon-foundry/discussions/1)

[![Tested GPU: AMD Radeon RX 9070 XT](https://img.shields.io/badge/AMD_Radeon-RX_9070_XT-c33320)](#decode-tokens-per-second-original-through-v02)
[![Linux ROCm HIP](https://img.shields.io/badge/Linux-ROCm_%2F_HIP-353941)](#1-prepare-linux)
[![RDNA 4 gfx1201](https://img.shields.io/badge/RDNA_4-gfx1201-353941)](OPTIMIZATIONS.md)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

**Local LLM inference on AMD Radeon · 16 GB VRAM · 7 tested profiles**

[Browse downloads by size](https://arunniperk.github.io/radeon-foundry/#downloads) · [Use the command-line menu](#choose-downloads-by-size) · `./setup.sh downloads hardware` checks AMD hardware offline.

On a single RX 9070 XT with 64 GB system RAM, Qwen3.8 Flash Next **122B** ran with expert offloading. Gemma 4 26B reached **211.01 tokens/s** in a separate 8K adaptive MTP test. [Compare all seven models](#decode-tokens-per-second-original-through-v02) or [start the Linux setup](#1-prepare-linux).

The installer fetches the engine, weights and draft model for six profiles. A seventh profile, [Nemotron 3.5 Bolt REAP50](BOLT.md), uses files you supply. All servers listen on localhost.

The reference machine was a Ryzen 7 5800X with 64 GB RAM and one RX 9070 XT running both inference and the desktop. The original performance table uses the system drive. The [v0.1 storage comparison](#v01-benchmark-qwen4-on-gen4-and-gen3-nvme) covers a second NVMe drive. This is an independent project, unaffiliated with AMD or the upstream model and engine teams.

## v0.4 · Profile B on the RX 9070 XT

[Download v0.4 source](https://github.com/arunniperk/radeon-foundry/releases/download/v0.4/RadeonFoundry-0.4-source.zip) · [Checksum and release notes](https://github.com/arunniperk/radeon-foundry/releases/tag/v0.4) · [Interactive comparison](https://arunniperk.github.io/radeon-foundry/#benchmarks)

The [32K validation](FINAL-04.md#32k-reserve-recheck) uses a 1,536 MiB reserve where the engine supports one. The greedy Inkling preset `INK_SPEC=32:6:p0.65 ./run.sh inkling` reached 182.05 tok/s versus 165.97 at 0.70 on the same warm coding test. Both launch orders gained over 9%. This result includes reasoning tokens; sampled chat has a separate preset.

![Measured decode gains for Qwen4 and Gemma](assets/profile-b.svg)

**For normal use**, follow the [Linux setup](#1-prepare-linux) and start a server with `run.sh`. All seven desktop profiles keep their v0.3 defaults. The reference workstation also has two separate desktop clients: [Rust Control Center](control-center/) and [React Design Lab](design-lab/). Both depend on its existing `rf-models` service, outside the portable CLI setup.

- **Qwen4 35B STQ:** Scaling the DFlash2 selection threshold to 115% raised pooled Adventure and SQLite decode by 6.69% and 5.81% in opposite launch orders against matched controls. Adventure drove both gains. The local calibration selected `fixed115` for Adventure, SQLite and pooled throughput. The 115% setting refers to the threshold. The 168.44 tok/s pooled replay verified the launch path.
- **Gemma 4 26B:** After a 24,066-token prompt at 32K capacity, KVMem raised pooled decode from 30.691 to 33.194 tok/s (+8.16%) versus native rolling attention. Mean time for the whole launch rose from 37.42 to 37.56 seconds. Separate recall tests used only 24,052 tokens even at 256K capacity.

**Reproducing Profile B** requires the original workspace layout, private engine builds and saved evidence under `Profiles/B/`. Commands such as `./rf-test` in the experiment notes run from that workspace. `setup.sh` does not provision those dependencies. The coding tests measured generation speed; generated code was never executed.

[Profile B methods and results](PROFILE-B.md) · [Final v0.4 validation](FINAL-04.md) · [Changelog](CHANGELOG.md)

## Profile A at 32K

**Historical v0.3 results.** The table compares short-prompt runs. Its rates are separate from the v0.4 pooled and long-prompt measurements above.

![Desktop and experimental decode speed for seven models](assets/profile-a.svg)

| Model | Desktop tok/s | Experiment tok/s | Change | Experimental configuration |
|---|---:|---:|---:|---|
| Gemma 4 26B | 86.30 | **223.67** | +159.2% | Standalone Mofumofu prototype |
| Qwen4 35B STQ | 152.81 | **174.07** | +13.9% | Caldera packed, DFlash2-8 |
| Inkling 2 Mini | 151.72 | **168.84** | +11.3% | Greedy DSpark-6 |
| Muse Glimmer 1.5 | 95.84 | **95.34** | -0.5% | EXL3, extra cache page |
| Nemotron Bolt | 53.30 | **83.13** | +56.0% | LiLiCorr-3, eight CPU layers |
| Qwen3.8 122B | 72.26 | **82.77** | +14.5% | MTP-4, 4K checkpoints |
| Mistral 5 Nano | 77.40 | **82.10** | +6.1% | EXL3, split 352 |

The RX 9070 XT ran one short Adventure prompt at a time, generating 1,024 tokens including reasoning. Percentages compare **separate desktop and experimental runs**, not v0.2 against v0.3. Context is capacity, not prompt length. Muse and Mistral moved from 32,512 to 32,768 usable tokens. Gemma changed engines; Bolt’s best result came from a single launch. None of these results establishes code quality or sustained performance.

**Existing server defaults remain in place.** The standalone Gemma prototype and workstation-specific `*_local.py` launchers require private builds outside this package. Use `setup.sh` and `run.sh` for the supported profiles. See the [changelog](CHANGELOG.md), [Profile A decision](PROFILE-A.md), [experiments](V03.md) and [community test guide](COMMUNITY_TEST.md).

## What's new in v0.2

The six v0.1 profiles keep their generation defaults. You can now tune expert placement for coding, reuse prompt state across requests, and run two Glimmer requests concurrently. The options below are **opt-in**. Each row compares the same workload with the option off and on, rather than comparing separate release runs.

| Model | Workload and change | Control | Tuned | Improvement |
|---|---|---:|---:|---:|
| Qwen4 STQ | SQLite coding, learned expert placement | 170.58 tok/s | **206.93 tok/s** | +21.3% |
| Qwen4 STQ | Adventure coding, learned expert placement | 160.60 tok/s | **178.10 tok/s** | +10.9% |
| Inkling 2 Mini | Restore a saved prompt after restart | 4,951 ms | **150 ms** | 97.0% less time |
| Bolt REAP50 | Adventure coding, LiLiCorr-4 at fixed CPU placement | 56.57 tok/s | **95.22 tok/s** | +68.3% |
| Gemma 4 | Adventure coding, RDNA Boosts adaptive MTP at 8K | 193.56 tok/s | **211.01 tok/s** | +9.0% |
| Qwen3.8 Flash Next | Reuse a document checkpoint after changing only the question | 5.55 s | **1.63 s** | 70.6% less time |
| Mistral 5 Nano | Process a warm 3,871-token prompt using a dynamic memory pool | 4.139 s | **2.322 s** | 43.9% less time |
| Muse Glimmer | Two simultaneous requests at 128K, combined throughput | 87.84 tok/s | **132.31 tok/s** | +50.6% |

**Choosing a profile:** Qwen4's learned placement reduced short-request throughput by 4.3%. Qwen3.8's question-only checkpoint setting made edits to document facts 11% slower. Glimmer's two-request result measures total throughput across both users. For long documents, optional profiles passed recall at **120,863 tokens** on Mistral and **241,832 tokens** on Glimmer.

### New model and tuning tools

- **Nemotron 3.5 Bolt:** The local REAP50 IQ2_XXS profile supports LiLiCorr drafting and CPU vision. At 8K, drafting raised adventure decode from **56.57 to 95.22 tok/s** with the same CPU placement. If VRAM is tight, `BOLT_CPU_MOE=8` moves more expert work to the CPU. See [Bolt setup and checksums](BOLT.md).
- **Workload tuning:** `tune.py` records GPU and engine identities. Use `--screen` for a quick comparison or `--max-mean-watts` to filter recommendations by measured board power. Neither changes GPU power limits. See [tuning and rollback](TUNING.md).
- **Validation:** All seven profiles passed regression across separate launches, including higher-memory-reserve retries for Gemma and additional CPU placement for Bolt. All 40 offline tests and 49 file checks passed. See [regression settings and peak VRAM](PLAN.md#8-integration-and-local-release-checks).

[v0.1 vs. v0.2 benchmarks](CHANGELOG.md) · [Optimization checklist and sources](OPTIMIZATIONS.md) · [Detailed experiments](V02.md)

## Decode tokens per second: original through v0.2

![Original, v0.1 and tuned v0.2 decode speeds for seven models on the RX 9070 XT. Gemma 4 led at 211.01 tokens per second.](./assets/decode-speed.svg?v=02-tuned-3)

[Inspect the RX 9070 XT benchmark evidence](evidence/rx9070xt/) for all seven models: 38 historical launches, five follow-ups (including one over the memory limit) and [six stability runs](evidence/rx9070xt/#stability-runs). The package includes timing excerpts, reproduction steps and a verifier for the published means and stability medians.

**v0.2 uses each model’s tuned result.** Both [interactive comparisons](https://arunniperk.github.io/radeon-foundry/#benchmarks) use the same figures. We measured decode speed on the reference machine using the same text-adventure coding prompt with a 1,024-token output cap. Higher is faster.

| Model | Original | v0.1 | v0.2 (tuned) |
|---|---:|---:|---:|
| Qwen4 35B-A3B | 129.20 | 172.20 | **178.10** |
| Inkling 2 Mini | 51.10 | 171.50 | **174.95** |
| Gemma 4 26B-A4B | 108.03 | 191.44 | **211.01** |
| Qwen3.8 Flash Next 122B | 78.70 | 82.30 | **82.75** |
| Mistral 5 Nano 95B / NemoChonk Compact | 66.00 | 69.20 | **69.30** |
| Muse Glimmer 1.5 30B | 7.48 | 108.25 | **101.52** |
| Nemotron 3.5 Bolt REAP50 | 60.14 | — | **95.22** |

The v0.2 profiles used learned expert placement for Qwen4, greedy DSpark-6 for Inkling, adaptive MTP for Gemma, checkpoints for Qwen3.8, dynamic prefill for Mistral, a 1,024-token chunk for Glimmer and LiLiCorr-4 for Bolt. [View tuned launch commands](https://arunniperk.github.io/radeon-foundry/#models).

Bolt debuted in v0.2. Its original baseline is the median of three target-only 8K HIP runs with Flash Attention off (60.75, 58.11 and 60.14 tok/s). The separate [desktop stability checks](PLAN.md#8-integration-and-local-release-checks) used extra VRAM reserve for Gemma and more CPU expert layers for Bolt.

These measurements mix individual runs and repeat averages from different sessions. They include reasoning tokens and exclude prompt processing. A capped response can consist largely of reasoning; speed does not establish code correctness. Engine timing, quantization, drafts and context vary. Use the paired comparisons above to assess individual changes.

For more comparable measurements, **Qwen4 STQ at 32K** went from 135.5 with MTP-4 to 171.8 with DFlash2-8. **Glimmer EXL3 at 64K** went from 98.82 at depth 7 to 108.25 at depth 15. [Tuning notes](TUNING.md) explain the selected settings, rejected alternatives and Inkling’s separate long-answer test.

## 1. Prepare Linux

Use a Linux x86-64 machine with a working AMDGPU driver, KFD, and an RX 9070 XT (`gfx1201`). The scripts expect one AMD PCI device with ID `0x7550` and a readable GPU unique ID. This PCI ID alone does not distinguish every card variant. The scripts do not change display selection, clocks, drivers, firmware or kernel settings.

Example for Ubuntu 24.04 with Python 3.12:

```bash
sudo apt update
sudo apt install git curl ca-certificates build-essential patch python3.12 python3.12-dev python3.12-venv libnuma-dev
id
ls -l /dev/kfd /dev/dri/renderD*
```

Only if the current user lacks read/write access and the devices belong to `render` or `video`, grant the appropriate group membership. These groups grant hardware access. Sign out and back in before continuing.

```bash
sudo usermod -aG render,video "$USER"
```

Use a writable directory without spaces. Clone your copy of this repository or extract its ZIP. Run the remaining commands **without sudo**, from the project root:

```bash
cd radeon-foundry
chmod +x setup.sh run.sh
./setup.sh --help
```

## 2. Choose a model and review downloads

| Profile | Engine | Approx. model storage | Local port |
|---|---|---:|---:|
| `qwen4` | Caldera | 27 GiB | 8081 |
| `inkling` | rdna4-amd-infer | 25 GiB | 8097 |
| `gemma` | llama.cpp + custom HIP overlay | 14 GiB | 8081 |
| `qwen38` | Strata HIP + native packer | 107 GiB | 8081 |
| `compact` | Strata NCX | 37 GiB | 8081 |
| `glimmer` | ExLlamaV3 + TabbyAPI | 16 GiB | 8096 |
| `bolt` (local only) | llama.cpp HIP via Gemma | 15 GiB | 8081 |

[Bolt](BOLT.md) requires three local files and the Gemma HIP build. `./setup.sh all` installs the other six profiles.

### Choose downloads by size

Run the download menu from the source package root with Python 3.11+ and curl.

| Model files (smallest first) | Download | Menu key |
|---|---:|---|
| [SmolLM2 135M](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF) | 105.45 MB | `smol` |
| [Qwen2.5 0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) | 491.40 MB | `qwen05` |
| [Qwen3 1.7B](https://huggingface.co/bartowski/Qwen_Qwen3-1.7B-GGUF) | 1.28 GB | `qwen17` |
| Inkling 2 Mini | 13.56 GB | `inkling` |
| Gemma 4 26B | 14.69 GB | `gemma` |
| Muse Glimmer 1.5 30B | 16.34 GB | `glimmer` |
| Qwen4 35B | 28.51 GB | `qwen4` |
| Mistral 5 Nano Compact | 39.28 GB | `compact` |
| Qwen3.8 Flash Next | 68.93 GB | `qwen38` |

Run `./setup.sh downloads` to select one pack by number or name, smallest first. Use `./setup.sh downloads --files` for individual files, including drafts, projectors, shards and engine archives. Option 0 checks AMD hardware offline. Browsing is local; each transfer requires confirmation.

```bash
./setup.sh downloads --plan             # list sizes without a prompt
./setup.sh downloads smol --plan        # inspect the pinned source and path
./setup.sh downloads smol               # 105.45 MB SmolLM2 reference model
./setup.sh downloads smol --verify      # verify the local copy offline
./setup.sh downloads gemma-engine       # cache archives without extracting
```

Sizes use decimal bytes and include all listed files even if cached. Setup reuses verified downloads. Allow extra space for dependencies, Qwen3.8 MTP, extraction and conversion. A single shard is insufficient to run a model. Reference models are excluded from `setup.sh all`.

### Lightweight HIP inference

[Interactive median and mean comparison](https://arunniperk.github.io/radeon-foundry/#reference)

On the RX 9070 XT, these Q4_K_M models reuse the standard HIP server. With no existing server, setup downloads the build dependencies and compiles llama.cpp without fetching Gemma weights. Replace `smol` with `qwen05` or `qwen17` as needed.

```bash
./setup.sh smol --plan
./setup.sh smol
./run.sh smol
# In another terminal, from this checkout:
python3 reference_check.py smol
```

Median decode tokens/s across six launches per setting, 512 tokens each, 4K context. The baseline uses HIP with Flash Attention off. The tuning trial enables Flash Attention, requests full GPU offload and uses a 128-token microbatch.

| Model | Baseline | Tuning trial | Median change |
|---|---:|---:|---:|
| SmolLM2 135M | 455.55 | 441.59 | −3.06% |
| Qwen2.5 0.5B | 373.97 | 360.03 | −3.73% |
| Qwen3 1.7B | 244.44 | 237.13 | −2.99% |

Baseline remains the default. Means favored tuning, so the results depend on the statistic. See [raw timings, means, exact-answer checks and reproduction instructions](evidence/reference/README.md). This short test uses a different workload from the seven production profiles.

Allow additional space for compilers, environments, downloaded archives, build products and caches. For the six downloadable profiles, budget **at least 300 GiB free**. Setup displays free space but does not reserve it. Several profiles approach the 16 GB VRAM limit; close other GPU-heavy applications first.

```bash
./setup.sh qwen4 --plan    # print manifest URLs and destinations, no downloads
./setup.sh qwen4           # confirm each installation stage
./setup.sh qwen4 --verify  # rehash the cached archives and model files
```

Replace `qwen4` with any setup name. Use `./setup.sh all` for the entire collection. `--yes` approves all prompts for the selected installation, including execution of third-party build and conversion code. Review [sources and terms](SOURCES.md) first. If Python 3.12 is outside PATH, use `PYTHON=/path/to/python3.12 ./setup.sh gemma`. Plan and verify use `python3` (3.11+).

The installer checks permissions, installs local Python environments, downloads and verifies archives, downloads weights, then builds or prepares the selected engines. `--plan` lists the two TSV manifests. Additional downloads include Python packages, the AMD SDK for compiled engines, PyTorch for Glimmer, and selected Qwen3.8 MTP tensors via Strata's pinned range downloader. `--verify` covers the TSV files only. Strata verifies MTP tensors separately during preparation.

If interrupted, rerun the same command. Downloads resume from `.part` files. A hash mismatch stops setup. Check the upstream source before moving a corrupt file aside. The downloader uses public HTTPS URLs. If access requires approval, follow the model publisher's terms and place the authorized file at the manifest destination; rerun setup to verify it. Keep credentials out of the checkout.

### v0.1 benchmark: Qwen4 on Gen4 and Gen3 NVMe

The dedicated Gen3 drive delivered nearly the same sustained decode speed as the Gen4 system drive. The Gen4 drive started about three seconds faster. If space on the system drive is tight, the dedicated drive is a good option for this workload.

| Qwen4 35B-A3B STQ, direct PLE | Samsung PM9C1b 1 TB · system | GIGABYTE G325E500G 500 GB · dedicated |
|---|---:|---:|
| Negotiated PCIe link | Gen4 ×4 | Gen3 ×4 |
| Sequential read, 1 MiB blocks, four readers | 5,295 MiB/s | 3,017 MiB/s |
| Random read, 4 KiB blocks, four readers | 149 MiB/s | 200 MiB/s |
| Mean startup | 66.37 s | 69.37 s |
| Mean sustained decode | 165.60 tok/s | 165.15 tok/s |
| Short answer checks | 10/10 | 10/10 |
| Vision checks | 2/2 | 2/2 |

We tested the same local uncensored 3-bit Basalt variant on both drives with an RX 9070 XT, DFlash2-8, NVFP4 KV cache, dynamic vision and 128K context capacity. The installer supplies the standard variant. Each inference run used a short prompt and generated 1,024 tokens. In run order (system, dedicated, dedicated, system), decode rates were 165.7, 163.9, 166.4 and 165.5 tok/s. The 0.27% difference between means was smaller than run-to-run variation. Full-context decode was not tested here.

Startup timings used previously verified files and exclude the launcher's checksum pass. The read figures come from a separate direct I/O probe. These results compare two installed drives; they do not isolate the effect of PCIe generation.

### Optional: stage Qwen4 or Compact on a dedicated Linux drive

Use a mounted filesystem that supports hard links, with about 27 GiB free. Replace `/mnt/offload` with your mount point. These commands leave the original model in place. They do not format or mount drives.

```bash
tools/native-python/bin/python offload.py /mnt/offload --stage
STQ_OFFLOAD=/mnt/offload STQ_PLE=direct ./run.sh qwen4
```

Staging and each offload launch verify the entire copy against `models.tsv`. This adds startup I/O and can warm the page cache. Set `STQ_FALLBACK=1` to use the local file if the drive or copy is missing. Checksum failures always stop startup. Omit `STQ_OFFLOAD` for the original behavior. This option selects the Basalt file and lets Caldera read PLE rows on demand. Expert placement remains under engine control.

For Compact, stage the main pack with about 36 GiB free. The DMTP-5 draft and tokenizer stay in the original installation. Set `NCX_FALLBACK=1` to allow local fallback when the copy is absent.

```bash
tools/native-python/bin/python offload.py /mnt/offload --stage --model compact
NCX_OFFLOAD=/mnt/offload ./run.sh compact
# Optional: release 2.48 GiB of pinned memory on the reference machine
NCX_OFFLOAD=/mnt/offload NCX_PIN_GIB=28 ./run.sh compact
```

Keep automatic sizing for speed. `NCX_PIN_GIB` limits the expert pool in pinned host memory, not total RAM usage. With a 64 GiB host and the dedicated Gen3 ×4 SSD, two runs per setting gave:

| Pinned expert pool | Decode (tok/s, mean) | SSD reads during 1,024-token request (MiB, range) |
|---|---:|---:|
| Automatic (30.48 GiB here) | 67.0 | 13–17 |
| 28 GiB | 66.3 | 240–621 |
| 24 GiB | 57.7 | 518–1,003 |
| 16 GiB | 52.1 | 846–1,351 |

All 40 short checks passed. The two sweeps ran in opposite order with the same 8K DMTP-5 profile. Reads are device-wide counters; filesystem caching and other activity can affect them. These trials used a preverified copy. The launcher's checksum pass can change cache behavior. Unset `NCX_PIN_GIB` to restore automatic sizing.

To compare drives, run `python3 storage_probe.py /path/to/local.basalt /path/to/copy.basalt` while idle. The read-only probe prints JSON lines with MiB/s and latency in microseconds. Direct mode requires Linux direct I/O support. Buffered and mapped tests reuse the same offsets and can hit RAM. Reader counts indicate concurrent threads; the probe includes software overhead. Use the inference benchmark to decide which drive to use.

## 3. Start one server

```bash
./run.sh qwen4
```

Replace `qwen4` with the selected name. Wait for the server to load, then open a second terminal. For servers on port 8081:

```bash
curl -fsS http://127.0.0.1:8081/v1/models
python3 benchmark.py
```

The benchmark discovers the loaded model, runs five short checks, and reports engine decode and wall-clock rates separately. It stores a summary in `logs/`. The checks look for expected text and a normal stop. The long response is timed only. Stop the server with **Ctrl+C** before starting another model.

Inkling uses `http://127.0.0.1:8097/v1`. Glimmer uses `http://127.0.0.1:8096/v1` with TabbyAPI authentication; keep its generated `src/tabbyAPI-*/api_tokens.yml` private. Treat the other local endpoints as unauthenticated. Do not expose them to a network.

## 4. Benchmark Inkling and Glimmer

With no other server running, these clients start and stop their own temporary loopback servers. The Glimmer benchmark disables authentication for the trial. Results can include generated text; keep `logs/` private.

```bash
python3 ie-bench.py 32:5:p0.7
python3 ie-report.py logs/ie-*
python3 glimmer-bench.py 64:7:512:q6 64:15:512:q6
python3 glimmer-report.py logs/glimmer-*
```

The default Inkling **server** uses low reasoning effort and sampling for completed answers. The separate desktop stability check uses the greedy depth-5 **benchmark** preset above. To reproduce the tuned depth-6 preset, use `python3 ie-bench.py 32:6:p0.7`. Earlier model variants are historical references; `setup.sh all` fetches the six selected production profiles.

## 5. Compare local settings

Stop other inference jobs and leave the desktop idle. Pick one installed model. The first command previews the comparison. The second launches four benchmarks and saves results under `logs/tune-*`.

```bash
tools/native-python/bin/python tune.py gemma
tools/native-python/bin/python tune.py gemma --run
# Glimmer: compare end-to-end time for recall from a long document
tools/native-python/bin/python tune.py glimmer --documents --run
```

| Model | Setting | Control → candidate |
|---|---|---|
| `qwen4` | DFlash2 depth | 8 → 6 |
| `qwen38` | MTP minimum probability | 0.5 → 0.4 |
| `gemma` | MTP depth | 4 → 3 |
| `compact` | Expert scratch slots | 64 → 32 |
| `inkling` | DSpark depth, greedy benchmark at minimum probability 0.7 | 5 → 6 |
| `glimmer` | Prefill chunk size | 512 → 1024 |
| `bolt` | LiLiCorr depth, local files required | 4 → 2 |

The tuner runs control, candidate, candidate, control. Each run must pass its short checks and generate 1,024 tokens on the same coding prompt. The tuner compares engine decode rates, including reasoning. It withholds a recommendation if repeated rates for either setting differ by more than 5%. The candidate must beat the control by more than 2% in both pairs. The printed launch command is optional. Defaults stay unchanged. Other environment overrides remain active, so start from a clean shell for a baseline. Inkling uses greedy generation here; its interactive sampling preset is separate.

For Glimmer, `--documents` ranks settings by the inverse of wall time for a correct recall answer from the same 60,000+ token prompt. It records peak board memory and still checks the 1,024-token generation. The larger chunk can use more VRAM. This test measures the entire request, including processing the prompt and generating the answer.

**Glimmer long-document preset:** `GLIMMER_SPEC=64:15:1024:q6 ./run.sh glimmer`. On the RX 9070 XT, increasing the prefill chunk from 512 to 1,024 reduced mean time to a correct answer on a 60,584-token synthetic recall prompt from 38.42 to 33.45 seconds (12.9% less time). All four trials passed. Peak board usage increased from 14,484 to 15,064 MiB. Keep the default 512 for more desktop headroom; both settings decoded at about 108 tok/s on the separate generation test.

### Offline checks

Run `python3 -B -m unittest discover` from the checkout with Python 3.11 or later. These tests cover manifest selection, interrupted setup, checksum failures, SSD staging and tuner decisions. They use temporary files and require no downloads, GPU or second drive. Use `./setup.sh MODEL --verify` to check actual downloads and the benchmark commands above to test inference.

## Acknowledgments

Thank you to the original authors, maintainers and contributors who made these seven profiles possible. Radeon Foundry began with experiments on [Niko1221/Strata](https://github.com/Niko1221/Strata). Special thanks to the Strata team for the HIP engines, expert caching and model preparation tools used for Qwen3.8 and NemoChonk Compact.

| Project | What we use |
|---|---|
| [yassinsolim/Caldera](https://github.com/yassinsolim/caldera) | Qwen4 STQ inference, DFlash2 drafting and vision support |
| [SaloQT/rdna4-amd-infer](https://github.com/SaloQT/rdna4-amd-infer) | Inkling’s RDNA 4 kernels, conversion tools and speculative decoding |
| [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) | Gemma’s HIP server and the kernels we tuned, plus GGUF tools for Inkling |
| [parth-thakre/exl3-rdna4-recipes](https://github.com/parth-thakre/exl3-rdna4-recipes) | The RDNA 4 build and configuration recipes for Muse Glimmer |
| [turboderp-org/ExLlamaV3](https://github.com/turboderp-org/exllamav3) and [theroyallab/TabbyAPI](https://github.com/theroyallab/tabbyAPI) | Glimmer’s EXL3 inference engine and API server |
| [AMD ROCm](https://github.com/ROCm/ROCm), [TheRock](https://github.com/ROCm/TheRock) and [PyTorch](https://github.com/pytorch/pytorch) | GPU runtimes, build tools and tensor operations |

We also thank the teams who trained, quantized and published the models and assistants:

- **Qwen4 and Qwen3.8:** [Qwen](https://huggingface.co/Qwen/Qwen3.8-Flash-Next), [florian862-art](https://huggingface.co/florian862-art/Qwen4-35B-A3B-STQ-Basalt) and [ISTA-DASLab](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF).
- **Inkling:** [Thinking Machines](https://huggingface.co/thinkingmachines/Inkling-2-Mini) and [AtomicChat](https://huggingface.co/AtomicChat/Inkling-2-Mini-GGUF).
- **Gemma:** [Google](https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf) and [RachidAR](https://huggingface.co/RachidAR/gemma-4-26B-A4B-it-qat-assistant-q4_0-gguf).
- **NemoChonk Compact:** [Mistral AI](https://huggingface.co/mistralai) and [strata-engine](https://huggingface.co/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata).
- **Muse Glimmer:** [Honkware](https://huggingface.co/Honkware/Muse-Glimmer-1.5-30B-exl3-3.0bpw) and [aktor-lab](https://huggingface.co/aktor-lab/Muse-Glimmer-1.5-30B-assistant-EXL3-4.0bpw-mixed).

Thanks also to [magnitudedev/Magnitude](https://github.com/magnitudedev/magnitude) and [MontyMcK/llama-smie](https://github.com/MontyMcK/llama-smie) for ideas behind our expert caching and transfer experiments. Neither project is installed by Radeon Foundry. See [SOURCES.md](SOURCES.md) for release links and redistribution guidance.

## Project layout

- `setup.sh`, `fetch.py`, `engines.tsv`, `models.tsv`: installation and integrity checks.
- `run.sh`, `native.py`, `qwen38.py`, `gpu_devices.py`: launch profiles and device selection.
- `build-*`, `compile-native`, `prepare-qwen38`: local builds, kernel overlay and model conversion.
- `benchmark.py`, `*-bench.py`, `*-report.py`: local measurements.
- `tools/`, `build/`, `src/`, `.cache/`, `models/`, `logs/`: generated, excluded from Git. Keep the checkout in place after setup; environments and build files can contain absolute paths.

The individual engines and settings were benchmarked on the reference machine. The combined installer has not been validated end to end on a fresh Linux installation.

## License

Radeon Foundry’s original code, documentation, configurations and benchmarks are available under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). This source-available license excludes Anthropic and the other parties defined in Section 2. Redistributors must preserve the required notices and exclusion.

Third-party engines, model weights and other dependencies retain their own licenses and terms. See [SOURCES.md](SOURCES.md) for the upstream projects.
