"""Start the private shared service once, before either desktop client opens."""
import fcntl
import os
from pathlib import Path
import select
import socket
import subprocess
import sys


def start(state):
    with (state / 'start.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1', 11440)) == 0:
                return  # Clients perform their usual authenticated status checks.
        log = state / 'service.log'
        reader, writer = os.pipe()
        try:
            with log.open('ab') as output:
                child = subprocess.Popen(
                    [sys.executable, '-B', 'rf-core/desktop/service/foundry.py'],
                    env=dict(os.environ, RF_READY_FD=str(writer)), pass_fds=(writer,),
                    stdin=subprocess.DEVNULL, stdout=output, stderr=output, start_new_session=True)
            os.close(writer)
            writer = None
            if not select.select([reader], [], [], 15)[0] or os.read(reader, 1) != b'1':
                child.terminate()
                raise SystemExit(f'RF Core startup failed. Check {log}')
        finally:
            os.close(reader)
            if writer is not None:
                os.close(writer)


if __name__ == '__main__':
    start(Path(os.environ['RF_STATE_DIR']))
