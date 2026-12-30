# Nemotron 3.5 Bolt: local REAP50 profile

Use this optional profile with the three files listed in `bolt.sha256`. The 16 GB REAP50 IQ2_XXS target contains 40.94 billion stored tensor elements. The 74B designation describes the parent model. The two files labelled 24GB are the LiLiCorr draft and the vision projector. The launcher uses the same HIP `llama-server` build as Gemma. There is no Bolt download step, and the six-model setup and regression stay unchanged.

If the desktop memory guard stops Bolt, try `BOLT_CPU_MOE=8 ./run.sh bolt` after setting `BOLT_DIR`. This increases the number of initial layers whose experts run on the CPU from four to eight. Twelve is also supported as a fallback. More CPU work may reduce throughput. Unset `BOLT_CPU_MOE` to restore the default.

From the repository root, with the existing HIP build installed:

```bash
export BOLT_DIR=/absolute/path/to/your/local/gguf/directory
manifest=$PWD/bolt.sha256
(cd "$BOLT_DIR" && sha256sum -c "$manifest")
./run.sh bolt
```

The hashes identify the local evaluation files. They do not establish upstream provenance. The server listens on `127.0.0.1:8081` without authentication; stop it with Ctrl+C before running another command. `BOLT_DIR` defaults to `models/bolt`.

```bash
BOLT_DEPTH=0 ./run.sh bolt           # target only
BOLT_VISION=1 ./run.sh bolt          # process images on the CPU
python3 runtime/regression.py bolt --run     # five short checks and capped generation
python3 runtime/tune.py bolt --screen --run  # LiLiCorr depths 4 and 2
```

The launcher requests one 8K slot, microbatch 128, Q8_0 KV and CPU expert placement for the first four layers. It checks total board VRAM approximately every 100 ms and stops the server if a sample exceeds 15,850 MiB. Desktop use counts toward this limit. Short spikes can fall between samples. The engine's automatic memory estimate can omit the draft during fitting; a requested reserve alone cannot guarantee desktop headroom.

## Reverse-order confirmation

RX 9070 XT, Ryzen 7 5800X. Tests ran at depths 4/2/0 then 0/2/4 with the same configuration above. Both coding prompts were capped at 1,024 generated tokens including reasoning. Rates are arithmetic means of two engine decode measurements per prompt. Peaks include the desktop.

The [release chart](../README.md#decode-tokens-per-second-original-through-v02) uses a stock 8K HIP baseline of **60.14 tok/s** (median of 60.75, 58.11 and 60.14, no draft, Flash Attention off). The controlled sweep below holds Q8 KV and four CPU expert layers fixed to isolate drafting.

| LiLiCorr depth | Adventure tok/s | SQLite tok/s | Peak MiB |
|---|---:|---:|---:|
| Off | 56.57 | 56.80 | 13,828 |
| 2 | 75.74 | 78.36 | 15,264 |
| 4 | 95.22 | 88.63 | 15,576 |

Depth 4 was fastest in both orders. All 30 short checks passed with identical visible answers per prompt. Adventure output varied. SQLite spent the entire budget on reasoning in all six runs. These capped requests measure speed only. Separate checks passed exact recall at 6,044 prompt tokens and recognized the Chrome icon with the CPU projector. The higher single-run result with three CPU expert layers is a separate screen. See [the checklist](OPTIMIZATIONS.md) for memory limits.
