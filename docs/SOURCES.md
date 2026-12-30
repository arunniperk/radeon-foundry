# Sources and redistribution

The repository contains local orchestration and tuning scripts. The installer retrieves upstream projects and weights separately. Check each publisher’s license, use policy and access requirements before installation. No rights to redistribute engines or weights are granted here. In particular, the tested SaloQT snapshot had no clear redistribution license; obtain permission before sharing its code or binaries.

| Profile | Upstream engines | Model publishers and file requirements |
|---|---|---|
| Qwen4 | [Caldera](https://github.com/yassinsolim/caldera) | [florian862-art STQ pack](https://huggingface.co/florian862-art/Qwen4-35B-A3B-STQ-Basalt) |
| Inkling | [SaloQT](https://github.com/SaloQT/rdna4-amd-infer), [llama.cpp conversion library](https://github.com/ggml-org/llama.cpp) | [AtomicChat](https://huggingface.co/AtomicChat/Inkling-2-Mini-GGUF), [Thinking Machines](https://huggingface.co/thinkingmachines/Inkling-2-Mini) |
| Gemma | [llama.cpp](https://github.com/ggml-org/llama.cpp) | [Google QAT](https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf), [RachidAR assistant](https://huggingface.co/RachidAR/gemma-4-26B-A4B-it-qat-assistant-q4_0-gguf) |
| Qwen3.8 | [Strata](https://github.com/Niko1221/Strata), [HIP engine release](https://github.com/Niko1221/Strata/releases/tag/v0.2.34) | [ISTA-DASLab](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF), [Qwen MTP tensors](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) |
| Compact | [Strata NCX](https://github.com/Niko1221/Strata) | [strata-engine](https://huggingface.co/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata) |
| Glimmer | [RDNA 4 recipes](https://github.com/parth-thakre/exl3-rdna4-recipes), [ExLlamaV3](https://github.com/turboderp-org/exllamav3), [TabbyAPI](https://github.com/theroyallab/tabbyAPI) | [Honkware](https://huggingface.co/Honkware/Muse-Glimmer-1.5-30B-exl3-3.0bpw), [aktor-lab](https://huggingface.co/aktor-lab/Muse-Glimmer-1.5-30B-assistant-EXL3-4.0bpw-mixed) |
| Bolt REAP50 | [llama.cpp HIP](https://github.com/ggml-org/llama.cpp) via Gemma | [Three local GGUFs](BOLT.md); [checksums](../runtime/bolt.sha256) identify tested files only. Upstream provenance unverified. |

`engines.tsv` and `models.tsv` contain tab-separated profile names, SHA-256, destination and URL. The Qwen4 pack matches the benchmarked bytes; another pack with the same filename has a different digest. GitHub can regenerate archives. Investigate mismatches before changing any digest. The manifests verify downloaded bytes, not later edits or generated binaries.

Default package sources are PyPI, [AMD TheRock](https://rocm.nightlies.amd.com/v2/gfx120X-all/) and [PyTorch ROCm](https://download.pytorch.org/whl/rocm7.2). The Python requirements pin versions, not wheel hashes. Network availability and package retention can change.

## Optimization references

Strata provides Compact’s [expert cache and transfer streams](https://github.com/Niko1221/Strata/blob/1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2/engine/src/nemochonk/ncx/ncx_main.cu) and [adaptive speculation](https://github.com/Niko1221/Strata/blob/1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2/engine/src/nemochonk/ncx/ncx_spec2.inc). Foundry’s local experiments evaluate draft costs, pinned-memory budgets and transfer ordering on the RX 9070 XT. Experimental changes to NCX are outside the standard installation.

[Magnitude](https://github.com/magnitudedev/magnitude) informed the investigation of three-tier expert residency and predictive prefetch. [llama-smie](https://github.com/MontyMcK/llama-smie) informed the investigation of overlapping resident GPU work with expert misses. Both are design references. The installer includes no code from either project.
