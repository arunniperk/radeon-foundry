# Radeon Foundry Core · 0.5 development

The service owns engine processes, GPU locking, continuous safety limits, model configuration and idle unloading. Work from the extracted source root in a permanent directory without spaces. Use a normal Linux account with a working AMD driver, Rust, Node.js with npm, Python and the [engine prerequisites](../docs/DOWNLOADS-05.md). The source ZIP contains no compiled desktop apps or weights.

```sh
set -e
cargo build --locked --manifest-path rf-core/Cargo.toml
cargo build --locked --manifest-path control-center/Cargo.toml
(
    cd design-lab
    npm ci
    node_modules/.bin/electron --version
    bash make.sh
)
bash desktop05.sh
```

The last command adds one Radeon Foundry entry to the user application menu. The two Rust layouts share a binary. For Rust alone, skip the parenthesized block and menu installation and launch with `bash core05.sh rust2`. First builds can download dependencies. For a populated build cache use Cargo's `--offline` flag.

```sh
# Optional foreground service for debugging. Stop it with Ctrl+C.
bash core05.sh serve
# In another terminal, use any of these:
bash core05.sh cli core-status
bash core05.sh rust
bash core05.sh rust2
bash core05.sh lab
```

Both desktop launch commands start the shared service if needed. The wrapper sets `RF_CORE_STAGE=1` for port 11440 and creates an independent private key under `~/.local/share/rf-core/service`. Closing a window leaves the service available for background setup and the other client. The regular desktop service on port 11438 is unchanged. Both services share a GPU lock. Unload the active engine before switching services. See [first-run setup and model downloads](../docs/DOWNLOADS-05.md).

Safe routing is the default. Set `RF_CORE_POLICY=auto RF_CORE_WORKLOAD=greedy-speed` on the **service** for qualified 32K greedy trials. Leave the workload unset for chat. `RF_CORE_POLICY=experimental` requests the isolated Cascade adapter at 32K; missing artifacts or failed admission preserve the native plan. An optional `RF_CORE_NVME` mount selects a verified Qwen4 weight replica. No conversation data is written to that drive.

The optional [32K coding profiles](../docs/TEMPEST05.md) require separately prepared local files. RF HIP Direct is text-only and turns thinking off by default. RF HIP Rapid uses a private allocation and low reasoning. Models without a compatible profile keep their normal route. The automatic desktop temperature is zero in coding mode. A manual slider change overrides it until you reset chat settings.

CLI examples below use `rf-core` directly. For staging, replace it with `bash core05.sh cli`.

```sh
rf-core validate
rf-core capabilities
rf-core capabilities nemotron-cascade-3-30b
rf-core engines
rf-core list
rf-core plan nemotron-cascade-3-30b
rf-core status
rf-core core-status
rf-core load nemotron-cascade-3-30b
echo 'What is 14 times 8? Reply with just the number.' | rf-core ask nemotron-cascade-3-30b
```

`validate` checks the embedded inventories offline: all 13 engine keys, public IDs, labels, credits, source and artifact paths, and the seven approved model, backend, dependency and format combinations. `capabilities [MODEL]` reports the v1 desktop contracts, including the serving engine, draft method, chat and streaming support, nominal context windows and reserved tokens. `plan` and `list` include the same contracts alongside local file checks. The windows are configuration choices; actual capacity depends on hardware and service policy.

`core-status` uses authenticated `GET /core/v1/status` on loopback without sampling hardware. It prints `version`, `active`, `route`, `reason`, `window` (Ki tokens) and `policy`. Idle means `active: null`, `route: "idle"`, `window: 0`. `status` includes the snapshot under `core` alongside desktop and hardware data. The shared client reads `~/.local/share/rf-launcher/key`; the service must use the same bearer key.

`load` and `ask` reuse the requested active model. On an idle v1 service they submit a single `POST /load` with `{"model":"nemotron-cascade-3-30b","window":32,"idle_only":true}` for a saved 32K Cascade context. The client derives the window from `/status` in tokens, accounting for 256 reserved tokens on both EXL3 routes above 32K. It refuses conflicting snapshots, a different active model or an unsupported capacity, checks the resulting model and window, and never retries a rejected load without the guard. Use the desktop Unload action to switch models.

On legacy services (Core endpoint returns 404/405), `status` shows `core: null`. Start the model in Control Center first: legacy services lack atomic idle-only loading. `load` can verify the active session and `ask` can use it. Authentication, transport and malformed response errors stop the operation.

`ask` reads up to 64 KiB of UTF-8 from stdin, streams visible content and limits generation to 1,024 tokens including reasoning. Chat requires the requested model to be active.

The manifests are embedded at build time. Engine paths resolve under `~/RadeonFoundry`; models live in the sibling `~/Models` directory. With `RF_ROOT=/data/RadeonFoundry`, the corresponding model directory is `/data/Models`. Presence checks cover selected artifacts and target files only. They do not verify checksums, all dependencies or performance. The plan describes the expected desktop route; actual launch settings belong to the installed service. The planner preserves its saved contexts and rejects capacities below 32,768. It never substitutes a different quantization or enables experimental engines automatically.

Cold launch requires the workstation GPU at 0000:0d:00.0, valid sensor values, at least 1,536 MiB free VRAM and 2,048 MiB available RAM. The service may impose stronger limits. This is a workstation-specific guard, not a general hardware qualification.

Build from this directory with `cargo build --locked --offline` after dependencies are cached. `cargo test --locked --offline` skips the explicitly ignored live desktop test. The loopback transport is shared with `../control-center/src/service.rs`; keep the repository layout intact. See [provenance and licensing](PROVENANCE.md) before packaging. No upstream engines or weights are bundled.

Offline tests cover manifest rejection, context conversion, status consistency, load guards, sensor boundaries and stream parsing. They do not measure performance or verify a running service.
