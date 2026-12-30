# Radeon community leaderboard

[Submit a benchmark](https://github.com/arunniperk/radeon-foundry/issues/new?template=benchmark.md) · [Run the test](../CONTRIBUTING.md) · [Browse reports](https://github.com/arunniperk/radeon-foundry/issues?q=is%3Aissue%20%22%5BBenchmark%5D%22) · [Discuss results](https://github.com/arunniperk/radeon-foundry/discussions)

## Community results

### Lightweight compatibility evidence (separate, unranked)

Use the [reference review procedure](COMMUNITY_TEST.md#review-a-report). For each hardware and protocol combination, record **Maintainer**, **Community reviewed** or **Independently reproduced** with the source. Require matching engine, model, placement and at least three independent fixed launches for reproduction. Quick runs, failed checks and adaptive results are diagnostics only. Check duplicate measurement fingerprints and consent before listing a submission. A single report cannot establish support for unrelated profiles.

| GPU | Scope | Evidence | Status |
|---|---|---|---|
| RX 9070 XT | Three lightweight HIP models | [Published reference data](../evidence/reference/README.md) | Maintainer |

### Desktop coding scores

No independent results have been reviewed yet. The first qualifying entry starts a ranking for its profile and configuration. Each row will link to its public report. Maintainers update this page manually after review.

| Profile and settings | Rank | GPU | Median decode tok/s | Peak board MiB | Runs | Report |
|---|---:|---|---:|---:|---:|---|
| Awaiting first submission | — | — | — | — | — | — |

### How to qualify

1. Use the [regression runner and local report exporter](../CONTRIBUTING.md) on `main`. Run at least three separate launches with the same settings. Retain the standard coding prompt, one request at a time and 1,024 generated tokens. All required checks must pass. Include unsuccessful attempts separately.
2. Submit each measured rate, peak board memory, GPU, RAM, CPU, software versions, model, quantization, engine, context, draft, cache, placement, sampling and desktop load. Identify warm or cold starts. Share the reviewed Markdown tables, never private logs.
3. Maintainers group reports by matching workload, model, quantization, engine build and settings. Within a group, rank by median decode tokens/s, highest first. Use the largest observed board peak. Equal medians share rank. Keep one current entry per contributor and hardware configuration per group.

Review checks completeness and arithmetic. Results remain self-reported unless independently reproduced. Single runs, modified prompts, power comparisons and multi-user throughput are welcome in Discussions but do not enter these rankings.

## Maintainer reference: RX 9070 XT, 16 GB

These are **unranked single runs** from the [v0.2 desktop checks](PLAN.md#desktop-stability-checks) on Linux with a Ryzen 7 5800X and 64 GB RAM. The [tuned comparisons](../README.md#decode-tokens-per-second-original-through-v02) use separate runs. Reasoning counts toward decode; prompt processing is excluded. Peak memory includes the desktop. Mean board power includes launch and cleanup.

| Profile | Desktop setting | Decode tok/s | Peak board MiB | Mean W |
|---|---|---:|---:|---:|
| Qwen4 STQ | 1,792 MiB reserve | 148.9 | 15,490 | 123.38 |
| Qwen3.8 | 2,304 MiB reserve | 73.8 | 15,359 | 119.80 |
| Compact | 2,304 MiB reserve | 62.1 | 15,801 | 115.54 |
| Inkling | 32K greedy DSpark-5 | 164.8 | 14,987 | 123.58 |
| Gemma | 2,304 MiB reserve, microbatch 128 | 110.35 | 15,716 | 93.13 |
| Glimmer | 64K Q6 DFlash2-15 | 97.0 | 15,496 | 135.67 |
| Bolt REAP50 | LiLiCorr-4, first 8 layers’ experts on CPU | 62.27 | 15,815 | 119.26 |
