# Radeon Foundry 0.5 RC1 · Linux desktop installers

Choose **one** format for an x86-64 desktop. The six downloads contain the same optimized Rust binaries for Control Center, Control Center v2 and the RF Core CLI, Design Lab with its Electron runtime, and the Python service. These release candidates are unsigned. Use a trusted copy of `SHA256SUMS` to check your file before installing:

```sh
sha256sum -c --ignore-missing SHA256SUMS
```

## Choose how to use this computer

Open **Radeon Foundry**. The same installation works on a desktop and a laptop. Choose once on first launch. Change modes in Settings or run `radeon-foundry connect`.

- **Local**: open Control Center and select a model in Downloads. Local setup starts only when requested. Under **Settings / Server** you can enable LAN Access on a trusted network. It starts off.
- **Remote Client**: pair with an existing desktop or launch a saved connection. This skips local service startup, engine preparation and model downloads. No separate client installer is needed. See [RF Connect](RF-CONNECT.md).

## System requirements

- A graphical Linux desktop, glibc 2.35 or later, Bash, Python 3.10+ for the service, and hardware-accelerated OpenGL. The chooser uses system Python with PyGObject and GTK 3. Pairing uses iproute2, OpenSSL, python3-qrcode, Pillow and ZBar. The portable builds use host libraries including GTK 3, NSS, X11, ALSA, GBM and libxkbcommon. Permit the normal Chromium sandbox for Design Lab. If local policy blocks it, use Control Center instead.
- Local inference was validated on an RX 9070 XT (gfx1201, AMDGPU, PCI 0000:0d:00.0) with 64 GB system memory. The reference service still checks that PCI address. Other PCI placements and GPUs need qualification. Packages do not modify GPU drivers, add permissions or move the desktop to another GPU.
- Engine provisioning separately needs Python 3.12 with pip and venv, curl, GCC/G++, make, patch and internet access. Set `PYTHON` to the absolute Python 3.12 path if needed. No model weights, ROCm distribution or private experimental binaries are bundled. The seven tested downloads total about 195 GB. Download one at a time from **Downloads**.
- Allow about 300 MiB for the installed application plus space for extraction, engines and selected models. Use a home directory without spaces. Do not launch the desktop as root.

## Native packages

Run the applicable command from the download folder. Use the system package manager for upgrades and removal.

| Distribution family | Install | Remove |
|---|---|---|
| Debian 12+, Ubuntu 22.04+, Linux Mint 21+ | `sudo apt install ./radeon-foundry-0.5.0-rc1-x86_64.deb` | `sudo apt remove radeon-foundry` |
| Fedora and compatible RPM desktops | `sudo dnf install ./radeon-foundry-0.5.0-rc1-x86_64.rpm` | `sudo dnf remove radeon-foundry` |
| openSUSE Tumbleweed | `sudo zypper install ./radeon-foundry-0.5.0-rc1-x86_64.rpm` | `sudo zypper remove radeon-foundry` |
| Arch Linux, EndeavourOS, Manjaro | `sudo pacman -U ./radeon-foundry-0.5.0-rc1-x86_64.pkg.tar.zst` | `sudo pacman -R radeon-foundry` |

These are target families, not certifications. Native packages install under `/opt/radeon-foundry` with a command in `/usr/bin` and one Radeon Foundry menu entry. If distribution policy requires signed packages, use an approved installation method.

## Cross-distribution options

**AppImage** — no installation. First launch opens the mode chooser. Append `lab` for Design Lab or `rust` for classic Control Center.

```sh
chmod +x radeon-foundry-0.5.0-rc1-x86_64.AppImage
./radeon-foundry-0.5.0-rc1-x86_64.AppImage
```

On systems without FUSE, add `--appimage-extract-and-run` before the application arguments. A private copy of the service files stays under `~/.local/share/rf-core/images` so background tasks can finish after the window closes. Quit the service before deleting that cache and the AppImage.

**Self-installing `.run`** — no sudo. Verify the checksum first, then run:

```sh
bash radeon-foundry-0.5.0-rc1-x86_64.run --install
```

**Portable `.tar.gz`** — extract to an empty directory. Run `./usr/bin/radeon-foundry` inside that directory, or install to your account:

```sh
mkdir rf-0.5
tar -xzf radeon-foundry-0.5.0-rc1-x86_64.tar.gz -C rf-0.5
bash rf-0.5/install.sh
```

The two per-user installers share `~/.local/share/radeon-foundry-05`, `~/.local/bin/radeon-foundry` and one menu entry. Remove the installed files with `bash ~/.local/share/radeon-foundry-05/uninstall.sh --uninstall`. The uninstallers preserve models, settings and engine caches.

## First launch and upgrades

Choose **Radeon Foundry** in the applications menu or run `radeon-foundry`. Use `radeon-foundry rust`, `radeon-foundry lab`, `radeon-foundry cli validate` or `radeon-foundry cli core-status` for the other entry points. If needed, use `~/.local/bin/radeon-foundry` for a per-user install.

The service listens on 127.0.0.1:11440 and keeps its own credentials. Model files default to `~/Models` and engines to `~/RadeonFoundry/build/rf-core-runtime`. Close clients and finish any downloads before replacing packages. Closing a window does not stop the shared service. Log out and back in before using the new version if the previous service is still running. Port 11438 is reserved for the previous installation.
