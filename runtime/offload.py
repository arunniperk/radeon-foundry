"""Stage or select a verified Qwen4 or Compact pack on a user-mounted filesystem."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

from fetch import ROOT, records, valid


def select(mount, stage=False, fallback=False, model='qwen4'):
    suffix = {'qwen4': '.basalt', 'compact': '-Compact.strata'}[model]
    [(relative, digest, _)] = [r for r in records('models', model) if r[0].name.endswith(suffix)]
    local = ROOT / relative
    if not mount.is_absolute() or mount == Path('/'):
        raise ValueError('Specify an absolute path to a dedicated mount')
    dest = mount / 'radeon-foundry' / relative
    if not mount.is_mount() or (not stage and not dest.is_file()):
        if not stage and fallback and local.is_file():
            print(f'Offload unavailable; using local {model} model.', file=sys.stderr)
            return local
        raise ValueError('Mount or staged model unavailable')
    if mount.resolve() != mount or not dest.resolve().is_relative_to(mount):
        raise ValueError('Use a physical mount and a destination within it')
    if stage and not dest.exists():
        if not local.is_file():
            raise ValueError(f'Install {model} before staging')
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if dest.parent.stat().st_dev != mount.stat().st_dev:
            raise ValueError('Destination is on a different filesystem')
        with tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
            with local.open('rb') as source:
                shutil.copyfileobj(source, tmp, 4 << 20)
            tmp.flush()
            os.fsync(tmp.fileno())
            if not valid(Path(tmp.name), digest):
                raise ValueError('Staged copy failed SHA-256 verification')
            os.link(tmp.name, dest)
    elif not valid(dest, digest):
        raise ValueError('Offload checksum mismatch; refusing to overwrite or load')
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mount', type=Path)
    parser.add_argument('--model', choices=['qwen4','compact'], default='qwen4')
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--stage', action='store_true')
    options.add_argument('--fallback', action='store_true')
    args = parser.parse_args()
    try:
        print(select(**vars(args)))
    except (ValueError, OSError) as error:
        parser.error(str(error))
