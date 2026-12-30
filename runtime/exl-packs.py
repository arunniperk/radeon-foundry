"""Optional EXL3 evaluation packs, independent of setup.sh all."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from fetch import download

PACKS = {
    'compact': [('turboderp/NemoChonk-Nano-95B-A7B-Preview-exl3', 'e92fe3db7ecb052d952d619c8f533dbe530f6a40', 'models/NemoChonk-Nano-95B-A7B-EXL3-SC2.60bpw')],
    'qwen4': [('turboderp/Qwen4-35B-A3B-exl3', '4e07bf6fa3dcf1a1d9cd6d7c0a05e37854e2e493', 'models/Qwen4-35B-A3B-EXL3-3.65bpw'),
              ('RadixArk/Qwen4-35B-A3B-Dflash2', 'cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7', 'drafts/Qwen4-35B-A3B-DFlash2-bf16')],
}


def install(pack, mount):
    if not mount.is_mount() or mount.resolve() == Path('/'):
        raise SystemExit('Expected a dedicated mounted filesystem')
    root = mount / 'radeon-foundry/exl3'
    for repo, revision, target in PACKS[pack]:
        url = f'https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true'
        meta = json.loads(subprocess.check_output(['curl', '-qfsS', '--retry', '3', url]))
        if meta['sha'] != revision:
            raise ValueError('Unexpected revision')
        for item in meta['siblings']:
            name = item['rfilename']
            if Path(name).name != name or not name.endswith(('.jinja', '.json', '.safetensors', '.txt', '.model', '.md')):
                continue
            path = root / target / name
            url = f'https://huggingface.co/{repo}/resolve/{revision}/{name}'
            print(path, item['size'], flush=True)
            if 'lfs' in item:
                download(path, item['lfs']['sha256'], url)
            else:
                data = path.read_bytes() if path.exists() else subprocess.check_output(['curl', '-qfsSL', '--proto', '=https', '--retry', '4', url])
                blob = f'blob {len(data)}\0'.encode() + data
                if hashlib.sha1(blob).hexdigest() != item['blobId']:
                    raise ValueError(f'Git blob mismatch: {name}')
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    path.write_bytes(data)
        print('Verified', target, revision, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack', choices=PACKS)
    parser.add_argument('mount', type=Path)
    args = parser.parse_args()
    install(args.pack, args.mount)
