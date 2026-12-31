#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 022
tools=${RF_PKG_TOOLS:-$PWD/../pkgtools}
b=$PWD/build/linux
out=$b/packages
tree=$b/root
app=$tree/opt/radeon-foundry
name=radeon-foundry-0.5.0-rc2-x86_64
echo "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46  $tools/runtime" | sha256sum -c -
rm -rf "$tree" "$out" "$b/AppDir"
mkdir -p "$out" "$app/bin" "$tree/usr/bin" "$tree/usr/share/applications" "$tree/usr/share/icons/hicolor/scalable/apps"
for bin in rf-core/target/release/rf-core control-center/target/release/radeon-control-center; do
  max=$(readelf -V "$bin" | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -1)
  [[ $(printf '%s\n' "$max" GLIBC_2.35 | sort -V | tail -1) == GLIBC_2.35 ]] || { echo "Relink $bin for glibc 2.35"; exit 1; }
  install -s -m755 "$bin" "$app/bin/"
done
git ls-files -z runtime rf-core/desktop rf-core/engines.json rf-core/models.json rf-core/PROVENANCE.md docs LICENSE THIRD_PARTY_NOTICES.md core05.sh | tar --null -T - -cf - | tar -C "$app" -xf -
cp -a design-lab/node_modules/electron/dist "$app/electron"
lab=$app/electron/resources/app
mkdir -p "$lab"
cp design-lab/{main.cjs,preload.cjs,dist/app.js,dist/index.html} "$lab/"
echo '{"name":"rf-core-design-lab","version":"0.5.0-rc2","productName":"Radeon Foundry Design Lab","main":"main.cjs"}' > "$lab/package.json"
for module in react react-dom scheduler lucide-react; do cp "design-lab/node_modules/$module/LICENSE" "$lab/$module.LICENSE"; done
cp studio/mark.svg "$app/"
cp studio/mark.svg "$tree/usr/share/icons/hicolor/scalable/apps/radeon-foundry.svg"
install -m755 packaging/linux/start.sh "$app/"
chmod -R a+rX,go-w "$tree"
cat > "$tree/usr/bin/radeon-foundry" <<'EOF'
#!/bin/bash
exec "$(dirname "$(readlink -f "$0")")/../../opt/radeon-foundry/start.sh" "$@"
EOF
chmod 755 "$tree/usr/bin/radeon-foundry"
  entry=$tree/usr/share/applications/rf05-package-home.desktop
  cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Radeon Foundry
Comment=Run models locally or connect to another computer
Exec=radeon-foundry
Icon=radeon-foundry
Terminal=false
Categories=Development;
Keywords=LLM;AMD;HIP;AI;
EOF
  desktop-file-validate "$entry"
cat > "$b/nfpm.yaml" <<EOF
name: radeon-foundry
arch: amd64
platform: linux
version: 0.5.0
release: 5
prerelease: rc2
maintainer: Radeon Foundry contributors
description: Radeon Foundry desktop clients and local RF Core service for AMD Radeon inference
homepage: https://github.com/arunniperk/radeon-foundry
license: LicenseRef-MITNC-1.0
section: utils
contents:
  - {src: '$tree/opt/radeon-foundry', dst: /opt/radeon-foundry, type: tree}
  - {src: '$tree/usr/bin/radeon-foundry', dst: /usr/bin/radeon-foundry}
  - {src: '$tree/usr/share/applications/*.desktop', dst: /usr/share/applications/}
  - {src: '$tree/usr/share/icons/hicolor/scalable/apps/radeon-foundry.svg', dst: /usr/share/icons/hicolor/scalable/apps/radeon-foundry.svg}
deb:
  compression: zstd
rpm:
  compression: zstd
overrides:
  deb:
    depends: [bash, 'libc6 (>= 2.35)', 'python3 (>= 3.10)', python3-gi, gir1.2-gtk-3.0, python3-qrcode, python3-pil, libzbar0, openssl, iproute2, curl, libgtk-3-0, libnss3, libgbm1, libxkbcommon0, libgl1, libasound2, libxss1, libxtst6, libx11-6, libdrm2]
  rpm:
    depends: [bash, 'glibc >= 2.35', 'python3 >= 3.10', 'python3dist(pygobject)', 'python3dist(qrcode)', 'python3dist(pillow)', 'libzbar.so.0()(64bit)', openssl, iproute, curl, gtk3, libnss3.so()(64bit), libgbm.so.1()(64bit), libGL.so.1()(64bit), libxkbcommon.so.0()(64bit), libasound.so.2()(64bit), libXss.so.1()(64bit), libXtst.so.6()(64bit)]
  archlinux:
    depends: [bash, 'glibc>=2.35', 'python>=3.10', python-gobject, python-qrcode, python-pillow, zbar, openssl, iproute2, curl, gtk3, nss, mesa, libglvnd, libxkbcommon, alsa-lib, libxss, libxtst]
EOF
for pair in deb:deb rpm:rpm archlinux:pkg.tar.zst; do
  if [[ $pair == archlinux:* ]]; then
    sed -i -e 's/^version: 0.5.0$/version: 0.5.0rc2\nversion_schema: none/' -e '/^prerelease:/d' "$b/nfpm.yaml"
  fi
  "$tools/nfpm" package -f "$b/nfpm.yaml" -p "${pair%:*}" -t "$out/$name.${pair#*:}"
done
cp -al "$tree" "$b/AppDir"
cp "$app/mark.svg" "$b/AppDir/radeon-foundry.svg"
cp "$entry" "$b/AppDir/radeon-foundry.desktop"
printf '%s\n' '#!/bin/bash' 'exec "$(dirname "$0")/usr/bin/radeon-foundry" "$@"' > "$b/AppDir/AppRun"
chmod 755 "$b/AppDir/AppRun"
git rev-parse HEAD > "$b/AppDir/opt/radeon-foundry/.portable-image"
cat "$tools/runtime" > "$out/$name.AppImage"
mksquashfs "$b/AppDir" "$b/app.squashfs" -noappend -comp zstd -Xcompression-level 8 -all-root -no-progress -quiet
cat "$b/app.squashfs" >> "$out/$name.AppImage"
chmod 755 "$out/$name.AppImage"
install -m755 packaging/linux/install.sh "$tree/"
tar --owner=0 --group=0 -C "$tree" -cf - install.sh opt usr | gzip -3 > "$out/$name.tar.gz"
cat > "$out/$name.run" <<'EOF'
#!/bin/bash
set -euo pipefail
umask 077
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
tail -n +10 "$0" > "$tmp/archive"
echo 'HASH  archive' | (cd "$tmp" && sha256sum -c -)
tar -xzf "$tmp/archive" -C "$tmp" --no-same-owner
bash "$tmp/install.sh" "$@"; exit
EOF
sed -i "s/HASH/$(sha256sum "$out/$name.tar.gz" | cut -d' ' -f1)/" "$out/$name.run"
cat "$out/$name.tar.gz" >> "$out/$name.run"
chmod 755 "$out/$name.run"
(cd "$out" && sha256sum "$name".* > SHA256SUMS)
