#!/bin/bash
# Disposable roots and no network access during client and service tests.
set -euo pipefail
cd "$(dirname "$0")/../.."
b=$PWD/build/linux
out=$b/packages
tools=${RF_PKG_TOOLS:-$PWD/../pkgtools}/tools/usr
export XAUTHORITY=${XAUTHORITY:-$HOME/.Xauthority}
if [[ ${1:-} == --gui ]]; then
  ip link set lo up
  unset RF_ROOT RF_STATE_DIR XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME
  export HOME=$2 RF_UPDATE_CHECKS=0
  cmd=$3
  if [[ $cmd == *.AppImage ]]; then export APPIMAGE_EXTRACT_AND_RUN=1; fi
  "$cmd" --version
  "$cmd" cli validate | grep -Eq '"valid": *true'
  RF_CONNECT_PREVIEW=$HOME/connect.png timeout 20 "$cmd"
  test -s "$HOME/connect.png"
  RF_PREVIEW_MODE=remote RF_CONNECT_PREVIEW=$HOME/remote.png timeout 20 "$cmd"
  test -s "$HOME/remote.png"
  test ! -e "$HOME/.local/share/rf-core/service/key"
  test ! -e "$HOME/RadeonFoundry/build"
  for page in Chat Console; do
    RF_PREVIEW=$page RF_TEST_WORKSPACE=rust2 timeout 35 "$cmd"
    test -s "$HOME/RadeonFoundry/build/rust-V2-$page.ppm"
  done
  RF_PREVIEW=Downloads RF_TEST_WORKSPACE=rust2 timeout 35 "$cmd"
  test -s "$HOME/RadeonFoundry/build/rust-V2-Downloads.ppm"
  "$cmd" cli core-status > "$HOME/status.json"
  RF_PREVIEW=Models timeout 35 "$cmd" rust
  test -s "$HOME/RadeonFoundry/build/rust-Models.ppm"
  RF_LAB_CAPTURE=$HOME/lab.png timeout 35 "$cmd" lab
  test -s "$HOME/lab.png"
  python3 -B - <<'PY'
import http.client, json
from pathlib import Path
home=Path.home()
key=home/'.local/share/rf-core/service/key'
assert key.stat().st_mode & 0o077 == 0
for auth,expected in [(False,401),(True,200)]:
    c=http.client.HTTPConnection('127.0.0.1',11440,timeout=5)
    c.request('GET','/core/v1/downloads',headers={'Authorization':'Bearer '+key.read_text().strip()} if auth else {})
    r=c.getresponse();assert r.status==expected,r.status
    if auth:
        rows=json.load(r)['models']
        assert len(rows)==7 and all(len(row['profiles'])==4 for row in rows)
        assert not any(row['ready'] for row in rows)
assert not list((home/'Models').rglob('*.gguf'))
print('PASS: private service, 401/200, 7 × 4 profiles, both Rust windows and Electron')
PY
  exit
fi
kind=${1:?deb rpm arch run tar appimage}
dir=$(mktemp -d "$b/check-$kind.XXXXXX")
echo "$dir"
root=$dir/root
home=$dir/home
mkdir -p "$root" "$home/Models"
touch "$home/Models/keep-me"
export HOME=$home
cmd=$root/usr/bin/radeon-foundry
entries=$root/usr/share/applications
function rpmtest() {
  LD_LIBRARY_PATH="$tools/lib/x86_64-linux-gnu" RPM_CONFIGDIR="$tools/lib/rpm" unshare -Ur "$tools/bin/rpm" --root "$root" --dbpath /var/lib/rpm --nodeps --noscripts --noplugins "$@"
}
function archtest() {
  LD_LIBRARY_PATH="$tools/lib/x86_64-linux-gnu" unshare -Ur "$tools/bin/pacman" --root "$root" --dbpath "$root/var/lib/pacman" --cachedir "$dir" --config "$dir/conf" --noconfirm "$@"
}
case $kind in
  deb)
    mkdir -p "$root/var/lib/dpkg/updates"
    touch "$root/var/lib/dpkg/status"
    unshare -Ur dpkg --log="$dir/dpkg.log" --root="$root" --force-depends -i "$out"/*.deb ;;
  rpm) mkdir -p "$root/var/lib/rpm"; rpmtest -i "$out"/*.rpm ;;
  arch)
    mkdir -p "$root/var/lib/pacman" "$root/var/log"
    printf '[options]\nSigLevel = Never\n' > "$dir/conf"
    archtest -Udd "$out"/*.pkg.tar.zst ;;
  run|tar)
    if [[ $kind == run ]]; then "$out"/*.run --install; else
      tar -xzf "$out"/*.tar.gz -C "$root"
      bash "$root/install.sh"
    fi
    entries=$home/.local/share/applications
    cmd=$home/.local/bin/radeon-foundry
    test -L "$cmd" ;;
  appimage)
    cp "$out"/*.AppImage "$dir/desktop.AppImage"
    cmd=$dir/desktop.AppImage
    "$cmd" --version
    (cd "$dir" && "$cmd" --appimage-extract >/dev/null)
    desktop-file-validate "$dir/squashfs-root/radeon-foundry.desktop"
    entries=$dir/squashfs-root/usr/share/applications ;;
  *) exit 2 ;;
esac
if [[ $kind == run || $kind == tar ]]; then
  grep -Fx "Exec=$home/.local/share/radeon-foundry-05/start.sh" "$entries/rf05-package-home.desktop"
  touch "$home/Models/upgrade-marker"
  if [[ $kind == run ]]; then "$out"/*.run --install; else bash "$root/install.sh"; fi
  test -f "$home/Models/upgrade-marker"
  cmd=$home/.local/share/radeon-foundry-05/start.sh
  test -x "$cmd"
fi
desktop-file-validate "$entries/rf05-package-home.desktop"
test "$(find "$entries" -name 'rf05-package-*.desktop' | wc -l)" -eq 1
unshare --map-current-user --net --keep-caps --pid --fork bash packaging/linux/test.sh --gui "$home" "$cmd"
case $kind in
  deb) unshare -Ur dpkg --log="$dir/dpkg.log" --root="$root" --purge radeon-foundry ;;
  rpm) rpmtest -e radeon-foundry ;;
  arch) archtest -R radeon-foundry ;;
  run|tar) bash "$home/.local/share/radeon-foundry-05/uninstall.sh" --uninstall ;;
  appimage) rm "$cmd" ;;
esac
test ! -e "$cmd"
test -e "$home/Models/keep-me"
if [[ $kind != appimage ]]; then test ! -e "$entries/rf05-package-home.desktop"; fi
rm -f "$home/.local/share/rf-core/service/key"
echo "PASS $kind: removal and user data preservation"
