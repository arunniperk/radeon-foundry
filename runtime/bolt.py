"""Guarded launcher for a local Nemotron REAP50 pack. No downloads."""
import os
import signal
from pathlib import Path
import subprocess
from gpu_devices import primary, hip_id

TARGET = 'Nemotron-3.5-Bolt-74B-A9B-16GB-REAP50-IQ2_XXS.gguf'
DRAFT = 'NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr.gguf'
PROJECTOR = 'mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf'


def command(directory, depth, vision, cpu_moe='4'):
    if cpu_moe not in ('4', '8', '12'):
        raise ValueError('BOLT_CPU_MOE must be 4, 8 or 12')
    if depth not in ('0', '2', '4') or vision not in ('0', '1'):
        raise ValueError('BOLT_DEPTH must be 0, 2 or 4; BOLT_VISION must be 0 or 1')
    def weight(name):
        path = directory/name
        if not path.is_file() or not path.stat().st_size:
            raise FileNotFoundError(f'Missing {path}; see BOLT.md')
        return str(path)
    context = os.getenv('BOLT_CTX', '8192')
    if context not in ('8192', '32768'):
        raise ValueError('BOLT_CTX must be 8192 or 32768')
    args = ['build/nemo-hip/bin/llama-server', '-m', weight(TARGET), '--alias', 'bolt-reap50',
            '--host', '127.0.0.1', '--port', '8081', '-np', '1', '-t', '8', '-c', context,
             '-ub', '128', '--fit-target', '1536', '-fa', 'on', '--jinja',
            '-ctk', 'q8_0', '-ctv', 'q8_0', '--n-cpu-moe', cpu_moe]
    if depth != '0':
        args += ['--spec-type', 'draft-lilicorr', '--spec-draft-model', weight(DRAFT),
                 '--spec-draft-n-max', depth, '--spec-draft-ngl', 'all', '--spec-draft-p-min', '0']
    if vision == '1':
        args += ['--mmproj', weight(PROJECTOR), '--no-mmproj-offload']
    return args


def main():
    args = command(Path(os.getenv('BOLT_DIR', 'models/bolt')), os.getenv('BOLT_DEPTH', '4'),
                   os.getenv('BOLT_VISION', '0'), os.getenv('BOLT_CPU_MOE', '4'))
    used = primary()/'mem_info_vram_used'
    os.environ['ROCR_VISIBLE_DEVICES'] = hip_id()
    os.environ['LD_LIBRARY_PATH'] = str(Path(args[0]).resolve().parent)
    def stop(signum, frame):
        raise SystemExit(128 + signum)
    proc = subprocess.Popen(args)
    try:
        signal.signal(signal.SIGTERM, stop)
        while True:
            if int(used.read_text()) > 15850 * 2**20:
                raise SystemExit('Bolt exceeded the 15,850 MiB board limit')
            try:
                return proc.wait(timeout=.1)
            except subprocess.TimeoutExpired:
                pass
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == '__main__':
    raise SystemExit(main())
