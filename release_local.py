"""Build and offline-test a local RadeonFoundry source ZIP from committed HEAD."""

import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
VERSION = '0.4'
PREFIX = f'RadeonFoundry-{VERSION}'
EXCLUDED = set('build dist target node_modules __pycache__ logs models tools out '
               'cache venv releases generated secrets credentials'.split())
TEXT = set('.py .md .sh .rs .toml .tsv .svg .patch .txt .jsx .css .cjs .yml .yaml .sha256'.split())
ARTWORK = {'control-center/src/card.rgba', 'control-center/src/mark.rgba',
           'assets/radeon-foundry.png', 'assets/social-preview.png'}
SPECIAL = set('VERSION LICENSE SHA256SUMS .gitignore Cargo.lock package.json package-lock.json '
              'reviewed.json compile-native prepare-kvmem-local prepare-qwen38 build-caldera '
              'build-glimmer build-ie-eval build-kvmem-local build-llama'.split())


def include(name):
    path = PurePosixPath(name)
    if path.is_absolute() or str(path) != name or '\\' in name or ':' in name:
        return False
    for part in path.parts:
        if part.startswith('.') and part not in ('.github', '.gitignore'):
            return False
        if part.lower() in EXCLUDED or re.search(
                r'(^|[._-])(secrets?|credentials?|tokens?|passwords?|private|api[_-]?keys?)([._-]|$)',
                part, re.I):
            return False
    return name == 'kv_vocab.cpp' or (path.parts[0] != 'src' and
            (name in ARTWORK or path.name in SPECIAL or path.suffix in TEXT or
             (path.suffix == '.json' and path.parts[0] in ('fixtures', 'evidence'))))


def git(*args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=ROOT,
                                   env={**os.environ, 'GIT_NO_LAZY_FETCH': '1'})


def sources(commit):
    tree = git('ls-tree', '-rz', commit)
    for record in tree.rstrip(b'\0').split(b'\0'):
        meta, name = record.decode().split('\t', 1)
        mode, kind, oid = meta.split()
        if kind != 'blob' or mode not in ('100644', '100755') or not include(name):
            continue
        data = git('cat-file', 'blob', oid)
        if data.startswith(b'version https://git-lfs.github.com/spec/'):
            continue
        if name not in ARTWORK:
            if b'\0' in data:
                continue
            try:
                data.decode('utf-8')
            except UnicodeDecodeError:
                continue
        if re.search(rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----', data):
            raise ValueError(f'Possible private key in {name}')
        yield name, int(mode, 8), data


def check_archive(archive, directory):
    with ZipFile(archive) as z:
        z.extractall(directory)
        for entry in z.infolist():
            (directory / entry.filename).chmod((entry.external_attr >> 16) & 0o777)
    source = directory / PREFIX
    if not any(source.glob('test_*.py')):
        raise ValueError('Missing source tests')
    subprocess.run([sys.executable, '-I', '-S', '-B', '-m', 'unittest', 'discover'],
                   cwd=source, check=True, timeout=180,
                   env={'PATH': os.defpath, 'HOME': str(directory), 'TMPDIR': str(directory),
                        'LC_ALL': 'C', 'ROCR_VISIBLE_DEVICES': '', 'HIP_VISIBLE_DEVICES': ''})


def build(output):
    commit = git('rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    if git('cat-file', 'blob', f'{commit}:VERSION').strip() != VERSION.encode():
        raise ValueError(f'Committed VERSION must be {VERSION} at {commit}')
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        archive = stage / f'{PREFIX}-source.zip'
        with ZipFile(archive, 'x') as z:
            # Stored entries avoid compressor version differences.
            for name, mode, data in sorted(sources(commit)):
                entry = ZipInfo(f'{PREFIX}/{name}', (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = mode << 16
                z.writestr(entry, data)
        check_archive(archive, stage / 'check')
        checksum = stage / (archive.name + '.sha256')
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum.write_bytes(f'{digest}  {archive.name}\n'.encode())
        for file in (archive, checksum):
            file.replace(output / file.name)
    return commit, output / archive.name, output / checksum.name


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'release')
    try:
        print(*build(parser.parse_args().output), sep='\n')
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Release failed: {error}\n')
