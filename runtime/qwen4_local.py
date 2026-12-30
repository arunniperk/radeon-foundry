"""Guard the private Qwen4 server on the reference workstation."""
import fcntl
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from gpu_devices import primary

ROOT = Path(__file__).resolve().parent.parent.parent / 'rf-final-validation'
PROFILE = ROOT / 'logs/hot-1798023568420009953/expert.bin'
ENGINE = ROOT / 'src/caldera-f2e975e75c55c5888cceed6604e79fa7086ad757/bin/basalt'


def settings(fallback, env):
    clean = {k:v for k,v in env.items() if not k.startswith(('STQ_', 'RF_'))}
    clean.update(WIDTH='8', DRAFTER='dflash2', STQ_CTX='32768', STQ_EVERY='1',
                 STQ_DECAY='0.85', STQ_RESERVE='1792' if fallback else '1536')
    if not fallback:
        clean['RF_HOT'] = str(PROFILE)
    return clean


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected {path.name}; revalidate before using this preset')


def check(gpu, hw, limit):
    used = int((gpu/'mem_info_vram_used').read_text()) / 1048576
    temperatures = [int((hw/f'temp{i}_input').read_text()) / 1000 for i in (2,3)]
    if not 0 < used <= limit or min(temperatures) <= 0 or max(temperatures) >= 100:
        raise ValueError(f'Board guard: {used:.1f} MiB; junction/memory {temperatures} °C')


def main(args):
    if args not in ([], ['--fallback']):
        raise ValueError('Usage: python3 qwen4_local.py [--fallback]')
    gpu = primary()
    if gpu.name != '0000:0d:00.0':
        raise ValueError('Expected the reference board on PCI 0d:00.0')
    hw = next(gpu.glob('hwmon/hwmon*'))
    verify(ENGINE, '847eca641ad9d7b7340e04f4c778b9ddfcadd02460a78e98a46c0456e4221c46')
    if not args:
        verify(PROFILE, '574b5998834e8821a5e411b4e0d6bcb10ba8cd279afd92af3a0e68e8e5276a8f')
    with (ROOT.parent/'rf-gpu.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(gpu, hw, 1536)
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        proc = subprocess.Popen(['./run.sh','qwen4'], cwd=ROOT, env=settings(bool(args), os.environ),
                                start_new_session=True, pass_fds=(lock.fileno(),))
        try:
            while proc.poll() is None:
                check(gpu, hw, 15850)
                time.sleep(.07)
            return proc.returncode
        finally:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except BlockingIOError:
        sys.exit('GPU lock busy; wait for the current job to finish.')
    except (ValueError, OSError, StopIteration) as exc:
        sys.exit(str(exc) or 'Missing board sensors')
