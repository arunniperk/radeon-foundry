# Radeon Foundry v0.2 — local optimization plan

Target: Linux, Ryzen 7 5800X, 64 GiB RAM, one desktop RX 9070 XT (gfx1201, 16 GB), Gen4 system SSD and dedicated Gen3 SSD. No GUI, driver changes, secondary GPU or publication. Use [the evidence checklist](OPTIMIZATIONS.md) for completed experiments and [the changelog](../CHANGELOG.md) for v0.1 comparisons. Finish each model before advancing. Reopen a rejected experiment only for a new mechanism or workload.

## 0. Measurement and acceptance

Use `python3 runtime/tune.py MODEL --screen --run` to stop after the first pair when no requested score improves. A screen can miss a small gain due to noise; it cannot select a winner. Promising candidates finish the reverse pair. Omit `--screen` for unconditional four-run comparisons. Final regression always runs in full.

`whole_trial.system_nvme_read_mib` records reads by Linux NVMe namespace from startup through cleanup. This includes model verification and unrelated system I/O. Page-cache hits do not generate device reads. A missing or reset counter is excluded; zero means the counter did not advance.

`tune.py` and `regression.py` record `whole_trial` elapsed seconds and sampled board power, GPU busy and memory busy (mean, peak and valid sample count where available). The 150 ms sampling interval includes startup, requests, shutdown and the desktop. Memory busy is utilization, not a bandwidth estimate. The VRAM guard remains mandatory and rejects the trial after cleanup. Missing optional readings are omitted.

