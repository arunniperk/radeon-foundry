# Radeon Foundry v0.1

- Compare two settings on any of the six HIP profiles with `tune.py`. Four trials alternate the starting order. The tool prints a launch command and leaves your defaults unchanged.
- For Glimmer long documents, `GLIMMER_SPEC=64:15:1024:q6 ./run.sh glimmer` cut mean response time from 38.42 to 33.45 seconds on a 60,584-token synthetic recall test. Peak board memory increased by 580 MiB.
- Stage checksum-verified Qwen4 and Compact model copies on a separate mounted SSD. Use `storage_probe.py` for read-only comparisons. The dedicated Gen3 drive matched the system Gen4 drive within 1% on average Qwen4 decode in the reference test.
- Limit Compact's pinned expert memory with `NCX_PIN_GIB`. On the reference machine, 28 GiB saved 2.48 GiB of pinned memory at a cost of about 1% in decode speed. Automatic allocation remains the default.
- Restore the Strata source link on resumed setup, allow VRAM to drain between tuning trials, and report failed standalone benchmarks through their exit status.

The six default decode profiles remain unchanged. See [TUNING.md](TUNING.md) for paired results and [README.md](README.md) for hardware, setup, and test limitations.
