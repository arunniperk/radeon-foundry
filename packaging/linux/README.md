# Building the Linux packages

Build from the checkout root on Linux x86-64. Use a normal user, a clean Git tree, Rust with Cargo, Node/npm, desktop-file-utils, GCC, binutils, git, dpkg-deb, tar, gzip, zstd and squashfs-tools. The package script copies only tracked service/runtime files and the two release clients. Only `build/linux` is used for packaging output. Keep tools outside the checkout.

Reference inputs for 0.5 RC1 (match SHA-256 before use):

| Input | SHA-256 |
|---|---|
| [nFPM 2.49.2 Linux x86-64 archive](https://github.com/goreleaser/nfpm/releases/download/v2.49.2/nfpm_2.49.2_Linux_x86_64.tar.gz) | `494554fc9105c0bcea5c5e8e6cb9b4ac155ff5b22f27501c9e9e8d8803ca1c15` |
| [AppImage type 2 runtime, asset 657374641](https://api.github.com/repos/AppImage/type2-runtime/releases/assets/657374641) | `617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46` |
| [Ubuntu 22.04 link libraries](https://archive.ubuntu.com/ubuntu/pool/main/g/glibc/libc6_2.35-0ubuntu3_amd64.deb) | `ea9a27e0ebdd0cfc9c750d94f8074f3a35d1f97dcc77ae04c370fb498a6b6db2` |

Place the extracted `nfpm` executable, the runtime named `runtime` and the Debian package named `libc.deb` in `$RF_PKG_TOOLS`. The older glibc files below are for linking only. Never install them on the host or ship them in the app.

```bash
set -eu
export RF_PKG_TOOLS="$PWD/../pkgtools"
mkdir -p "$RF_PKG_TOOLS/compat"
dpkg-deb -x "$RF_PKG_TOOLS/libc.deb" "$RF_PKG_TOOLS/jammy"
for m in c m; do
  ln -sfn "$RF_PKG_TOOLS/jammy/lib/x86_64-linux-gnu/lib$m.so.6" "$RF_PKG_TOOLS/compat/lib$m.so"
done
cargo build --locked --release --manifest-path rf-core/Cargo.toml
cargo rustc --locked --release --manifest-path control-center/Cargo.toml -- -L native="$RF_PKG_TOOLS/compat"
(
  cd design-lab
  npm ci
  bash make.sh
)
bash packaging/linux/build.sh
(cd build/linux/packages && sha256sum -c SHA256SUMS)
```

## Validation

`bash packaging/linux/test.sh FORMAT` accepts `deb`, `rpm`, `arch`, `appimage`, `run` or `tar`. Use a graphical host with working AMD enumeration, unprivileged user/network/PID namespaces, desktop-file-utils, FUSE and iproute2. Native manager tests use empty roots and deliberately omit dependency resolution inside those roots. For RPM and Arch, provide extracted `rpm` and `pacman` tools and libraries under `$RF_PKG_TOOLS/tools/usr` in Debian multiarch layout. The Arch test's unsigned-package policy lives only in its temporary root.

The test starts a separate network namespace and temporary home. It checks the CLI, first launch, three window captures, service credentials, catalog and removal. Test output stays in `build/linux/check-*`. This does not replace testing each distribution's dependency solver, driver stack, sandbox policy, or model installation from a fresh online system. See [installation instructions](../../docs/LINUX-INSTALLERS.md).
