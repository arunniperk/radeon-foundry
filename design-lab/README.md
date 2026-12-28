# Design Lab · React desktop app

Run `npm ci`, `node_modules/.bin/electron --version` (fetches the pinned Linux runtime on first use), then `bash install-desktop.sh`. Open **Radeon Foundry Design Lab · React** from the applications menu or desktop. It is a packaged Electron process with a native window and a separate launcher from the Rust app. It requires the local workstation's `rf-models` service at 127.0.0.1:11438. The main process reads the per-user launcher key; only model operations and metrics cross the sandbox boundary. No additional HTTP listener is started.

Choose a model and context, load it, and send a message. A load can replace the active model for other clients. Context settings persist in the service. Stop cancels the app's response stream. New chat clears the selected conversation; closing the window discards all local transcripts. Use Unload to release the shared model. The Activity view shows service-wide request statistics. Sensors target this workstation's RX 9070 XT at PCI 0d:00.0.

## Archived simulation for development

To rebuild offline, use Bash, Node.js and Python 3. From this directory, run `bash make.sh` if `node_modules` is already populated for this platform. For a clean build, npm must have the locked packages cached locally, including the platform-specific esbuild binary:

```sh
npm ci --offline --no-audit --no-fund
bash make.sh
```

The clean install replaces `node_modules`. Preserve a working installation if the cache is incomplete. The build regenerates `out.js`, `out.css` and `index.html`.

In Hardware or Engine, select **Virtualize KV**. Try 256K, Q8, 8K GPU working set, then a 1 GiB host budget. Check both guard warnings. The host history is a conservative full-copy estimate at the selected precision. The GPU estimate uses a maximum of the working budget plus 512 generation tokens per slot, bounded by context. The real runtime may keep sliding attention local, use different host formats or enforce different pool minima. The included models and telemetry illustrate UI behavior only.
