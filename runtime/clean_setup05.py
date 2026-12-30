"""Offline first-install check. Run as a standalone process (patches process globals).

Real installer, cached archive unpacking, model file publication and receipts.
Tiny synthetic sources/weights, stub builds and sparse conversion outputs. No GPU.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import downloads05 as downloads
import engine_setup05 as setup


BUILDS = {
    ('build-llama',): 'llama.cpp', ('build-llama', 'boosts'): 'RDNA Boosts / llama.cpp',
    ('build-caldera',): 'Caldera / Basalt', ('build-ie-eval',): 'SaloQT / rdna4-amd-infer',
    ('build-valinor',): 'Valinor', ('build-glimmer',): 'ExLlamaV3 / TabbyAPI',
}


def artifact(path, size=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('wb') as stream:
        stream.truncate(size)
    path.chmod(0o700)


def unpack_fixtures(base, run):
    # Preserve the selected targets and URLs, substituting only archive bytes and hashes.
    manifest = base/'engines.tsv'
    rows = []
    for line in manifest.read_text().splitlines():
        groups, _, target, url = line.split('\t')
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            source = Path(tmp)/'source'
            artifact(source/'fixture')
            if 'qwen38' in groups.split(','):
                prefix = 'src/strata-current' if target.startswith('src/') else target
                for file in setup.ENGINES['Strata'][1]:
                    if file.startswith(prefix+'/'):
                        artifact(source/Path(file).relative_to(prefix))
            archive = Path(tmp)/'fixture.tar.gz'
            with tarfile.open(archive, 'w:gz') as tar:
                tar.add(source, arcname='source')
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            archive.replace(base/'.cache'/(digest+'.tar.gz'))
            rows.append('\t'.join((groups, digest, target, url))+'\n')
    manifest.write_text(''.join(rows))
    # PATH is empty: even a cache miss cannot invoke curl.
    run(base, sys.executable, '-IB', 'fetch.py', 'all', 'engines')


def check(key):
    catalog = json.loads((setup.SOURCE/'model_catalog05.json').read_text())
    payloads = {}
    for entry in catalog.values():
        for item in entry['files']:
            data = item['path'].encode()
            payloads[item['url']] = data
            item.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    commands, transfers = [], []
    real_run = setup._run
    convert = setup._convert

    def transfer(args, **kwargs):
        if args[0] != 'curl':
            raise AssertionError(args)
        transfers.append(args[-1])
        Path(args[args.index('--output')+1]).write_bytes(payloads[args[-1]])

    def fixture_convert(dest, size, writer, digest=None):
        if digest is not None:  # Cascade: substitute a one-byte draft and its matching digest.
            size, digest = 1, hashlib.sha256(b'\0').hexdigest()
        convert(dest, size, writer, digest)

    def command(base, *args):
        commands.append(args)
        if args[-1] == 'native-python.txt':
            for file in setup.NATIVE:
                artifact(base/file)
        elif args == (setup.PY, 'fetch.py', 'all', 'engines'):
            unpack_fixtures(base, real_run)
        elif args[:2] == ('bash', 'prepare-qwen38'):
            folder = base/'models/qwen38'
            stage = args[2]
            files = {'pack/index.txt': 1, 'pack/tokenizer/vocab.json': 1,
                     'pack/tokenizer/chat_template.jinja': 1, 'mtp/mtp-q2_0.gguf': 889017216,
                     'mtp/rt/dense.txt': 1}
            files.update({str(Path(p).relative_to(setup.Q38)): n for p, n in downloads.PREPARED[key].items() if n})
            for file, size in files.items():
                if file.startswith('pack/' if stage == 'model' else 'mtp/'):
                    artifact(folder/file, size)
            (folder/('.'+stage+'-ready')).touch()
        elif args[0] == 'bash':
            for file in setup.ENGINES[BUILDS[args[1:]]][1]:
                artifact(base/file)
        elif args[1].endswith('inkling2_dspark_convert.py'):
            artifact(args[4], 204662656)
        elif args[1].endswith('inkling2_requant.py'):
            artifact(args[args.index('--out')+1], 12344518624)
        elif args[1].endswith(setup.CONVERTER):
            artifact(args[-1])

    draft = setup.cascade.FOLDER+'/DFlash2/draft.gguf'
    with tempfile.TemporaryDirectory() as tmp, \
            patch.dict(os.environ, {'HOME': tmp, 'PATH': ''}, clear=True), \
            patch.object(setup.os, 'geteuid', return_value=1000), \
            patch.object(setup.shutil, 'which', return_value='fixture') as which, \
            patch.object(setup.shutil, 'disk_usage') as usage, \
            patch.object(setup, '_run', command), patch.object(setup, '_convert', fixture_convert), \
            patch.object(downloads, 'subprocess', SimpleNamespace(run=transfer, CalledProcessError=subprocess.CalledProcessError)), \
            patch.dict(downloads.PREPARED, {setup.cascade.ID: {draft: 1}}):
        usage.return_value.free = 100*1024**3  # Logical sparse sizes only.
        root, state = Path.home()/'RadeonFoundry', Path.home()/'state'
        state.mkdir()
        runtime = setup.runtime(root)

        def manager():
            return downloads.Manager(root, state, catalog, catalog, setup)

        def run(worker, selection):
            worker.run(selection)
            if worker.error:
                raise AssertionError(worker.error)

        worker = manager()
        run(worker, 'engines')
        if commands or transfers or root.exists() or worker.models.exists():
            raise AssertionError('Empty startup performed installation work')
        run(worker, key)
        expected = set(downloads.PAIRS[key])
        ready = {row['name'] for row in setup.inspect(root) if row['ready']}
        if ready != expected or not worker.info(key)['ready']:
            raise AssertionError((key, ready, expected))
        if transfers != [item['url'] for item in catalog[key]['files']]:
            raise AssertionError('Unexpected model transfers')
        for name in ready:
            if not setup._ready(runtime, setup.ENGINES[name][1]):
                raise AssertionError(name)
        before = len(commands), len(transfers)
        restarted = manager()
        if not restarted.info(key)['ready']:
            raise AssertionError('Receipt did not survive restart')
        run(restarted, 'engines')
        run(restarted, key)
        if before != (len(commands), len(transfers)):
            raise AssertionError('Repeated setup work')
        return dict(model=key, files=len(transfers), engines=sorted(ready),
                    prerequisites=[call.args[0] for call in which.call_args_list],
                    sdk=('tools/hip/bin/rocm-sdk', 'init') in commands,
                    archives=[line.split('\t')[2] for line in (runtime/'install/engines.tsv').read_text().splitlines()])


if __name__ == '__main__':
    for model in downloads.PAIRS:
        print(json.dumps(check(model)))
