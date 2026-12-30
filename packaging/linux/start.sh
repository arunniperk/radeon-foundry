#!/bin/bash
set -euo pipefail
base=$(dirname -- "$(readlink -f -- "$0")")
case ${1:-home} in
  --version) echo 'Radeon Foundry 0.5.0-rc1 (x86_64)'; exit ;;
  --help) echo 'radeon-foundry [connect|rust2|rust|lab|webui [PORT]|cli COMMAND|serve|--version]'; exit ;;
  home|connect|rust2|rust|lab|webui|cli|serve) ;;
  *) echo 'Unknown command. Use --help.' >&2; exit 2 ;;
esac
if (( EUID == 0 )); then echo 'Run as your desktop user.' >&2; exit 1; fi
umask 077
export RF_ROOT=${RF_ROOT:-$HOME/RadeonFoundry} RF_CORE_STAGE=1
export RF_STATE_DIR=$HOME/.local/share/rf-core/service
if [[ -z ${PYTHON:-} ]] && ! command -v python3.12 >/dev/null; then
  for p in "$HOME"/.local/share/uv/python/cpython-3.12*-linux-x86_64-gnu/bin/python3.12; do
    if [[ -x $p ]]; then export PYTHON=$p; break; fi
  done
fi
# Keep the service's imports available after the temporary AppImage mount closes.
service=$base
if [[ -f $base/.portable-image ]]; then
  parent=$HOME/.local/share/rf-core/images
  mkdir -p "$parent"
  service=$parent/$(cat "$base/.portable-image")
  if [[ ! -d $service ]]; then
    stage=$(mktemp -d "$parent/.new.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    cp -R "$base"/{runtime,rf-core,docs,THIRD_PARTY_NOTICES.md,core05.sh} "$stage/"
    mkdir -p "$stage/bin"
    cp "$base/bin/radeon-control-center" "$stage/bin/"
    mv -T "$stage" "$service" || [[ -d $service ]]
    if [[ -d $stage ]]; then rm -rf -- "$stage"; fi
    trap - EXIT
  fi
fi
export RF_CONTROL_BINARY="$service/bin/radeon-control-center" RF_CONNECT_PANEL="$service/runtime/rf_connect.py"
export RF_APP_START="$base/start.sh"
case ${1:-home} in
  home) exec /usr/bin/python3 -B "$RF_CONNECT_PANEL" ;;
  connect) exec /usr/bin/python3 -B "$RF_CONNECT_PANEL" --choose ;;
  cli) shift; exec "$base/bin/rf-core" "$@" ;;
  serve) exec bash "$service/core05.sh" serve ;;
esac
mkdir -p "$RF_ROOT/build"
bash "$service/core05.sh" init
case ${1:-rust2} in
  rust2) exec "$base/bin/radeon-control-center" --v2 ;;
  rust) exec "$base/bin/radeon-control-center" ;;
  lab) exec "$base/electron/electron" ;;
  webui) exec /usr/bin/python3 -B "$service/runtime/webui05.py" "${2:-3000}" "$base/electron/electron" ;;
esac
