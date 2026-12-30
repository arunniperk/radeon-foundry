# Design Lab · React desktop app

At 32K, workstations with [coding profiles](../docs/TEMPEST05.md) enabled offer **Standard** and **Direct code** (Qwen4) or **Rapid code** (Muse) below the context selector. Unload before switching. Each model keeps its own choice for this window. Generation shows the active route, including fallback to Standard. Rapid is experimental.

In v0.5 development, build using `bash make.sh` here and run `bash core05.sh lab` from the repository root. This uses the shared port 11440 service and [first-run downloads](../docs/DOWNLOADS-05.md). The separate installer below targets the older desktop service.

Run `npm ci`, `node_modules/.bin/electron --version` (fetches the pinned Linux runtime on first use), then `bash install-desktop.sh`. Open **Radeon Foundry Design Lab · React** from the applications menu or desktop. It is a packaged Electron process with a native window and a separate launcher from the Rust app. It requires the local workstation's `rf-models` service at 127.0.0.1:11438. The main process reads the per-user launcher key; only model operations and metrics cross the sandbox boundary. No additional HTTP listener is started.

Choose a model and context, load it, and send a message. Use Unload before switching. Stop cancels the response stream. Ctrl+N keeps the previous chat in History (Ctrl+H), with search, folders and pins. Closing or reloading the window discards local transcripts, attachments and drafts. Ctrl+O attaches up to eight UTF-8 files totaling 64 KiB. Sending includes their contents in the conversation. Review files for secrets first. Ctrl+E toggles the split editor; Ctrl+Enter copies editor text to the prompt. Settings offers Precise, Balanced and Explore plus optional Top P. The Activity view shows service-wide request statistics. Sensors target the RX 9070 XT at PCI 0d:00.0.

Generation shows the current engine, policy and routing reason when Core v1 is available. Loads request `idle_only` on v1. Older services use a monitor check before loading, which cannot prevent a simultaneous load from another client. Run `node --test *.test.cjs` for offline transport and IPC tests. The preload bridge and main-process handlers use a simulated Electron shell and a disposable loopback HTTP server. No desktop, real key, GPU, npm dependencies or running service is required.

## Archived simulation for development

To rebuild offline, use Bash, Node.js and Python 3. From this directory, run `bash make.sh` if `node_modules` is already populated for this platform. For a clean build, npm must have the locked packages cached locally, including the platform-specific esbuild binary:

```sh
npm ci --offline --no-audit --no-fund
bash make.sh
```

The clean install replaces `node_modules`. Preserve a working installation if the cache is incomplete. The build regenerates `out.js`, `out.css` and `index.html`.

In Hardware or Engine, select **Virtualize KV**. Try 256K, Q8, 8K GPU working set, then a 1 GiB host budget. Check both guard warnings. The host history is a conservative full-copy estimate at the selected precision. The GPU estimate uses a maximum of the working budget plus 512 generation tokens per slot, bounded by context. The real runtime may keep sliding attention local, use different host formats or enforce different pool minima. The included models and telemetry illustrate UI behavior only.
