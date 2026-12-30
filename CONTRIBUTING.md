# Share a Radeon benchmark

For the lightweight **512-token compatibility** protocol on a checkout containing `community-test.sh`, follow [the community guide](docs/COMMUNITY_TEST.md#review-a-report) and use the [reference template](.github/ISSUE_TEMPLATE/reference.md). The desktop procedure below uses a separate 1,024-token workload.

Use the current `main` branch for the exporter, added after the v0.2 ZIP. For the [community leaderboard](docs/LEADERBOARD.md), repeat the test across at least three separate launches and report each result.

Start with one installed profile. Close other inference servers and record the desktop workload. From the project root, preview the test first:

```bash
tools/native-python/bin/python runtime/regression.py qwen4
tools/native-python/bin/python runtime/regression.py qwen4 --run
```

Use the directory printed by the runner. Substitute its actual name below:

```bash
python3 runtime/community_report.py logs/regression-TIMESTAMP/results.json
```

The command prints Markdown locally. Only known profile names, a fixed failure label and selected numeric measurements can appear. Peak memory covers the board, including the desktop. Average board power covers the whole trial, including loading and shutdown. A dash means unavailable. Decode speed measures the capped coding run and can include reasoning. It does not measure answer quality.

Review the table and [open a benchmark report](https://github.com/arunniperk/radeon-foundry/issues/new?template=benchmark.md). Add your hardware, versions, profile settings and overrides manually. Keep raw results and identity files private. Reports are self-reported; this tool does not authenticate measurements or upload data.

For a speed comparison, keep the workload and placement fixed. Run control, candidate, candidate, control and include all four measurements. Separate prompt processing from decode and single-request speed from combined throughput. To propose a code change, include the test command, rollback instructions and `python3 -m unittest discover` result. Leave engine binaries, datasets, weights and local logs out of commits.
