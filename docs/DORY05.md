# Dory 2.0 4B · local evaluation

The optional [Q8_0 GGUF](https://huggingface.co/netprojects/Nemotron-Labs-Dory2.0-4B-GGUF/tree/5f4c3ff3cbfacf3e965e1728b6901357b083245f) is a community quantization of NVIDIA's model. File: `~/Models/Nemotron-Dory-2.0-4B/Nemotron-Labs-Dory2.0-4B-Q8_0.gguf` (4,386,247,616 bytes). `dory05.py` checks its SHA-256 before launch. Local metadata shows 468 Q8_0 tensors, 306 F32 tensors, four loops by default and 262,144 context capacity.

`bash runtime/build-dory-local` targets gfx1201 on this workstation using the [revision NVIDIA specifies](https://github.com/shan18/llama.cpp/tree/c7a2009584dce855eb7dece379010e89f1ceb521). The model and generated binaries remain outside the source package. No change to the seven desktop routes.

```sh
python3 -Bu runtime/dory05.py 2 32 per_loop --recall
```

The guarded test requests one local slot, full layer offload, greedy decoding and a 1,536 MiB reserve. Check actual offload and recurrent execution before making GPU claims. Context selection reserves capacity; the optional ledger tests retrieval separately. `last_loop` shares recurrent attention KV only. GDN and convolution states remain per-loop. The loop selector tests repeated layers; it does not activate self-speculative decoding. Model-generated code is never run.

## Q8_0 control measurements

| Loops | Virtual layers | 32K decode, tok/s |
|---:|---:|---:|
| 1 | 52 | 48.04 |
| 2 | 76 | 32.52 |
| 3 | 100 | 24.65 |
| 4 (model default) | 124 | 19.74 |

Each row pools two 1,024-token responses including reasoning. Each configuration returned 112. Two loops retrieved LARCH from a 28,050-token prompt. With two loops and shared attention, short-prompt decode stayed within 32.51–32.74 tok/s at 32K through 256K capacity; the 256K run peaked at 10,894 MiB. Reducing loops changes the model's computation. Compare kernel changes at the same loop count.

The scheduler trace at one loop placed 23 rectangular gated delta operations on CPU during decode even though all 53 weight layers were offloaded. `python3 -B runtime/dory_gdn05.py` builds an isolated dispatch library for the 64×32 scalar-gated, single-state, non-replay case. It still delegates to device capability checks. Run `python3 -Bu runtime/bench_guard05.py ../../Profiles/C/dory/gdn/parity` to compare the entire output and recurrent state against CPU for 1, 3, 17 and 128 tokens. Use `--gdn` only after that test passes and check the scheduler trace with `GGML_SCHED_DEBUG=2`.

The local parity check passed across 1,244,160 values, maximum absolute difference 2.24 × 10⁻⁸. The control runs recorded whole-launch memory growth flags on the three- and four-loop runs and each shared-cache run. These samples include initial model loading; they cannot isolate steady-state growth.

## Throughput experiment

`dory_waves05.py` recompiles only single-column Q8_0 matrix-vector dispatch for one, two or four waves per block. The original uses eight. Separate per-process library paths and a check of the loaded mapping keep the desktop runtime unchanged. Compare the unmodified control with each wave count, whole-graph replay, graph optimization, attention off, and Q8 or Q4 attention caches. The model weights stay Q8_0 in every case.

`dory_tune05.py` reads completed `tune-*.log` screens and runs control, candidate, candidate, control. Each sustained launch has a full warm-up, 16 or more changing requests of 1,024 tokens over at least 90 seconds, and arithmetic checks before and after. An improvement must exceed 2% in both orders, with at most 5% control drift and slowdown, and at most 128 MiB idle difference. Separately compare the selected candidate's trace, expression, ordering, math and retrieval answers with the original before use. This new model has no v0.3 baseline.

`python3 -B runtime/dory_cache05.py` builds a separate single-token conditioning experiment. `--projections` on the benchmark selects that library. The 24 recurrent and 14 output blocks depend on fixed per-loop progress and budget. Cache their scale, bias, gate and optional adapter projections within one graph. Multi-token prompt processing, input-dependent state updates and attention retain their original computation. The experiment requires full placement on one device without LoRA. `dory_tune05.py --projection-report` takes four logs in control/test/test/control order. It checks the recorded graph markers, generated lengths, finish reasons and hashes of reasoning and visible text. Text equality does not establish bitwise logit equality.

`python3 -B runtime/dory_waves05.py 2` builds paired-row alternatives. All 468 Q8_0 matrices in this specific file have row counts divisible by 32. Compare `--rows 2 --waves 1`, `2` and `4` between two untouched controls (`tiles.log`). After four matched `projection-0.log` through `projection-3.log` launches, `python3 -B runtime/dory_combo05.py --run` screens combinations. Two-row selection requires more than 2% above the faster bookend. Projection selection also requires identical returned output in all four short trials. A new combination must pass a fresh sustained comparison and separate quality checks. The experiment never switches the desktop model.
