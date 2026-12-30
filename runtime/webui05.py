"""Run the optional loopback workspace for the lifetime of its desktop window."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def healthy(port):
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=1)
    try:
        connection.request('GET', '/health')
        response = connection.getresponse()
        return response.status == 200 and json.loads(response.read(4096)).get('status') is True
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def launch(port, desktop):
    if not 1024 <= port <= 65535 or not desktop:
        raise SystemExit(2)
    home = Path.home()
    local = home / '.local/share'
    child = None
    try:
        if not healthy(port):
            with socket.socket() as probe:
                try:
                    probe.bind(('127.0.0.1', port))
                except OSError:
                    raise SystemExit(3)
            base = local / 'rf-webui/bin/open-webui'
            if not base.is_file():
                raise SystemExit(4)
            folder = local / 'rf-chat'
            folder.mkdir(mode=0o700, exist_ok=True)
            state = Path(os.getenv('RF_STATE_DIR', local / 'rf-core/service'))
            key = (state / 'key').read_text().strip()
            if not key:
                raise SystemExit(5)
            url = 'http://127.0.0.1:11440/v1'
            env = dict(os.environ, DATA_DIR=str(folder), WEBUI_AUTH='true',
                       ENABLE_PERSISTENT_CONFIG='false', ENABLE_OLLAMA_API='false',
                       ENABLE_OPENAI_API='true', OPENAI_API_KEYS=key, OPENAI_API_KEY=key,
                       OPENAI_API_BASE_URLS=url, OPENAI_API_BASE_URL=url,
                       ENABLE_VERSION_UPDATE_CHECK='false', OFFLINE_MODE='true',
                       HF_HUB_OFFLINE='1', DO_NOT_TRACK='true', ENABLE_SIGNUP='false')
            child = subprocess.Popen([base, 'serve', '--host', '127.0.0.1', '--port', str(port)],
                                     cwd=folder, env=env, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            deadline = time.monotonic()+100
            while not healthy(port):
                if child.poll() is not None or time.monotonic() > deadline:
                    raise SystemExit(5)
                time.sleep(.3)
            if child.poll() is not None:
                raise SystemExit(5)
        return subprocess.call(desktop, env=dict(os.environ, RF_WEBUI_PORT=str(port)))
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(12)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == '__main__':
    os.umask(0o077)
    sys.exit(launch(int(sys.argv[1]), sys.argv[2:]))
