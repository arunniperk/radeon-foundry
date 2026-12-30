# Cache investigation · 32K minimum

Experiments run on a single RX 9070 XT sharing the desktop. Use generated ledgers only. No user chats, weight changes or persistent KV files. The limits are 15,850 MiB board usage, junction and memory below 100 °C, and ten minutes per launch. No chat defaults change from this screen.

## Distinguish the cache implementations

The [42 new measurements](../evidence/kv-screen.json) include 34 recall requests (32 exact, two Bolt misses) and eight timed generations. Peak sampled board use was 14,825.43 MiB and the hottest reading was 90 °C. Gemma's earlier trials are documented separately below.

The [pinned KVMem source](https://github.com/kvmem/kvmem/tree/10c129296b8c23c2b211823914c0679175efb160) has adapters for specific engines and model architectures. Only a run through a patched adapter with a positive cache budget counts as a KVMem test. Accepting a cache flag alone cannot establish that the engine moved data. Native KV streaming and Q4/Q6 precision comparisons are separate experiments.

* Gemma 4: [32K–256K recall and paired generation](PROFILE-B.md). The 8.16% gain applies to long-prompt decode. Rolling native attention remained faster for the short reply.
* Bolt: a private `libllama` overlay excludes feed-forward layers from the hybrid attention map. Build it with `build-bolt-kv.py` after the original HIP build. The conventional and managed runs both use 40 GPU layers, Q8 KV and no speculative draft. `RF_BOLT_FILTER=1 python3 -B build/rf-v04/kv_hybrid.py bolt:4800:0 bolt:4800:4096` runs the 19,244-token comparison. The budget excludes 512 reserved generation slots. Exact recall and engine placement are separate checks. A short answer cannot establish sustained decode throughput.
* Inkling and Qwen3.8: PolyStrata `bb3381bda362` with KVMem patches, Q8, single slot, no draft. The local `kv_vocab.cpp` helper links against the existing llama.cpp `18e1bd7e` vocabulary implementation. Build it as `Profiles/B/kvmem/kv_vocab` with the corresponding `include`, `ggml/include` and `libllama` paths. The test worker is `Profiles/B/kvmem/poly-hip/strata-poly`. Never enable Inkling disk restore. The original llama hybrid adapter exited with signal 11 on Qwen3.8 during graph preparation; it is excluded.
* Qwen4: Caldera STQ weights are outside the GGUF loader. The PolyStrata Qwen4 DFlash2 path also requires CUDA in this revision. Compare Caldera INT8 with all 32,768 cells and a 20,480-cell resident set, holding the expert reserve constant. Compare Qwen3.8's native Strata engine separately.
* Muse: the installed EXL3 weights cannot load into the documented [NInfer CUDA or llama.cpp GGUF paths](https://github.com/kvmem/kvmem/blob/10c129296b8c23c2b211823914c0679175efb160/docs/glimmer-kvmem.md). Test Q4 and Q6 native target cache precision with the same draft and depth.
* Mistral: compare the 2.60 bpw EXL3 sparse-cache eligibility setting separately from the 3.12 bpw fork's explicit Q8 residency limit. Engine and quantization differ. The `kv-312full` and `kv-312host` controls use 512-token prefill, no prompt reuse and MTP2.

`final_workstation.py` uses the installed desktop launcher in a private process. Its `kv-` variants ask for three codes in a specified order from a synthetic document. The timing includes prompt processing and generation after warm-up. `kv_evidence.py` exports whitelisted numeric results and exact-match status. No launch configuration, machine paths or model text belong in that export.

## Direct adapter results

| Model | Input tokens | Native | KVMem, 4,096 slots |
|---|---:|---:|---:|
| Bolt | 4,844 | 18.16 s, exact | 19.46 s, exact |
| Bolt | 19,244 | 63.75 s, exact | 64.69 s, wrong crate name |
| Inkling | 6,050 | 3.848 s, exact | 4.077 s, exact |
| Inkling | 24,050 | 19.747 s, exact | 14.426 s, exact |
| Qwen3.8 | 6,044 | 15.589 s, exact | 23.171 s, exact |
| Qwen3.8 | 24,044 | 55.189 s, exact | 97.264 s, exact |

Bolt timings are whole launches. Inkling and Qwen3.8 timings are engine prompt processing only. Each cell is one observation. PolyStrata logged 10 pages swapped in for Inkling and 11 for Qwen3.8. The 1,024 generation slots are additional to the 4,096 working set. These are tests of a no-draft backend and do not compare against the optimized desktop engines. The loader checks the physical PCI device and all trials use a single GPU.

**Inkling confirmation:** On the same 24,050-token ledger, the reverse run took 13.603 s managed and 15.626 s native. All four recalls passed. Mean prompt time fell from 17.686 to 14.015 s (20.76% less). Both orders improved, by 26.9% and 12.9%, although the controls varied substantially. This effect did not extend to the 6K recall.

**Bolt decision:** On the same 19,244-token ledger, 8,192 slots also returned the crate name instead of its checkword (71.82 s). At 16,384 slots the model returned the correct checkword (65.98 s), still slower than the native 63.75 s. Keep native. One successful larger-budget trial does not establish a reliable minimum budget.

## PolyStrata decode

Each model ran native → managed → managed → native using the same 32K context. Each response generated 192 tokens; the decode clock covers 191 intervals. Pool by summing those intervals and dividing by total decode seconds. The last column includes prefill and decode, excluding model startup. Generated programming output was neither executed nor scored for correctness.

| Model | Input | Native tok/s | KVMem tok/s | Change | Paired changes | Mean engine seconds |
|---|---:|---:|---:|---:|---:|---:|
| Inkling | 6,064 | 62.75 | 67.26 | +7.18% | +6.07%, +8.33% | 6.936 → 6.754 |
| Qwen3.8 | 6,055 | 31.00 | 31.47 | +1.50% | +2.79%, +0.09% | 22.138 → 26.031 |

Keep Inkling's 4K setting as an experimental option for this backend only. Qwen3.8 missed the repeatable 2% threshold and paid a large prefill penalty. Keep its normal cache. The comparison isolates cache policy in PolyStrata; the desktop profiles use different engines and speculative decoding.

To reproduce the decode comparison, run from the workspace with `m=inkling` or `m=qwen38`:

```sh
RF_KV_GENERATE=1 python3 -Bu build/rf-v04/kv_poly.py "$m:1200:0" "$m:1200:4096" "$m:1200:4096" "$m:1200:0"
```

## Native cache controls

These use the installed engines and separate three-code ledger, without the KVMem adapter. The table records elapsed request time including prefill and generation. Each entry in this first comparison matched all three codes.

| Engine and weights | Input | Control | Variant |
|---|---:|---:|---:|
| Qwen4 Caldera STQ | 29,180 | Full 4.623 s | 20K requested 4.561 s |
| Qwen3.8 Strata IQ2_XS | 29,210 | Full 20.561 s | 20K requested 36.145 s |
| Muse Glimmer EXL3 | 29,301 | Q4 24.658 s | Q6 15.964 s |
| Mistral EXL3 2.60 | 29,164 | Sparse flag off 30.076 s | Eligible layers requested 25.973 s |
| Mistral EXL3 3.12 | 29,165 | Full 64.479 s | 16K resident 62.867 s |

Qwen4 in reverse order took 4.457 s at 20K and 4.550 s full. The 20K request was logged but the server still reported 32,768 slots. Neither actual migration volume nor a repeatable 2% request-time improvement was established. Keep the existing policy.

The Mistral 2.60 setting only applies to qualifying sparse attention layers. No migration was confirmed. Treat the time difference as run variation. The 3.12 fork independently reported a 0.07 GiB VRAM ring and 0.15 GiB GTT cache for 16,384 resident slots. The two Mistral engines are not interchangeable.

Mistral 3.12 in reverse order took 61.624 s at 16K and 60.401 s full. Mean elapsed time was 62.246 s at 16K versus 62.440 s full. The first pair's reported decode gain (26.4 → 29.8 tok/s) fell to 1.0% (30.0 → 30.3) in reverse. Each generated only 78 tokens. Retain the faster 2.60 desktop model; no 3.12 cache change qualifies.

Muse in reverse order took 16.074 s at Q6 versus 15.939 s at Q4. Q4 generated 105 tokens and Q6 generated 123 in each order. Q4 used about 63–76 MiB less board memory, with less than 2% difference in reported decode rate. The large first-pair latency gap did not repeat. Keep Q4 at 32K.

Qwen3.8 in reverse order took 30.777 s full versus 23.454 s at 20K. This reversed the first pair. Both generated 172 tokens, but the full-cache expert pool held 6,483 experts versus 6,597 at 20K. The test cannot isolate cache transfer costs from expert placement. Keep full residency at 32K.
