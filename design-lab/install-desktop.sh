#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash make.sh
base="$HOME/.local/share/rf-design-lab"
mkdir -p "$base" "$HOME/.local/share/applications" "$HOME/Desktop"
release=$(mktemp -d "$base/app.XXXXXX")
cp -a node_modules/electron/dist/. "$release/"
mv "$release/electron" "$release/radeon-design-lab"
app="$release/resources/app"
mkdir -p "$app"
cp dist/index.html dist/app.js main.cjs preload.cjs "$app/"
echo '{"name":"radeon-design-lab","productName":"Radeon Foundry Design Lab","version":"0.5.0-dev","main":"main.cjs"}' >"$app/package.json"
cp ../studio/mark.svg "$release/icon.svg"
ln -s "$release" "$release.link"
mv -Tf "$release.link" "$base/current"
entry="$HOME/.local/share/applications/Radeon-Design-Lab.desktop"
cat >"$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Radeon Foundry Design Lab · React
Comment=Desktop chat, local models and Radeon telemetry
Exec="$base/current/radeon-design-lab"
Icon=$base/current/icon.svg
Terminal=false
Categories=Development;
EOF
install -m755 "$entry" "$HOME/Desktop/Radeon-Design-Lab.desktop"
gio set "$HOME/Desktop/Radeon-Design-Lab.desktop" metadata::trusted true || true
