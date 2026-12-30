# Post-v0.4 workstation trials

The local v0.4 archive ends at `bf12f9f`. Its Bolt benchmarks and pre-Valinor settings remain frozen. The workstation now exposes `nemotron-cascade-3-30b` in place of `nemotron-bolt-74b`. The previous files remain on disk for rollback.

## Cascade-3

- Xylolabs/Nemotron-Labs-Cascade-3-30B-A3B-GGUF, revision `b96292abb569729142af5504535edee968a87f36`. IQ4_XS, 17,936,709,312 bytes. The download matched the SHA-256 recorded in `cascade.py`.
- Existing llama.cpp HIP, 1,536 MiB fit target, Q8 KV, 128 microbatch. `/props` verified capacities of 32,768, 65,536, 131,072 and 262,144. The server returned both 112 and LARCH at every capacity. Short checks do not validate long retrieval. A separate authenticated desktop request streamed successfully and unloaded.

## Valinor isolation

Pinned `chaples55/valinor-llm` at `0e805f569ed6710ea262a0965511c02abe82c3d6`, source archive SHA-256 `073f6b63a45f535d5eca478f5ade62039cec68f135af977c85704edef3c17947`. The HIP build targets gfx1201 only. `final_workstation.py` runs one model at a time with 32K capacity and monitors total board use, available RAM, temperature and elapsed time. The trial requests no expert skipping and sets the cache reserve to 1,536 MiB explicitly. Only GGUF trials launched by `hip/bin/llama-server` count as direct Valinor results. Caldera STQ and EXL3 tests use their own engines.

## Initial screen

[Measurements](../evidence/valinor-initial.json) use a greeting, two 1,024-token Adventure replies and an arithmetic check. All completed launches returned 112. This is one launch per configuration; no promotion follows from this screen alone.

| Model | Existing HIP | Valinor auto without draft | Notes |
|---|---:|---:|---|
| Cascade-3 IQ4_XS | 49.94 | 75.75 | 2,347 expert slots, 95% cumulative hit rate after the second reply |
| Gemma 4 Q4_0 | — | 26.76 | Empty expert pool; 3,458 MiB peak board use |
| Qwen3.8 IQ2_XS | — | 42.70 | 7,685 expert slots; draft disabled |
| Inkling IQ3_XXS | — | — | Loader rejected `inkling2_loop` |

Valinor reported that locking the expert allocation was refused. Host limits were unchanged. The Cascade DFlash2 checkpoint came from `leventct/Nemotron-Labs-Cascade-3-30B-A3B-DFlash2` at `1f5c1ff56801b2048ac8dbaecb8d7981dc857400`; conversion used the installed target vocabulary and Valinor's BF16 converter. The local draft SHA-256 is `13b2719065e1fa7f8b2db286baeb29186bc4747a171b8dfa32655aab5bfc43b8`.

## Matched-order follow-up

[Five comparisons](../evidence/valinor-pairs.json) alternated A/B/B/A. Each launch warmed up with the coding workload, timed three 1,024-token responses and answered 14 × 8 correctly. Rates pool equal-length responses by decode time, including reasoning. The input was short; 32K is allocated capacity. No generated code was executed.

| Engine and model | A (tok/s) | B (tok/s) | Interpretation |
|---|---:|---:|---|
| Cascade-3 | Valinor DFlash2-7 122.42 | llama.cpp HIP 52.55 | +132.96% for A. Valinor logged a 1,068 MiB Q8_0 head/block drafter. Board peak 15,809 MiB, only 41 MiB below the guard. |
| Caldera Qwen4 | Width 8 172.64 | Width 7 172.59 | Keep 8. Both use the 115% selection threshold. |
| SaloQT Inkling | Minimum 0.65 182.88 | Minimum 0.70 166.54 | +9.81% for A. Reproduces the earlier greedy result. |
| EXL3 Glimmer | Depth 15 103.30 | Adaptive 94.35 | Idle VRAM differed by over 128 MiB. Keep depth 15. |
| EXL3 Mistral | Split 352 83.27 | Split 368 83.26 | Idle VRAM differed by over 128 MiB. No consistent winner. |

Only the Cascade comparison used two different engines. The other four tested settings on the installed native engines. The EXL3 and Basalt formats cannot be loaded directly by this Valinor build.

[Direct MTP screen](../evidence/valinor-mtp.json): Gemma with auto placement off, Q8 KV and MTP-4 reached 160.62 tok/s over two replies, with a 15,365 MiB peak. The separate no-draft launch with auto placement off failed during startup; no rate or cause inferred. Qwen3.8's target loaded, but Valinor rejected the `qwen4exp-mtp` draft architecture. Keep Strata for Qwen3.8 and Mofumofu for standalone Gemma. See [backend choices](BACKEND-CHOICES.md).

## Cascade-3 reduced-memory draft

[Final evidence](../evidence/valinor-cascade.json): `val-small` sets `LLAMA_DFLASH_WEIGHT_Q4=1` and `LLAMA_DFLASH_HEAD_Q4=1`. All four Valinor logs confirm a 647 MiB Q4_0 head/block drafter, 421 MiB smaller than Q8. The IQ4_XS target was unchanged.

- Native / Valinor / Valinor / native: 48.89 / 149.82 / 118.20 / 54.84 tok/s. Pooled 51.69 → 132.14 (+155.62%). Both directions improved, though the two Valinor launches differed substantially. Q8 and Q4 were tested separately against native; the draft formats have no direct paired comparison.
- Both engines passed Python tracing, rotation expression syntax-tree equivalence, ordering, arithmetic and exact three-code recall at 29,172 input tokens. This narrow check does not establish general code quality. No vision claim.
- Sixteen varied 1,024-token replies in 120.89 seconds: 137.32 decode tok/s, 90 °C maximum, 15,793 MiB board peak. The separate recall suite peaked at 15,799 MiB, leaving just 51 MiB to the guard. Use only as a guarded 32K experiment; no default or longer context change.
