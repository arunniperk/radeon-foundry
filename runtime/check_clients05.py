"""Live client transport checks using a disposable RF Core instance on loopback."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp)
        os.environ.update(RF_STATE_DIR=tmp, RF_CORE_STAGE='1', RF_AUTO_RESOURCES='1')
        key = state / 'key'
        key.write_text(secrets.token_hex(32))
        sys.path.insert(0, str(ROOT / 'rf-core/desktop/service'))
        import foundry as f
        f.speed200.select(state, list(f.speed200.PRESETS), True)
        f.pool = f.Pool()
        clients = [('control-center', [str(Path.home()/'.cargo/bin/cargo'), 'test', '--locked', '--offline', 'workstation', '--', '--ignored']),
                   ('design-lab', ['node', '--test', '--test-name-pattern=isolated live Muse stream', 'client.test.cjs'])]
        with f.ThreadingHTTPServer(('127.0.0.1', 0), f.Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for name, command in clients:
                    model = 'qwen4-35b' if name == 'control-center' else 'muse-glimmer-30b'
                    limit = f.speed200.PRESETS[model][2]
                    until = time.monotonic() + 60
                    while f.pool.used() > limit:
                        if time.monotonic() >= until:
                            raise SystemExit(f'{name}: idle board usage above {limit} MiB; no model loaded')
                        time.sleep(.25)
                    f.pool.samples = None
                    result = subprocess.run(command, cwd=ROOT/name, timeout=580, env=dict(os.environ,
                        RF_TEST_PORT=str(server.server_port), RF_TEST_KEY_FILE=str(key)))
                    g = f.pool.samples
                    if (result.returncode or not g or not g.samples or g.stop_reason or f.pool.proc
                            or f.pool.key or f.pool.reason):
                        raise SystemExit(name + ': live client did not pass')
                    print(json.dumps(dict(client=name, answer=112, unloaded=True,
                        peak_mib=g.peak_used_mib, hot_c=max(g.peak_junction_c or 0,g.peak_memory_c or 0))), flush=True)
            finally:
                server.shutdown()
                with f.pool.lock:
                    f.pool.stop()


if __name__ == '__main__':
    main()
