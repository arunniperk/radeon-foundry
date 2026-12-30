# Profile A · 32K baseline and decisions

Local RX 9070 XT, 32,768 usable tokens. Retain existing desktop fallbacks for all seven models. The historical experimental baselines below are thresholds, not a claim about current desktop rates. A candidate must exceed both its historical threshold and the paired control by at least 5%, with stable controls, before further validation.

| Model | Experimental tok/s | Decision from the original screens |
|---|---:|---|
| Mistral 5 Nano | 82.10 | 85.44 with split 344, +4.1%; below threshold. |
| Qwen3.8 Flash Next | 82.77 | 1,536 MiB reserve tripped the guard; 2,304 MiB was slower. |
| Nemotron Bolt | 83.13 | Depth 3 retest 79.51. |
| Muse Glimmer | 95.34 | Dynamic 41.86 once; five other launches excluded on idle VRAM. No reliable gain. |
| Inkling 2 Mini | 168.84 | Greedy 155.71 and 171.34. |
| Qwen4 STQ | 174.07 | Keep the original Caldera pack and drafter. |
| Gemma 4 | 223.67 | Standalone ranked prototype only. Separate server tests did not qualify. |

## Qwen4 confirmation

Six launches total, two per drafter, at 32K with a 2,304 MiB reserve. All 84 benchmark checks passed. The earlier 2,048 MiB series stopped at 15,851 MiB and is excluded. Values are pooled by decode time for equal-length generations.

| Drafter | Adventure tok/s | SQLite tok/s | Combined tok/s | Peak board MiB |
|---|---:|---:|---:|---:|
| Caldera stock | 155.51 | 178.10 | 166.04 | 15,332 |
| Universal Stage 1 | 163.24 | 172.21 | 167.60 | 15,174 |
| Universal Stage 2 | 154.74 | 178.48 | 165.76 | 15,267 |

Stage 1 gained 4.97% on Adventure versus its paired control but lost speed on SQLite. Neither stage cleared the frozen Adventure target of 182.77 tok/s. Keep Caldera STQ. No change to expert costs or PLE placement.

The separate stock quality probe passed exact 29,180-token retrieval, arithmetic and Chrome image identification. Ordering was correct with extra text; the trace used fenced output. A list rotation expression had an indexing error. The strict scorer accepted three of six responses. Throughput checks cannot certify generated code.

[Desktop screening protocol](ROADMAP32.md) · [Qwen3.8 repeat data](../evidence/rx9070xt/README.md) · [Release chart](../README.md#profile-a-at-32k)
