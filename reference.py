"""Launch a checksum-verified community GGUF on the validated HIP device."""
import argparse
import os
from pathlib import Path
import subprocess

import fetch
from gpu_devices import hip_id

SERVER = Path('build/nemo-hip/bin/llama-server')


def command(key, server=SERVER, experimental=False, mode=None):
    if key not in fetch.REFERENCES:
        raise ValueError(key)
    (model, digest, _), = fetch.records('reference', key)
    if not os.access(server, os.X_OK):
        raise SystemExit(f'Missing HIP server. Run ./setup.sh {key}')
    if not fetch.valid(model, digest):
        raise SystemExit(f'Missing or invalid {model}. Check ./setup.sh {key} --plan')
    listing = subprocess.check_output([str(server), '--list-devices'], stderr=subprocess.STDOUT, text=True, timeout=30)
    expected = 'ROCm0: AMD' if experimental else 'ROCm0: AMD Radeon RX 9070 XT'
    if expected not in listing or 'ROCm1:' in listing:
        raise SystemExit('Cannot isolate selected AMD GPU')
    modes = {'baseline': ['-fa', 'off'],
             'tuned': ['-ngl', 'all', '-ub', '128', '-fa', 'on']}
    mode = mode or os.getenv('RF_REFERENCE', 'baseline')
    if mode not in modes:
        raise SystemExit('RF_REFERENCE must be baseline or tuned')
    return [str(server), '-m', str(model), '--alias', key, '--device', 'ROCm0',
            '--host', '127.0.0.1', '--port', '8081', '--parallel', '1',
            '-c', '4096', '--reasoning', 'off', '-lv', '4', *modes[mode]]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=fetch.REFERENCES)
    args = parser.parse_args()
    os.chdir(fetch.ROOT)
    os.environ['ROCR_VISIBLE_DEVICES'] = hip_id()
    argv = command(args.key)
    os.execv(argv[0], argv)