- [x] Kernel, register, LDS and scratch report by launch geometry; union of dispatch intervals and overlap with explicit copies. Mapped reads do not appear as ordinary DMA copies.
- [ ] Separate loading, prefill, first/second token and steady decode. Record wait time, expert misses, bytes from engine counters where available, SSD reads, power, peak VRAM and throughput. Trace for diagnosis; time release binaries uninstrumented.
- [ ] Use [AMD HIP](https://rocm.docs.amd.com/projects/HIP/en/latest/how-to/performance_guidelines.html), [GPUOpen](https://gpuopen.com/learn/using_matrix_core_amd_rdna4/) and [vLLM discussion](https://github.com/vllm-project/vllm/issues/28649) to choose launch geometry by shape. Check alignment, tails, split-K, graph replay, nonfinite results, numerical error and cross-CU visibility. No blanket FP8 patch.
- [ ] Compare the actual default and candidate in both orders on the same weights, seed, context, prompt and memory budget. Require at least 2% repeatable improvement on both coding prompts for a general decode change, control drift ≤5%, no failed checks and peak board usage ≤15,850 MiB. Keep special-purpose wins opt-in. Check reference outputs, exact counting, recall, vision where supported and separately completed coding answers. A capped generation measures speed only.

## 1. Qwen4 STQ — Caldera

Status: learned rankings verified on held-out prompts, available by opt-in. Interval 2 exceeded the board limit at the shipping reserve; further tests used larger reserves. The newer Caldera comparison gave mixed results. See the checklist for conditions and limits on attribution.

- [x] Profile paired projections, specialize the two large shapes, test PLE fusion, frequency decay, cache update intervals, 128K vision and recall. See the checklist for mixed results.
- [ ] Confirm interval 2 against automatic placement at the shipping reserve. Compare hot sets learned on disjoint prompts, mapped misses, grouped uploads and adaptive swaps. Use [Hipfire](https://github.com/warpfront/hipfire) as a design reference.
- [ ] Review [Caldera showcase](https://www.reddit.com/r/ROCm/comments/1yn31yd/showcase_caldera_multiarch_hipwmma_llm_kernels/) and [24 subsequent commits](https://github.com/yassinsolim/caldera/compare/f2e975e75c55c5888cceed6604e79fa7086ad757...52bef0b1751db3b2adfcc7ad9a484d63db241ffb). Compare FP8/NVFP4 WMMA prefill, verify-width-specific router, shared expert and activation quantization fusion, spill guards and synchronization. Much of the new tuning targets gfx11. Confirm gfx1201 dispatch before attribution. Keep standard and private uncensored packs separate.

## 2. Qwen3.8 Flash Next 122B — Strata IQ2_XS

Status: middle-window analysis isolated mapped reads (42.07% of summed kernel time). Tested admission, adaptation warmup, pinning, worker balance, PCIe split and staging controls. None qualified for a default change. See the evidence checklist for the individual comparisons.

- [x] Initial trace `1798022695587763975`: five mapped-row copy geometries sum to 60.54% of kernel time from first `native_gu_fused_kernel`. Includes non-steady work. Isolate decode before drawing bandwidth conclusions.
- [ ] Test mid-coverage admission, adaptive warm interval, pinned hot fraction, PCIe share and CPU worker balance. Compare batched rows, event-driven staging and double buffering. Measure CPU waits and hit rate. Avoid expert skipping.
- [ ] Profile IQ sign unpack, IQ4_XS multi-column projections, recurrent operations and MTP verification; check checkpoint reuse after changed facts. Caldera's hc8 and agent-scope fixes concern its own 122B path; its UD-IQ1_S result is a different quantization.

## 3. Mistral 5 Nano — Compact NCX

Status: a private Linux reader passed byte comparisons against synchronous reads from both Compact packs. Engine measurements are separate from these reader checks. Keep the synchronous path as the reference.

- [ ] Study [HermesVC's feature branch](https://github.com/HermesVC/Strata-nemochonk-r9700/tree/3a828708b182872ed21827667fa0b90592640362) independently of its main branch. Test mapped small transfers, event submits, staged windows, exclusive elastic cache, gfx12 WMMA indexer, row top-k, dense FP8 fidelity, prompt rendering parity and cheaper draft scoring with full verification. Its Windows 32 GB official safetensors engine differs from Linux NCX Compact. Check prompt-pool restore on interruption and reset.
- [ ] Combine Hipfire's cold-slot borrowing and separate prefill/decode rankings with the existing MTP pool. Measure restoration cost, second-token stalls and held-out reuse. Compare [Magnitude](https://github.com/magnitudedev/magnitude) deadline-aware prefetch and [llama-smie](https://github.com/MontyMcK/llama-smie) CPU misses concurrent with GPU hits. Preserve speculative correctness.
- [ ] Compare buffered reads and bounded native io_uring across RAM budgets, cold/warm requests and Gen3/Gen4. Include queue depth, coalescing, cancellation and synchronous fallback. Keep automatic pinning as control. Compare EXL3 separately for long documents.

## 4. Inkling 2 Mini — SaloQT

Status: keep the sampled DSpark-5 profile. The GPU trace, scheduling, sampled rotated KV and checkpoint-reader comparisons are recorded in the checklist. The optional greedy and long-context profiles remain separate.

- [ ] Extend [SaloQT](https://github.com/SaloQT/rdna4-amd-infer) tests: IQ3 unpack, spill and launch gaps, Q4 verification by context, GPU shortlist and sampling fidelity, DSpark depth by sampling mode, tokenizer warmup, rotated KV, segmented cache and expert slot balance. Check 32K/96K/128K and vision.
- [x] Compare native async checkpoint restore and threaded reads against the synchronous reference in separate trials. Verify invalidation after an edited key and use a separate, locked checkpoint directory per profile. Keep experimental binaries private.

## 5. Gemma 4 26B — llama.cpp HIP

- [ ] Isolate [RDNA Boosts](https://github.com/stew675/llama-cpp-rdna-boosts) block 0011, adaptive MTP, head-512 attention and [R9700 Gemma](https://github.com/vectorweft/r9700-gemma4) MMVQ wave/row table for 2–8 columns, MMQ scheduling, WMMA Q4 prefill and head-256/512 attention. Check [gfx1201 fork](https://github.com/tlee933/llama.cpp-rdna4-gfx1201) for distinct implementations.
- [ ] Adapt concepts from [14 RDNA2 patches](https://www.reddit.com/r/LocalLLM/comments/1ycw2jv/14_dropin_rocmhip_patches_for_llamacpp_on_amd/): Wave32 reductions, scratch elimination, raw KV tiles in LDS, physical CU fill, quantization fusion, IQ unpack where relevant. No gfx1030 constants or blind patch application. Compare F16 and compressed KV, small verify batches and long prefill with assistant enabled.

## 6. Muse Glimmer — EXL3

- [ ] [RDNA4 recipes](https://github.com/parth-thakre/exl3-rdna4-recipes/tree/d6d4d91359ca92866cc34b3f6d33dc23f370c805) matches the installed revision. Profile packed verification, attention and draft KV, CPU codebooks, adaptive chunking, expert swaps and slot balancing. Separate single-stream, two-slot, vision and 64K–256K document tests. Caldera's new dense STQ path requires a compatible pack; do not assume EXL3 compatibility.

## 7. Nemotron 3.5 Bolt — local 16 GB REAP50 IQ2_XXS

- [x] Inspect the local GGUF headers. The 74B-A9B-labelled REAP50 file is the `nemotron_h_moe` target. The two 24GB-labelled files are a LiLiCorr `dflash` draft and a `nemotron_omni` vision projector.
- [x] Compare tensor metadata. The pruned target stores 40,942,315,344 tensor elements across 843 tensors; report it separately from the full 74B model. All 131,072 vocabulary entries match the draft byte for byte. Its six taps (2, 19, 36, 52, 69, 86) fit within 88 layers and feed a 24,576-to-4,096 projection. The vision projector outputs 4,096 features. These checks establish compatible dimensions only.
- [x] Confirm target loading and reference answers at 8K on the RX 9070 XT. Screen CPU expert placement and KV choices. Verify draft and projector independently and together. Longer contexts remain unqualified.
- [x] Add a seventh, explicit [local regression profile](BOLT.md). The installed-build smoke test passed five short checks and measured 91.64 tok/s on adventure, with peak board use of 15,637 MiB.

## 8. Integration and local release checks

Local verification: **7/7 regression profiles passed across separate launches**, plus 40 offline tests, 46 installer checksums and the three Bolt checksums. The 64K Glimmer draft-cache control reached 15,892 MiB before comparison, so paired draft tests used 32K. Gemma F16 with microbatch 128 reached 16,122 MiB at the default reserve; the engine logged that it excluded the assistant from its fit estimate. The table uses the successful higher-reserve run.

### Desktop stability checks

These separate runs measure desktop headroom. The [release comparison](../README.md#decode-tokens-per-second-original-through-v02) uses tuned performance. Mean board power covers each whole trial, including launch and cleanup.

| Desktop profile | Explicit setting | Check tok/s | Board peak MiB | Mean W |
|---|---|---:|---:|---:|
| Qwen4 STQ | 1792 MiB reserve | 148.9 | 15490 | 123.38 |
| Qwen3.8 | 2304 MiB reserve | 73.8 | 15359 | 119.80 |
| Compact | 2304 MiB reserve | 62.1 | 15801 | 115.54 |
| Inkling | 32K greedy DSpark-5 | 164.8 | 14987 | 123.58 |
| Gemma | 2304 MiB reserve, microbatch 128 | 110.35 | 15716 | 93.13 |
| Glimmer | 64K Q6 DFlash2-15 | 97.0 | 15496 | 135.67 |
| Bolt REAP50 | LiLiCorr-4, first 8 layers' experts on CPU | 62.27 | 15815 | 119.26 |

Single 1,024-token runs including reasoning. These check the launch profiles under desktop load; use paired trials for speed comparisons. Bolt's four-layer CPU placement hit the guard. `BOLT_CPU_MOE=8` passed five short checks and completed the long request with only 35 MiB to spare below the 15,850 MiB guard.

Separate Gemma Boosts adaptive Q8 stability test: 2,304 MiB reserve exceeded the guard at 15,924 MiB. At 3,072 MiB reserve and microbatch 128, four launches averaged 81.87 tok/s on adventure and 84.15 on SQLite, with a maximum board peak of 15,238 MiB. All 28 short, counting and recall checks passed. Both coding requests reached 1,024 tokens each time; generated code was not evaluated. Keep these memory fallbacks opt-in.

- [ ] Workload tuner with per-engine build and GPU identity, rollback, deterministic controls and latency/power options. Recheck six model launches, checksums, offline tests, prompt regression, long decode, context, vision, interrupted loads and desktop guard. Update source checklist, v0.1 comparisons and local package. No push, tag or release without explicit approval.
- [ ] [Awesome RDNA](https://github.com/1337hero/awesome-rdna) is a discovery index. [whirl-llm](https://github.com/yaafi183307/whirl-llm) needs a verifiable inference implementation. [vramshare](https://github.com/Cinderella-Man/vramshare) peer transfers remain out of scope on one GPU.
