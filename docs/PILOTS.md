# Qwen4 and Gemma: nine optimization pilots

Private v0.3 measurements on RX 9070 XT, gfx1201. One process at a time. Adventure and SQLite each generate 1,024 tokens including reasoning. Combined speed is the harmonic mean; figures exclude prefill. Stop at 15,850 MiB whole-board usage or 100 °C. Repeat successful screens in reverse order before considering endurance.

Qwen4: 32K STQ 3-bit, learned profile, DFlash2-8, interval 1, decay 0.85, 1,536 MiB reserve. Gemma: Linux Mofumofu, Q4_0 QAT with Q6_K embeddings, 8K MTP3, 14,136 MiB engine budget, batch 64, 3,840 resident experts. The latter is a local one-shot backend.

| Item | Qwen4 | Gemma |
|---|---|---|
| HIP default stream | 25 synchronous H2D calls | Trace planned |
| Kernel dispatch | 105 graph launches; see API timings | Graph vs eager measured; trace planned |
| GPU speculative acceptance | Shadow prefix check in isolated verifier | GPU count with per-window CPU comparison |
| RDNA4 WMMA | Expert gate/up wave count experiment | Decode attention split policy experiment |
| Redline | No certified Basalt route established | No compatible Gemma MoE route established |
| Expert hot set | Learned vs automatic placement | Ranked vs uniform +41.61% at 12,800 MiB; full GPU has no cold experts |
| Prefill/decode borrowing | Existing Caldera expert-slot loans; compare prompt sizing | Elastic KV restored 53 experts after reset; 32,842-token first reply −41.4%. This tests KV growth. Temporary scratch lending is separate. |
| FP8 and split KV | No FP8 KV selection for qwen4exp. INT8 is separate. | Scaled int8 keys/values; vary WMMA verification split cap. No FP8 path in this port. |
| Alternative engines | Same-format Caldera revision comparison only | Matched RDNA Boosts vs Linux Mofumofu 198.71 → 249.18 combined. Mofumofu is now the speed control. |

## Evidence and limitations

Caldera trace `1798114317533066615`, 192 output tokens, dispatches [30000,70000): 749.491 ms, 39,830 kernels on stream 14 and 170 on 21. `stream_audit.py` joined all 25 stream-zero transfers to `hipMemcpy` by correlation ID: 0.145 ms copy time, 0.852 ms host API time. `hipGraphLaunch` summed 44.42 ms, `hipLaunchKernel` 3.04 ms, `hipStreamSynchronize` 115.01 ms and 838,372 `hipGetDevice` calls 55.61 ms. API durations overlap GPU work and include profiler overhead. No additive speedup inferred.

Three Caldera switch screens passed 42/42 answer checks. Early single-token commit 187.08 → 184.18 (−1.55%); prefetch of the next mixer weights 180.96 → 184.45 (+1.93%); schedule K/V after the query 190.58 → 183.99 (−3.46%). These are conditional configuration tests. Early commit does not replace CPU speculative acceptance.

[Hipfire model support](https://github.com/warpfront/hipfire/blob/c1061ff00/docs/MODELS.md) lists dense Gemma4 without a published model and Qwen4 quantized packs. Neither establishes an import path for the installed files. [Redline](https://github.com/warpfront/hipfire/blob/c1061ff00/README.md#redline) requires engine integration and replay certification. HIP graphs do not demonstrate retained PM4 replay. No raw command submissions or driver changes. [Mofumofu baseline](https://github.com/qweqweewqe7-create/mofumofu/tree/8558221bf14c3bcfab9025476fdb91774a5d2ee1), [Caldera baseline](https://github.com/yassinsolim/caldera/tree/f2e975e75c55c5888cceed6604e79fa7086ad757).
