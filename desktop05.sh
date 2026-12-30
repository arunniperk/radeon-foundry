#!/usr/bin/env bash
# Replace this checkout's previous development shortcuts only.
set -euo pipefail
cd "$(dirname "$0")"
target=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p "$target"
if [[ $PWD == *[!a-zA-Z0-9_./-]* ]]; then
    echo 'Use a checkout path with only letters, numbers, dots, slashes, underscores and hyphens.' >&2
    exit 1
fi
entry() {
    local dest="$target/radeon-foundry-05-$1.desktop" tmp
    tmp=$(mktemp --suffix=.desktop "$target/rf05-XXXXXXXX")
    cat > "$tmp" <<EOF
[Desktop Entry]
Type=Application
Name=Radeon Foundry · 0.5
Comment=Run locally or connect to another computer
Exec=/bin/bash $PWD/core05.sh $1
Icon=$PWD/studio/mark.svg
Terminal=false
Categories=Development;
EOF
    if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$tmp"; fi
    mv -f "$tmp" "$dest"
    echo "$dest"
}
[[ -x control-center/target/debug/radeon-control-center && -x design-lab/node_modules/electron/dist/electron && -s design-lab/dist/app.js ]] || {
    echo 'Build both desktop clients first; see rf-core/README.md.' >&2
    exit 1
}
entry home
for f in "$target"/radeon-foundry-05-{rust,rust2,lab,connect}.desktop; do
    if [[ -f $f ]] && grep -Fq "Exec=/bin/bash $PWD/core05.sh " "$f"; then rm -- "$f"; fi
done
