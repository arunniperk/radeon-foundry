# Backend choices by model · RX 9070 XT 16 GB

These are the strongest local choices for the installed weights. Figures are selected pooled results for the 1,024-token Adventure prompt at 32K capacity, with reasoning included. The prompt does not fill the context. They are drawn from separate experiments, not a simultaneous leaderboard. Greedy profiles may produce different answers from sampled chat. No generated programs were executed.

| Installed model | Preferred engine | Profile | Decode tok/s | Deployment note |
|---|---|---|---:|---|
| Gemma 4 26B A4B QAT | Mofumofu Linux HIP port | Ranked MTP3, batch 64 | 225.64 | Standalone. Keep llama.cpp RDNA Boosts for API use. |
| Inkling 2 Mini AD-IQ3_XXS | SaloQT rdna4-amd-infer | DSpark6, greedy, min 0.65 | 182.88 | Repeated win. Keep DSpark5 for sampled chat. |
| Qwen4 35B A3B STQ | Caldera / Basalt HIP | DFlash2-8, 115% threshold, NVFP4 KV | 176.38 | Width 7 tied width 8 in the latest test. |
| Nemotron Labs Cascade-3 30B A3B IQ4_XS | Valinor HIP | DFlash2-7, Q4_0 draft head and block | 132.14 | Experimental; 137.32 sustained on varied prompts. Peak 15,799 MiB. Keep llama.cpp HIP for desktop fallback. |
| Muse Glimmer 1.5 30B EXL3 | RDNA4 ExLlamaV3 / TabbyAPI | DFlash2-15, Q4 KV | 103.30 | Unequal idle memory. Adaptive drafting showed no advantage. |
| Mistral 5 Nano 95B EXL3 2.60 bpw | RDNA4 ExLlamaV3 / TabbyAPI | CPU expert split 352, no draft | 88.84 | Unequal idle memory. Later split-352 control was 83.27. |
| Qwen3.8 Flash Next 122B IQ2_XS | Strata native HIP | MTP4, INT8 KV | 83.54 | At 0.4; 0.5 did 82.71. Keep 0.5 for repeatability. |

See [v0.4 validation](FINAL-04.md), [post-v0.4 investigation](POST-04.md), [paired measurements](../evidence/valinor-pairs.json) and [direct Valinor screen](../evidence/valinor-initial.json). Valinor requires compatible GGUFs. The installed Basalt and EXL3 packs stayed on their native engines. Valinor rejected Inkling's `inkling2_loop` architecture. KVMem is a long-context cache option, not a replacement for the model engine.
