# RX 9070 XT: kernel and long-context review

These upstream measurements guided private v0.5 trials on gfx1201. They do not establish local performance.

1. [RDNA Lab R210](https://github.com/MrLordCat/llama.cpp-rdna-lab/blob/a2b7cf468/docs/research/experiments/R210_one_card_475k.md) reports 97–103 tok/s on one card with Q4 MTP after 457K prompt tokens. [R220](https://github.com/MrLordCat/llama.cpp-rdna-lab/blob/a2b7cf468/docs/research/experiments/R220_kv_in_pieces.md) tests chunked KV verification with a different Qwen3.8 model (27B dense). Measure bytes transferred and time to accept a token before applying this to the 122B MoE.
2. [AMD FP16 GEMM, tables 11–17](https://rocm.blogs.amd.com/software-tools-optimization/rdna-fp16-gemm/README.html): test grouped workgroup order, prefetch interleaved with WMMA, then one vs two LDS buffers. On gfx1201 a tuned single-buffer 192×224 tile took 7.73 vs 8.05 ms for 8192 cubed and 26.64 vs 28.54 ms for 8192×28672×8192 against hipBLASLt. These are large FP16 matrices with FP16 accumulation. Preserve the current accumulation precision. Sweep actual prefill shapes and keep narrow decode and verification on separate paths.
3. [Neon](https://github.com/apersomany/neon-kernels/tree/be3c8789d5197a41e7fa532a3e87a0f684a73d3c): test weight-only tiling first, then fuse activation layout changes into existing kernels. Include repacking and peak VRAM in measurements. The [cache data](https://github.com/apersomany/rdna-4-cache-indexing) is for gfx1200; verify stride sensitivity on gfx1201. The Qwen3-4B results are for prefill on a 9060 XT. Its PyTorch linear paths do not directly consume the seven installed low-bit formats.

4. [Ember 2.2.0](https://github.com/Kryzern/ember-engine/releases/tag/v2.2.0) and [repository](https://github.com/Kryzern/ember-engine): the Windows CUDA release reports 304.5 tok/s on code and 275.4 overall on a 5070 Ti. Its approximate one-bit draft head screens vocabulary candidates before exact rescoring of 24. The author reports about 3.1% improvement at a 161 MiB cost. A 16-node speculative tree is not equivalent to predicting 16 consecutive tokens. A HIP experiment would need its own head layout, acceptance measurements, and a new memory check. Do not load these binaries or infer Radeon performance from those numbers.

## Local experiment

32K STQ, learned expert placement, width 8, NVFP4 KV and 1,536 MiB reserve. Each launch warms the code prompt, then measures three 1,024-token generations including reasoning. Rates use total tokens divided by summed engine decode time. A separate arithmetic check and an uncached three-code ledger check follow. See [local evidence](../evidence/rdna05.json).

| 29,180-token screen | Decode tok/s | Prefill tok/s | First token | Recall wall | Peak MiB | Junction |
|---|---:|---:|---:|---:|---:|---:|
| Rebuilt control | 179.60 | 4,328 | 6.9 s | 7.448 s | 15,631 | 98°C |
| Padded stride | 176.74 | 4,274 | 6.9 s | 7.517 s | 15,637 | 99°C |

Both answered correctly. Acceptance was 70%, 70%, 72% in each. Padding cleared the historical v0.3 result of 174.07 but lost 1.59% against the contemporary control. Single launches only. The pipeline launch reached the 100°C junction cutoff during retrieval; it was stopped and excluded. This does not establish the cause of the temperature rise.

### Lower-residency Qwen4 comparison

For a separate 4,130-token recall test, limit all three binaries to 8,000 resident experts, with the same 1,536 MiB reserve. Keep the 15,850 MiB and 100°C cutoffs. All six launches passed arithmetic and recall. Peak usage was 14,026 MiB and junction temperature reached 92°C. Each direction has its own control.

| Kernel | Pooled decode tok/s | Forward / reverse vs control | Prefill tok/s, forward / reverse |
|---|---:|---:|---:|
| Control | 164.73 | reference | 2,723 / 2,733 |
| Grouped workgroups | 163.81 | −0.36% / −0.76% | 2,441 / 2,729 |
| Skip empty KV tiles | 164.67 | +0.57% / −0.64% | 2,739 / 2,728 |

Neither candidate beat its paired control by more than 2% in both orders or reached the v0.3 reference. Do not compare the lower-residency rates directly with the earlier 29K screen. Measurements cover the whole application; kernel-level timing and exact dispatch counts were not captured.

`rdna05.py base stride pipeline group kv` produces isolated binaries from the pinned local build. `stride` pads the temporary normalized activation by 256 bytes per token in the producer and all ten readers. `pipeline` preloads the next weight fragment and pads LDS. `group` changes workgroup order in groups of eight with a short tail. `kv` limits sparse verification reductions to active chunks, preserving the allocated slot stride. Precision and stored weights are unchanged.

### Gemma and Muse methodology

`build-gemma-lds05` rebuilds the 64×64 Q4_0/Q8_1 prefill kernel twice, with 72 and 80 bytes between shared-memory rows. At 64 tokens per batch there is only one row of workgroups, so reordering that dimension cannot help. Small decode uses a different kernel. The 13,824 MiB control stopped at 15,852 MiB whole-board use before completing the first recall. Use a separate 12,800 MiB comparison with three independent 6.4K ledger prompts per launch. Report latency through the first token, including prompt processing.

Gemma kept 3,381 experts resident at 12,800 MiB. The wider layout increased mean time to first token from 28.61 to 29.76 s on 6,444-token prompts. Adventure decode was 181.50 vs 176.66 tok/s and SQLite 249.75 vs 248.28 (72 vs 80 bytes). All 24 checks passed, including 12 recalls, and the token IDs matched for each workload across all four launches. Peak was 14,689 MiB and 80°C. Retain 72 bytes. The v0.3 standalone reference of 223.67 tok/s used a larger memory budget.

Muse uses the existing 15-token assistant at 32K. `head8192` requests a frequency-selected shortlist of 8,192 columns with automatic fallback and an isolated cache for each synthetic run. `head0` disables shortlisting. This tests a related idea, not Ember's one-bit classifier, 16-node tree or Windows binaries. The setting alone cannot show how often the backend took the sparse path.

### Muse: time to benefit

The draft model can propose tokens from a changing subset of the vocabulary. The target still checks proposals with the full vocabulary. The [pinned implementation](https://github.com/turboderp-org/exllamav3/blob/603c31c4bc6c209b9893dbdfcbaebba8753c3807/exllamav3/modules/sparse_head.py) learns from observed tokens. This makes the first response and later responses materially different benchmarks.

With an empty frequency cache the first Adventure warm-up ran at 57.85–57.98 tok/s with the shortlist, versus 95.61–95.79 for the control. The first timed generation reached 73.09–73.14; the next two reached 108.59–108.82. Pooling all six timed replies per setting gave **93.52 vs 95.27 tok/s**, below the v0.3 reference of 95.34. Peak usage rose from 14,874 to 15,463 MiB. The faster late replies alone do not justify changing startup behavior.

The sustained test changes a world name each request, keeping the underlying task familiar. A separate SQLite test starts each shortlist process with a copy of the same synthetic Adventure frequency file. The first SQLite response is timed without a coding warm-up. Later replies can learn from previous SQLite generations. The shortlist lost 23.45% and 23.48% in the two orders (81.18 vs 106.06 tok/s pooled). No user conversations or desktop cache files are used. All rates include reasoning; the arithmetic check tests a short response, not generated program correctness.

Over four 90–97 s launches, the shortlist averaged **92.29 vs 97.24 tok/s** (−5.16% / −5.01% in the two orders). The control finished nine replies per launch and the shortlist eight. Comparing just the first eight of each also favored the control, 98.69 vs 92.29. The reverse pair had a 440 MiB idle VRAM mismatch. Peak board use reached 15,492 MiB and 93°C. Both shortlist runs triggered cross-request memory warnings; the controls slowed by 8.25% and 8.85% across different prompts. Those warnings do not establish a leak or thermal throttling. None passed all stability criteria. Retain the full head.
