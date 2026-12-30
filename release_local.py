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
VERSION = '0.5'
PREFIX = f'RadeonFoundry-{VERSION}'
MANIFESTS = {'rf-core/engines.json', 'rf-core/models.json'}
REQUIRED = MANIFESTS | {
    'check_clients05.py', 'speed200.py', 'test_speed200.py', 'TEMPEST05.md', 'tempest05.py',
    'profiles05.py','upstream05.py','test_upstream05.py',
    'check_laptop05.py', 'readiness05.py', 'evidence/readiness05.json', 'check_qwen03.py',
    'design-lab/package-lock.json', 'design-lab/main.cjs', 'design-lab/preload.cjs',
    'design-lab/app.jsx', 'design-lab/style.css', 'design-lab/make.sh',
    'control-center/Cargo.lock', 'control-center/Cargo.toml', 'control-center/src/main.rs',
    'laptop_api.py', 'test_laptop05.py', 'LAPTOP-05.md', 'clean_setup05.py', 'test_clean_setup05.py',
    'control-center/src/v2.rs', 'desktop05.sh', 'design-lab/fake-core.cjs', 'design-lab/client.test.cjs',
    'model_catalog05.json', 'downloads05.py', 'engine_setup05.py', 'core05.sh',
    'start_core05.py', 'DOWNLOADS-05.md', 'control-center/src/downloads.rs',
    'VERSION', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'RELEASE-05.md',
    'rf-core/Cargo.toml', 'rf-core/Cargo.lock', 'rf-core/PROVENANCE.md',
    'rf-core/src/main.rs', 'rf-core/src/hardware.rs', 'control-center/src/service.rs',
    'rf-core/src/contracts.rs', 'check_core05.py', 'auto_resources.py', 'calibrate05.py',
    'rf-core/desktop/service/foundry.py', 'rf-core/desktop/service/telemetry.py',
    'rf-core/desktop/routing05.py', 'rf-core/desktop/valinor05.py',
    'rf-core/desktop/test_routing05.py', 'rf-core/desktop/test_valinor05.py',
    'rf-core/desktop/service/test_service.py', 'evidence/recheck1536.json',
}
def location(name):
    if '/' not in name:
        if name.startswith('test_'):return 'tests/'+name
        if name.endswith(('.py','.json')):return 'runtime/'+name
        if name.endswith('.md') and name!='THIRD_PARTY_NOTICES.md':return 'docs/'+name
    return name

REQUIRED = {location(name) for name in REQUIRED} | {'tests/__init__.py','docs/README.md','docs/RELEASE-NOTES-0.5.md'}
# Existing public reports and test inputs only. New evidence requires review.
PUBLIC_EVIDENCE = {'evidence/' + name for name in (
    'reference/README.md reference/runs.json final-04.json inkling-sustain.json readiness05.json qwen03.json restored05.json rdna05.json target100.json k384.json r691.json '
    'context05.json replay05.json confirm05.json stability05.json floor05.json replies05.json worker05.json kv-screen.json nemo312.json recheck1536.json valinor-cascade.json '
    'valinor-initial.json valinor-mtp.json valinor-pairs.json dory05.json tempest05.json desktop05.json '
    'rx9070xt/README.md rx9070xt/SHA256SUMS rx9070xt/replay.py rx9070xt/verify.py'
).split()}
for group, labels in {
    'bolt': 'depth4 depth2 depth0 depth0 depth2 depth4',
    'compact': 'stock 1024 2048 2048 1024 stock',
    'gemma': 'control adapt4 adapt4 control',
    'glimmer': 'main dev dev main',
    'inkling': 'depth5 depth6 depth6 depth5',
    'qwen38': 'base embed pool pool embed base',
    'qwen4': 'learned base base learned base learned learned base',
}.items():
    PUBLIC_EVIDENCE.update(f'evidence/rx9070xt/{group}/{i:02}-{label}.json'
                           for i, label in enumerate(labels.split(), 1))
