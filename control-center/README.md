# Radeon Foundry Control Center · Rust prototype

Private v0.4 Linux desktop prototype. Offline builds require an installed Rust toolchain, a native linker and the dependencies from `Cargo.lock` in the local Cargo cache. From this directory:

```sh
cargo build --frozen
cargo test --frozen
```

If Cargo is missing from `PATH` on this workstation, use `~/.cargo/bin/cargo` for both commands. The build and default fixture tests require no display, GPU or model service. The ignored `workstation` test loads Qwen4, checks a streaming response and unloads it. Leave it skipped for offline verification.

The desktop executable is `target/debug/radeon-control-center`.

The app talks to the installed `rf-models` user service over loopback, using its per-user key. It reads the RX 9070 XT sensors at `0000:0d:00.0` and Linux memory counters. The service owns the GPU lock, model switches, automatic memory admission and idle timeout. Changing context invokes the installed `sync-context.py` to keep OpenCode in sync. This prototype requires that service and its existing model files. It does not install models or replace the inference engines.

- **Models:** select one of seven local models and choose 32K, 64K, 128K or 256K. Loading may release the previous engine. Directory presence is a preliminary check; actual weights are checked at launch.
- **Chat:** Ctrl+N starts a conversation, Ctrl+Enter sends. Insert UTF-8 text up to 128 KiB. The resizable pane extracts fenced code for copying or saving to a new file. No code is executed. Chat history and generation preferences last for this process only.
- **Performance and Activity:** the quick benchmark measures output tokens per wall second, including prompt processing. It is separate from the 1,024-token decode tests. The graph retains up to 90 samples. Rates without engine counters are labeled.
- **Connections:** laptop service access requires confirmation. Stopping the desktop app does not stop laptop access; disable it explicitly. See `../CONTROL-CENTER.md` for TLS setup.
- **Settings:** adjust temperature, reply limit and system instructions. The 15-minute unload and thermal and VRAM limits stay under service control.

For local screenshot checks set `RF_PREVIEW` to a page title. The app writes a PPM under `~/RadeonFoundry/build` and exits. Optional `RF_CAPTURE` imports a local `[question, answer, monitor]` fixture only in the Chat preview. Treat saved previews as private.

**KV memory** reads VRAM, GTT and host memory separately. Its budget selector only affects the isolated Profile B Gemma test, never a running chat. Unload active models before running it. The color bands represent a token allocation plan, not measured byte counts. The separate [Design Lab](../design-lab/README.md) runs offline with mock data.

Run `python3 -B ../octa_report.py` from this directory after collecting Profile B trials, then choose **Performance → Refresh results**. The report uses `Profiles/B/octa-screen.json`, excludes interrupted runs and exports no replies. See [Qwen4 screening](../PROFILE-B.md) for the scoring method.
