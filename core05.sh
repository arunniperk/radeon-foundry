#!/usr/bin/env bash
# Independent from the installed service and its credentials.
set -euo pipefail
cd "$(dirname "$0")"
export RF_CORE_STAGE=1 RF_STATE_DIR="$HOME/.local/share/rf-core/service"
export RF_ROOT="${RF_ROOT:-$HOME/RadeonFoundry}"
export RF_CONNECT_PANEL="$PWD/runtime/rf_connect.py"
export RF_CONTROL_BINARY="$PWD/control-center/target/debug/radeon-control-center"
export RF_APP_START="$PWD/core05.sh"
if [[ ${1:-} == connect ]]; then exec /usr/bin/python3 -B "$RF_CONNECT_PANEL" --choose; fi
if [[ ${1:-home} == home ]]; then
  exec /usr/bin/python3 -B "$RF_CONNECT_PANEL"
fi
case "${1:-help}" in
  serve|rust|rust2|lab|webui|init)
    umask 077
    python3 -B - <<'PY'
import os,secrets,fcntl
from pathlib import Path
p=Path(os.environ['RF_STATE_DIR'])
p.mkdir(mode=0o700,parents=True,exist_ok=True)
if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_mode&0o077:
    raise SystemExit('Require a private RF Core state directory')
lock=(p/'init.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX)
key=p/'key'
if not key.exists():
    with key.open('x') as out:out.write(secrets.token_hex(32))
if key.is_symlink() or key.stat().st_uid!=os.getuid() or key.stat().st_mode&0o077:
    raise SystemExit('Require a private RF Core key file')
PY
    if [[ $1 == serve ]]; then exec python3 -B rf-core/desktop/service/foundry.py; fi
    python3 -B runtime/start_core05.py ;;
esac
case "${1:-help}" in
  init) exit 0 ;;
  cli) shift; exec rf-core/target/debug/rf-core "$@" ;;
  rust) exec control-center/target/debug/radeon-control-center ;;
  rust2) exec control-center/target/debug/radeon-control-center --v2 ;;
  lab|webui)
    cd design-lab
    umask 077
    app=$(mktemp -d)
    trap 'rm -rf -- "$app"' EXIT
    cp dist/index.html dist/app.js main.cjs preload.cjs "$app/"
    echo '{"name":"rf-core-design-lab","version":"0.5.0-dev","main":"main.cjs"}' > "$app/package.json"
    if [[ $1 == webui ]]; then
      /usr/bin/python3 -B ../runtime/webui05.py "${2:-3000}" node_modules/electron/dist/electron "$app"
    else node_modules/electron/dist/electron "$app"; fi ;;
  *) echo 'Usage: bash core05.sh connect | serve | cli COMMAND | rust | rust2 | lab' ;;
esac