for label, count in [('gemma-2304', 2), ('gemma-guard', 1), ('gemma-q8', 3),
                     ('qwen38-4096', 2), ('qwen38-mtp4', 3)]:
    PUBLIC_EVIDENCE.update(f'evidence/rx9070xt/repeats/{label}-{i}.json'
                           for i in range(1, count + 1))
EXCLUDED = set('build dist target node_modules __pycache__ logs models tools out '
               'cache venv releases generated secrets credentials'.split())
TEXT = set('.py .md .sh .rs .toml .tsv .svg .patch .txt .jsx .css .cjs .yml .yaml .sha256'.split())
ARTWORK = {'control-center/src/card.rgba', 'control-center/src/mark.rgba',
           'assets/radeon-foundry.png', 'assets/social-preview.png'}
SPECIAL = set('VERSION LICENSE SHA256SUMS .gitignore Cargo.lock package.json package-lock.json '
               'reviewed.json compile-native prepare-kvmem-local prepare-qwen38 build-caldera build-gemma-lds05 '
               'build-glimmer build-ie-eval build-kvmem-local build-llama build-valinor-local build-r691-local build-dory-local build-tempest-local'.split())


def include(name):
    path = PurePosixPath(name)
    if not path.parts or path.is_absolute() or str(path) != name or '\\' in name or ':' in name:
        return False
    for part in path.parts:
        if part.startswith('.') and part not in ('.github', '.gitignore'):
            return False
        if part.lower() in EXCLUDED or re.search(
                r'(^|[._-])(secrets?|credentials?|tokens?|passwords?|private|keys?|api[_-]?keys?|'
                r'auth|cookies?|id_rsa|id_ed25519|pem|p12|pfx)([._-]|$)',
                part, re.I):
            return False
    if path.parts[0].lower() == 'evidence':
        return name in PUBLIC_EVIDENCE
    if len(path.parts) > 1 and path.parts[0] not in {
            '.github', 'assets', 'control-center', 'design-lab', 'fixtures', 'rf-core', 'studio',
            'docs','scripts','runtime','tests','packaging'}:
        return False
    return (name in MANIFESTS or name in ARTWORK or path.name in SPECIAL or
            path.suffix in TEXT or name in {'runtime/dory_parity05.cpp','runtime/mmcut.cpp','runtime/gemma_worker05.cpp','runtime/build-gemma-worker05','runtime/kv_vocab.cpp', 'fixtures/calibration115.json','runtime/model_catalog05.json'})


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
        if re.search(rb'''(?i)\b(?:api[_-]?key|access[_-]?token|password|client[_-]?secret)['"]?'''
                     rb'''\s*[:=]\s*['"]?[\w./+=-]{8,}|\bBearer\s+[\w./+=-]{16,}|'''
                     rb'\b(?:ghp_|github_pat_|hf_|sk-)[\w-]{20,}', data):
            raise ValueError(f'Possible credential in {name}')
        yield name, int(mode, 8), data


def check_archive(archive, directory):
    with ZipFile(archive) as z:
        z.extractall(directory)
        for entry in z.infolist():
            (directory / entry.filename).chmod((entry.external_attr >> 16) & 0o777)
    source = directory / PREFIX
    if not any(source.glob('tests/test_*.py')):
        raise ValueError('Missing source tests')
    missing = sorted(name for name in REQUIRED if not (source / name).is_file())
    if missing:
        raise ValueError('Missing release inputs: ' + ', '.join(missing))
    desktop = source / 'rf-core/desktop'
    for suite in (source, desktop, desktop / 'service'):
        with TemporaryDirectory(dir=directory) as home:
            subprocess.run([sys.executable, '-I', '-S', '-B', '-m', 'unittest', 'discover'],
                           cwd=suite, check=True, timeout=180,
                           env={'PATH': os.defpath, 'HOME': home, 'TMPDIR': home,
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
