# Independent board review

First requests: RX 9070 and RX 9060 XT 16 GB. Collect each card separately. This checklist is for a local checkout containing the community tools. No new GPU is enabled for production by this procedure.

1. Use a normal Linux account and a trusted full llama.cpp build for the physical board. Record engine revision, build target and driver. Do not spoof a GFX version. Start with `./community-test.sh hardware`. Stop on missing or ambiguous devices. Never share raw inventory or logs.
2. Follow [the test guide](COMMUNITY_TEST.md) with `./community-test.sh standard --server /absolute/path/to/llama-server`. The standard tier performs three independent HIP launches. Confirm the expected PCI device locally, 29/29 layers, 4096 context, Flash Attention off, microbatch 512, three exact arithmetic replies and three 512-token generations. Record crashes and failures even when a later retry passes.
3. As a separate diagnostic, run `./community-test.sh stability --offline --server /absolute/path/to/llama-server --minutes 15`. Monitor the board. Stop if the desktop becomes unresponsive or temperatures approach the documented guards. For mobile tests connect AC, add `--mobile`, and report cooling mode, power budget and observed temperatures. A trusted Vulkan server can be screened with `--vulkan-server`; keep Vulkan data separate from fixed HIP results.
4. Validate the reviewed JSON with `python3 -B validate_report.py REPORT.json`. Compare fingerprints and metadata with previous submissions. Use the [consent checklist](.github/ISSUE_TEMPLATE/reference.md). Do not publish personal information or raw logs.
5. Reviewers: record the report link, hardware variant, engine, protocol, pass/fail, limitations and rollback. Keep unreviewed boards untested. A passing lightweight reference test covers only that combination. Require a separate guarded test for each production model before enabling it.

**Rollback:** interrupt the runner with Ctrl+C, confirm the local test server has exited and resume the previous working checkout. No power, driver or display changes are needed. Leave unsupported devices disabled. Do not delete existing weights.
