"""Rebuild the v0.5 download catalog offline on the reference workstation."""
import hashlib
import json
from pathlib import Path

import cascade

ROOT = Path(__file__).resolve().parent
MODELS = Path.home() / 'Models'
NAMES = {
    'qwen4-35b': 'Qwen4 35B A3B',
    'inkling-2-mini': 'Inkling 2 Mini',
    'gemma4-26b': 'Gemma 4 26B A4B',
    cascade.ID: cascade.NAME,
    'qwen38-122b': 'Qwen3.8 Flash Next 122B',
    'muse-glimmer-30b': 'Muse Glimmer 1.5 30B',
    'mistral5-nano-95b': 'Mistral 5 Nano 95B',
}
SOURCES = {
    'qwen4': ('qwen4-35b', 'models/', 'Qwen4-35B/STQ'),
    'inkling': ('inkling-2-mini', 'models/', 'Inkling-2-Mini'),
    'gemma': ('gemma4-26b', 'models/gemma/', 'Gemma-4-26B'),
    'qwen38': ('qwen38-122b', 'models/qwen38/', 'Qwen3.8-Flash-Next-122B'),
    'glimmer': ('muse-glimmer-30b', 'models/glimmer-exl3/', 'Muse-Glimmer-1.5-30B/EXL3'),
}


def build():
    specs = json.loads((ROOT / '../rf-core/models.json').read_text())
    catalog = {key: dict(name=NAMES[key], format=spec['format'], files=[])
               for key, spec in specs.items()}
    sizes = {digest: int(size) for digest, size in
             (line.split() for line in (ROOT / 'download-sizes.tsv').read_text().splitlines())}

    def add(key, path, url, digest, size):
        local = MODELS / path
        if local.stat().st_size != size:
            raise ValueError(f'Wrong installed size: {path}')
        if size < 64 * 1024**2 and hashlib.sha256(local.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Wrong ancillary file digest: {path}')
        catalog[key]['files'].append(dict(url=url, sha256=digest, size=size, path=str(path)))

    for line in (ROOT / 'models.tsv').read_text().splitlines():
        group, digest, source, url = line.split('\t')
        if group not in SOURCES:
            continue
        key, prefix, directory = SOURCES[group]
        relative = Path(source).relative_to(prefix)
        if relative.parent == Path('inkling-dspark'):
            relative = Path('DSpark') / relative.name
        add(key, Path(directory) / relative, url, digest, sizes[digest])

    # POST-04.md pins both repositories. The BF16 draft.gguf is built locally.
    base = 'https://huggingface.co/Xylolabs/Nemotron-Labs-Cascade-3-30B-A3B-GGUF/resolve/b96292abb569729142af5504535edee968a87f36/'
    add(cascade.ID, Path(cascade.FOLDER) / cascade.FILE, base + cascade.FILE,
        cascade.SHA256, cascade.SIZE)
    draft = 'https://huggingface.co/leventct/Nemotron-Labs-Cascade-3-30B-A3B-DFlash2/resolve/1f5c1ff56801b2048ac8dbaecb8d7981dc857400/'
    for name, digest, size in [
        ('config.json', '1b4840aef864b63ba848f1c5cbbde44f5b3a12072d1e81b2d24b7b914ed1bafd', 1850),
        ('model.safetensors', '79bee6fb7c61b70ca9e0ed567c51ff217325c29df36a0f5e80062f97f6c77590', 1056256072),
    ]:
        add(cascade.ID, Path(cascade.FOLDER) / 'DFlash2' / name, draft + name, digest, size)

    # The compact TSV rows are a different pack. Use exl-packs.py's SC2.60 revision.
    key = 'mistral5-nano-95b'
    folder = Path(specs[key]['weights'][0]).parent
    manifest = ROOT.parent / f'rf-digest-{folder.name}.json'
    base = 'https://huggingface.co/turboderp/NemoChonk-Nano-95B-A7B-Preview-exl3/resolve/e92fe3db7ecb052d952d619c8f533dbe530f6a40/'
    for name, digest in sorted(json.loads(manifest.read_text()).items()):
        path = folder / name
        add(key, path, base + name, digest, sizes.get(digest, (MODELS / path).stat().st_size))
    return catalog


if __name__ == '__main__':
    (ROOT / 'model_catalog05.json').write_text(json.dumps(build(), indent=2) + '\n')
