#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$PWD/build/linux/client
tree=$out/root
base=$tree/opt/rf-connect-client
mkdir -p "$out"
rm -rf "$tree"
mkdir -p "$base/runtime" "$tree/DEBIAN" "$tree/usr/share/applications"
install -s -m755 control-center/target/release/radeon-control-center "$base/"
cp runtime/rf_{connect,panel,discovery}.py "$base/runtime/"
cp LICENSE THIRD_PARTY_NOTICES.md studio/mark.svg docs/RF-CONNECT.md "$base/"
cat > "$base/client" <<'EOF'
#!/bin/bash
set -eu
base=$(dirname "$(readlink -f "$0")")
export RF_CONTROL_BINARY="$base/radeon-control-center"
exec /usr/bin/python3 -B "$base/runtime/rf_connect.py" --client
EOF
chmod 755 "$base/client"
cat > "$tree/DEBIAN/control" <<'EOF'
Package: rf-connect-client
Version: 0.5.0~rc1
Architecture: amd64
Maintainer: Radeon Foundry <noreply@localhost>
Depends: libc6 (>= 2.35), python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, python3-pil, libzbar0, iproute2, libgl1, libxkbcommon0, libx11-6, bash
Description: Radeon Foundry remote desktop client for a paired LAN server
EOF
entry=$tree/usr/share/applications/rf-connect-client.desktop
cat > "$entry" <<'EOF'
[Desktop Entry]
Type=Application
Name=RF Connect Client
Exec=/opt/rf-connect-client/client
Icon=/opt/rf-connect-client/mark.svg
Terminal=false
Categories=Development;
EOF
desktop-file-validate "$entry"
chmod -R a+rX,go-w "$tree"
dpkg-deb --root-owner-group -Zxz -b "$tree" "$out/rf-connect-client_0.5.0~rc1_amd64.deb"
cp "$entry" "$base/entry"
cat > "$base/uninstall.sh" <<'EOF'
#!/bin/bash
set -eu
rm -f "$HOME/.local/share/applications/rf-connect-client.desktop"
rm -rf "$HOME/.local/share/rf-connect-client"
EOF
chmod +x "$base/uninstall.sh"
run=$out/rf-connect-client-x86_64.run
cat > "$run" <<'EOF'
#!/bin/bash
set -euo pipefail
[[ $EUID != 0 && $(uname -m) == x86_64 ]] || exit 1
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk'
dest=$HOME/.local/share/rf-connect-client
menu=$HOME/.local/share/applications
mkdir -p "$dest" "$menu"
tail -n +$(awk '/^__DATA__$/ {print NR+1;exit}' "$0") "$0" | tar -xz -C "$dest"
sed -e "s|^Exec=.*|Exec=\"$dest/client\"|" -e "s|^Icon=.*|Icon=$dest/mark.svg|" "$dest/entry" > "$menu/rf-connect-client.desktop"
echo 'Open RF Connect Client from Applications.'
exit 0
__DATA__
EOF
tar -cz -C "$base" . >> "$run"
chmod 755 "$run"
cd "$out"
sha256sum *.deb *.run > SHA256SUMS
