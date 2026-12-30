#!/bin/bash
set -euo pipefail
if (( EUID == 0 )); then echo 'Use your normal desktop account; no sudo required.' >&2; exit 1; fi
cd -- "$(dirname -- "$0")"
prefix=$HOME/.local/share/radeon-foundry-05
entries=$HOME/.local/share/applications
link=$HOME/.local/bin/radeon-foundry
[[ ! -L $prefix && ( ! -e $prefix || -f $prefix/.rf-owned ) ]] || exit 1
clear_entries() {
  for f in "$entries"/rf05-package-{home,rust,rust2,lab,connect}.desktop; do
    if grep -qs '^X-RF-UserInstall=true$' "$f"; then rm -- "$f"; fi
  done
}
if [[ ${1:-} == --uninstall ]]; then
  [[ -f $prefix/.rf-owned ]] || exit 1
  clear_entries
  if [[ $(readlink "$link" || :) == "$prefix/start.sh" ]]; then rm -- "$link"; fi
  rm -rf -- "$prefix"
  echo 'Removed desktop files. Models, settings and engine data were preserved.'; exit
fi
[[ $# == 0 || $1 == --install ]] || { echo 'Usage: install.sh [--install|--uninstall]'; exit 2; }
[[ $HOME =~ ^/[A-Za-z0-9_./-]+$ ]] || { echo 'Use a home path without spaces or shell punctuation.'; exit 1; }
if [[ -e $link || -L $link ]]; then [[ $(readlink "$link" || :) == "$prefix/start.sh" ]] || { echo "$link already exists"; exit 1; }; fi
mkdir -p "$entries" "$HOME/.local/bin"
temp=$(mktemp -d "$HOME/.local/share/.rf05.XXXXXXXX")
trap 'rm -rf -- "$temp"' EXIT
cp -a opt/radeon-foundry "$temp/new"
cp install.sh "$temp/new/uninstall.sh"
touch "$temp/new/.rf-owned"
if [[ -d $prefix ]]; then mv "$prefix" "$temp/old"; fi
if ! mv "$temp/new" "$prefix"; then mv "$temp/old" "$prefix"; exit 1; fi
ln -sfnT "$prefix/start.sh" "$link"
clear_entries
for entry in usr/share/applications/*.desktop; do
  sed -e "s|^Exec=radeon-foundry$|Exec=$prefix/start.sh|" -e "s|^Icon=radeon-foundry$|Icon=$prefix/mark.svg|" -e '/^Type=/a X-RF-UserInstall=true' "$entry" > "$temp/entry"
  mv -fT "$temp/entry" "$entries/$(basename "$entry")"
done
echo "Installed in $prefix. Remove with: bash $prefix/uninstall.sh --uninstall"
