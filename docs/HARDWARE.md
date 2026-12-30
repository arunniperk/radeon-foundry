# GPU detection and validation

Run these diagnostics as a normal user on Linux. They do not install packages, change drivers, switch desktop rendering or run a model.

```sh
./detect-amd.sh                       # standalone Bash; lspci optional
python3 runtime/gpu_inventory.py              # detailed local JSON
python3 runtime/compatibility.py --report     # hardware summary suitable for review
python3 runtime/compatibility.py --catalogue  # 43 planning rows
python3 runtime/compatibility.py              # suggested settings for seven profiles
python3 runtime/compatibility.py gemma --backend hip
```

## Recognized targets

| Family | Exact targets | Examples (shared targets cannot identify a SKU) |
|---|---|---|
| GCN / Vega | gfx802, gfx803, gfx805, gfx900, gfx906, gfx90c | R9 285/380, RX 400/500, Vega, Radeon VII, Renoir |
| CDNA 1–4 | gfx908, gfx90a, gfx942, gfx950 respectively | MI100, MI200, MI300, MI350 families |
| CDNA 5 (provisional) | gfx1250 | Compute target; classification provisional |
| RDNA 1 | gfx1010, gfx1011, gfx1012 | RX 5700 and RX 5500 XT |
| RDNA 2 | gfx1030 through gfx1036 | RX 6000, Steam Deck, integrated GPUs |
| RDNA 3 | gfx1100 through gfx1103 | RX 7000, Radeon PRO W7000, Phoenix |
| RDNA 3.5 | gfx1150 through gfx1153 | Strix Point and Strix Halo |
| RDNA 4 | gfx1200, gfx1201 | RX 9060 and RX 9070 families |

The [Linux KFD mapping](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/amd/amdkfd/kfd_device.c) translates GC IP 12.1.0 to `gfx_target_version=120500`. Decode the final two decimal pairs as hexadecimal digits: `120500` becomes `gfx1250`, `90010` becomes `gfx90a`, and `90012` becomes `gfx90c`. See [LLVM AMDGPU targets](https://llvm.org/docs/AMDGPUUsage.html). Unknown targets stay unclassified. The 31 identifiers above describe detection only.

KFD joins on `drm_render_minor`, so two boards can share a device ID. An enabled connector shows display output; it cannot establish which process renders the desktop. Free VRAM is total minus used at sampling time. On integrated GPUs these counters may reflect shared memory. Suspended devices skip VRAM and PCI name reads. Use the `--report` summary for community submissions; it omits the bus address, serial, file paths and current memory usage. Review before sharing. No telemetry is sent.

## Launch limits

The [candidate list](../runtime/candidates.tsv) follows the working roadmap: 29 desktop and 14 mobile configurations, including separate memory variants. See the [GPU database](https://www.techpowerup.com/gpu-specs/) and Linux `amdgpu.ids`. The RX 6800 3456SP and RX 7700 entries remain provisional. RX 9060 XT LP includes an external graphics product. This is a test queue, not an exhaustive retail catalogue. Check actual target and memory on each machine.

Only the **RX 9070 XT, 7550:c0, gfx1201, amdgpu** has local runtime evidence. The launcher requires exactly one matching board. The RX 9070 and GRE can share PCI ID 7550. Other revisions, missing KFD data and unvalidated targets cannot select the reference launch. The installer still uses the gfx120X package channel. `--backend auto` and `hip` select the existing profile; `vulkan` fails with no launch command. There is no validated Vulkan build in this branch. Suggested commands assume installed weights and binaries and a clean environment. The planner never executes them. Return to the existing v0.2 checkout for the original behavior.

The planner uses [desktop regression settings](PLAN.md) and conservative estimates of 15,000 MiB free VRAM and 16 GiB available RAM (40 GiB for Compact and 48 GiB for Qwen3.8). These are screening thresholds. They cannot guarantee fit. Board peaks already include the desktop; avoid counting it twice. Compact and Bolt have especially little margin. Test one model at a time with `python3 runtime/regression.py MODEL --run` and review the board peak. The benchmark guard is a post-run check, not a hard VRAM limit.

`python3 runtime/compatibility.py --mobile --budget-watts 65` checks external power and a board-power snapshot against an example user budget. It returns status 2 because there are no verified mobile launch profiles. Missing telemetry requires review. No power limits are changed. Report sustained power, temperature, cooling mode and AC state alongside three launches on real hardware before qualifying mobile settings.

## Compile and storage checks

`python3 runtime/check_targets.py /path/to/trusted/installation` reuses the installed Ninja recipe for the stock llama.cpp HIP `mmvq.cu` object, redirecting outputs into a temporary directory. Only use trusted builds. Local compilation succeeded on gfx1030/31/32/34, gfx1100/01/02 and gfx1200/01. No alternate engine was linked or executed. Each architecture still needs matching runtime libraries, a full engine build and board tests. The gfx1034 check is additional compiler coverage.

For Compact or standard Qwen4, provide two existing copies of the same pinned pack on separate filesystems. The installation root contains `models/`. No files are staged. Both SHA-256 checks read the full weights before the timed direct reads.

```sh
python3 runtime/compatibility.py compact --installation /path/to/installation --probe /path/to/mounted/ssd
```

One reader tests 64 KiB random and 1 MiB sequential reads in local/staged/staged/local order. A staged inference trial is suggested only if all four comparisons gain over 5% with no p95 latency increase. Separate filesystems may share a physical device. Storage results cannot predict decode rates. The Compact trial on the reference system measured 451.9/446.7 vs 276.4/276.0 MiB/s random and 1986.0/2775.0 vs 1715.1/1720.1 MiB/s sequential (system Gen4 vs dedicated Gen3). Keep the system drive for this profile.
