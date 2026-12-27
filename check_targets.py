"""Compile the stock llama.cpp HIP MMVQ object for candidate ISAs; never load it."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

TARGETS = 'gfx1030 gfx1031 gfx1032 gfx1034 gfx1100 gfx1101 gfx1102 gfx1200 gfx1201'.split()


def arguments(line, target, out):
    args = shlex.split(line)
    if target not in TARGETS or args.count('--offload-arch=gfx1201') != 1:
        raise ValueError('Unexpected target or build recipe')
    args[args.index('--offload-arch=gfx1201')] = '--offload-arch=' + target
    for flag, suffix in [('-o', '.o'), ('-MF', '.d'), ('-MT', '.o')]:
        args[args.index(flag)+1] = str(out / (target + suffix))
    return args


def check(root):
    base = root / 'build/nemo-hip'
    lines = subprocess.check_output([root/'tools/python/bin/ninja', '-t', 'commands'],
        cwd=base, env=dict(os.environ, PYTHONPATH=str(root/'tools/python')), text=True).splitlines()
    line, = [s for s in lines if s.endswith('/mmvq.cu') and '--offload-arch=gfx1201' in s]
    failures = []
    with tempfile.TemporaryDirectory() as folder:
        for target in TARGETS:
            out = Path(folder)
            proc = subprocess.run(arguments(line, target, out), cwd=base)
            ok = not proc.returncode and (out / (target + '.o')).stat().st_size > 0
            print(target, 'compiled' if ok else 'failed', flush=True)
            if not ok:
                failures.append(target)
    return bool(failures)


if __name__ == '__main__':
    sys.exit(check(Path(sys.argv[1] if sys.argv[1:] else '.').resolve()))
