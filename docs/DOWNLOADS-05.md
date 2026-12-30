# First launch and tested models

## Choose a profile in Downloads

Select **Standard** (32K) for everyday chat, **Maximum Speed** (32K) for fast decoding, **Maximum Quality** (32K) for conservative generation or higher cache precision, or **Long Context** (256K) for longer inputs. The exact settings vary by model. Speed can reduce reasoning. Quality is a preference, not a measured accuracy guarantee.

Unload the model before applying changes. RF Core saves the profile and starting context per model. A manual context choice overrides the starting size. All four profiles reuse the same verified weights. If a private acceleration worker is missing, use the standard route. Insufficient memory can block a load.

The service checks public GitHub and Hugging Face revisions daily. **Check for updates** refreshes that information without changing pinned files. An unavailable source has unknown status.

## Installation and verification

After building both clients, `bash desktop05.sh` adds **Radeon Foundry** to the Linux applications menu under Radeon Foundry. The entries reference the checkout; retain it in place.

This Linux build targets the RX 9070 XT reference workstation. An existing AMD driver with GPU access is required. For new builds install Python 3.12 with venv and pip, curl, GCC/G++, make and patch. If needed set `PYTHON=/absolute/path/to/python3.12`. Use a normal user and a runtime path without spaces. Desktop compilation prerequisites are separate.

The engine check looks for complete local providers before provisioning missing components under `~/RadeonFoundry/build/rf-core-runtime/install`. It installs the user-space ROCm toolchain and dependencies, downloads pinned sources, verifies archives and builds the HIP engines including RDNA Boosts, the EXL3 recipes and Valinor. A fresh Valinor binary still requires qualification before experimental routing. Custom `RF_ROOT` locations use a sibling `Models` directory. Setup logs are under `build/rf-core-runtime/install/logs` and model preparation logs under `build/rf-core-runtime/logs`.

From a [built v0.5 checkout](../rf-core/README.md), run `bash core05.sh rust`, `bash core05.sh rust2` or `bash core05.sh lab`. Use **Models → Setup & downloads** in classic Control Center or **Downloads** in v2 and Design Lab. Startup checks engines for files already on disk. Selecting a model installs its engine and preparation tools, verifies the weights and prepares any draft or conversion. The combined Ready indicator requires all of them. Shared engines are reused. Review the upstream terms before downloading.

Qwen4 uses RF HIP STQ, Inkling uses DSpark with Standard conversion tools, Gemma uses Accelerated, Cascade uses Standard with Adaptive draft tools, Qwen3.8 uses Hybrid, and Muse and Mistral share Vector.

After setup, both RF Core and the CLI prefer `build/rf-core-runtime`. The service checks the assembled launcher, native Python environment, engine artifacts and private access file for Vector before marking an engine ready. Restart setup to repair missing links. If using a custom `RF_ROOT`, launch the service and clients with the same absolute path.

Run `python3 -B runtime/clean_setup05.py` to test each model as the first download in an isolated home. The fixtures check file selection, archive extraction, receipts and reuse without downloading weights or compiling engines. On a provisioned machine, `python3 -B runtime/check_core05.py --runtime-only --output runtime.jsonl` uses the assembled runtime for seven live 32K checks. Choose a new output filename each time. Failure logs are local diagnostics; keep them private.

**Settings** changes chat defaults for the current session. **Local Server** provides the desktop API address and opens [RF Connect](RF-CONNECT.md). LAN sharing is off by default.

| Tested model | Source format | Files | Source GiB |
|---|---|---:|---:|
| [Inkling 2 Mini](https://huggingface.co/AtomicChat/Inkling-2-Mini-GGUF) | IQ3_XXS + DSpark | 4 | 12.63 |
| [Gemma 4 26B A4B](https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf) | QAT Q4_0 + assistant | 2 | 13.68 |
| [Muse Glimmer 1.5 30B](https://huggingface.co/Honkware/Muse-Glimmer-1.5-30B-exl3-3.0bpw) | EXL3 3.0 + DFlash2 | 22 | 15.22 |
| [Nemotron Labs Cascade-3 30B A3B](https://huggingface.co/Xylolabs/Nemotron-Labs-Cascade-3-30B-A3B-GGUF) | IQ4_XS + DFlash2 | 3 | 17.69 |
| [Qwen4 35B A3B](https://huggingface.co/florian862-art/Qwen4-35B-A3B-STQ-Basalt) | STQ 3-bit Basalt | 1 | 26.55 |
| [Mistral 5 Nano 95B](https://huggingface.co/turboderp/NemoChonk-Nano-95B-A7B-Preview-exl3) | EXL3 2.60 | 16 | 31.78 |
| [Qwen3.8 Flash Next 122B](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF) | IQ2_XS | 3 | 64.20 |

The [catalog](../runtime/model_catalog05.json) pins every listed source file by revision, size and SHA-256, including separate assistants. Totals exclude engine builds, temporary files, Qwen3.8 MTP tensor ranges and prepared copies. Allow additional disk space for conversion, especially for Qwen3.8. The model library defaults to `~/Models`. The source archive contains no model weights.

One job runs at a time. Incomplete files use `.part` and resume on retry. A failed digest leaves an existing model untouched. Move a conflicting file aside only after checking your backup. Verification receipts live under `~/.local/share/rf-core/service` and are invalidated when a source file changes. A retry reuses complete files. RF Core accepts catalog IDs only; clients never supply file paths or arbitrary download URLs.
