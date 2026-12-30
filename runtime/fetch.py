"""Read the two pinned manifests. All paths are relative to the checkout."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
MODELS = ('qwen4', 'inkling', 'gemma', 'qwen38', 'compact', 'glimmer')
REFERENCES = ('smol', 'qwen05', 'qwen17')


def records(kind, model):
    if model in REFERENCES:
        if kind == 'models':
            kind = 'reference'
        elif kind == 'engines':
            model = 'gemma'  # Only its pinned llama.cpp archive, never its weights.
    for line in (ROOT / (kind + '.tsv')).read_text().splitlines():
        keys, digest, dest, url = line.split('\t')
        if model != 'all' and model not in keys.split(','):
            continue
        path = Path(dest)
        if (path.parts[0] not in ('src', 'build', 'models') or '..' in path.parts
                or not re.fullmatch('[0-9a-f]{64}', digest)
                or not url.startswith(('https://huggingface.co/', 'https://github.com/',
                                       'https://codeload.github.com/'))):
            raise ValueError(line)
        yield path, digest, url


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == digest


def download(path, digest, url):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    if path.exists():
        if not valid(path, digest):
            raise SystemExit(f'SHA-256 mismatch: {path}. Move it aside before retrying.')
        return
    if not valid(part, digest):
        subprocess.run(['curl', '-q', '-fL', '--proto', '=https', '--retry', '4',
                        '--continue-at', '-', '--output', part, url], check=True)
        if not valid(part, digest):
            raise SystemExit(f'SHA-256 mismatch: {part}. Check the source and remove the partial file.')
    part.replace(path)


def ensure_strata_link(dest):
    if not dest.name.startswith('Strata-'):
        return
    link = dest.parent / 'strata-current'
    if link.is_symlink() and link.resolve() == dest.resolve():
        return
    if link.exists() or link.is_symlink():
        raise SystemExit(f'Refusing to replace {link}; check its target before retrying.')
    link.symlink_to(dest.name, target_is_directory=True)


def unpack(archive, dest, digest):
    marker = '.foundry-source'
    if dest.exists():
        if (dest / marker).is_file() and (dest / marker).read_text() == digest:
            ensure_strata_link(dest)
            return
        raise SystemExit(f'Refusing to overwrite {dest}; move it aside first.')
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter='data')
        entries = list(Path(tmp).iterdir())
        root = entries[0] if len(entries) == 1 and entries[0].is_dir() else Path(tmp)
        if dest.name == 'qwen38-engine' and not (root / 'strata').is_file():
            raise SystemExit('Unexpected Strata engine archive layout')
        (root / marker).write_text(digest)
        root.rename(dest)
    ensure_strata_link(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=(*MODELS, *REFERENCES, 'all'))
    parser.add_argument('action', choices=['plan', 'engines', 'models', 'verify'])
    args = parser.parse_args()
    os.chdir(ROOT)
    for kind in ('engines', 'models'):
        if args.action not in ('plan', 'verify', kind):
            continue
        for dest, digest, url in records(kind, args.model):
            print(dest, flush=True)
            if args.action == 'plan':
                print(' ', url)
                continue
            path = Path('.cache') / (digest + '.tar.gz') if kind == 'engines' else dest
            if args.action == 'verify':
                if not valid(path, digest):
                    raise SystemExit(f'Missing or corrupt: {path}')
                continue
            download(path, digest, url)
            if kind == 'engines':
                unpack(path, dest, digest)


if __name__ == '__main__':
    main()
