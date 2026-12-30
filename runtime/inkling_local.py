"""Private 32K Inkling profiles for the guarded local benchmark installation."""
import fcntl
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent.parent / 'rf-final-validation'
PROFILES = {'greedy': '32:6:p0.7', 'rotated': '32:6:p0.7:rot',
            'p65': '32:6:p0.65',
            'lean': '32:6:p0.7:rot:lean',
            'low-vram': '32:6:p0.7:cache:slots112:lean',
            'sampled': '32:5:p0.7:t1:low'}


def settings(env):
    clean = {key: val for key, val in env.items() if not key.startswith(('RF_', 'IE_', 'INK_'))}
    clean['IE_INK_R17_Q4_VER'] = '0'
    return clean


def main(args):
    wait = args[:1] == ['--wait']
    if wait:
        args = args[1:]
    if not args:
        args = ['greedy']
    if len(args) != 1 or args[0] not in PROFILES:
        sys.exit('Usage: python3 inkling_local.py [--wait] '+ '|'.join(PROFILES))
    python = ROOT / 'tools/native-python/bin/python'
    with (ROOT.parent/'rf-gpu.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('GPU busy; wait for the current job to finish')
        os.set_inheritable(lock.fileno(), True)
        os.chdir(ROOT)
        os.execve(python, [str(python), '-B', 'ie-bench.py',
                  '--serve', PROFILES[args[0]]], settings(os.environ))


if __name__ == '__main__':
    main(sys.argv[1:])
