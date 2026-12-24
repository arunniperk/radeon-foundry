"""Browse pinned downloads offline. Never unpack or run downloaded files."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import fetch

NAMES = dict(smol='SmolLM2 135M Instruct', qwen05='Qwen2.5 0.5B Instruct',
             qwen17='Qwen3 1.7B', inkling='Inkling 2 Mini', gemma='Gemma 4 26B',
             glimmer='Muse Glimmer 1.5 30B', qwen4='Qwen4 35B',
             compact='Mistral 5 Nano Compact', qwen38='Qwen3.8 Flash Next 122B')


def size(n):
    for unit, scale in [('GB', 10**9), ('MB', 10**6), ('kB', 1000)]:
        if n >= scale:
            return f'{n / scale:.2f} {unit}'
    return f'{n} B'


def catalog(files=False):
    sizes = dict(line.split() for line in (fetch.ROOT / 'download-sizes.tsv').read_text().splitlines())
    groups = {}
    for key, label in NAMES.items():
        kinds = ('models', 'engines') if key in fetch.MODELS else ('reference',)
        for kind in kinds:
            for dest, digest, url in fetch.records(kind, key):
                engine = kind == 'engines'
                path = Path('.cache') / (digest + '.tar.gz') if engine else dest
                if files:
                    title = str(dest) + (' (archive)' if engine else '')
                    code = digest[:12]
                    # Identical licenses can be required at different destinations.
                    suffix = 1
                    while (code, title) not in groups and any(k == code for k, _ in groups):
                        suffix += 1
                        code = f'{digest[:12]}-{suffix}'
                else:
                    code = key + ('-engine' if engine else '')
                    title = label + {'engines': ' engine archives', 'models': ' model files',
                                     'reference': ' Q4_K_M reference'}[kind]
                rows = groups.setdefault((code, title), [])
                if not files or not rows:
                    rows.append((int(sizes[digest]), path, digest, url))
    return sorted((sum(r[0] for r in rows), code, title, sorted(rows))
                  for (code, title), rows in groups.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--files', action='store_true', help='select individual files by digest prefix')
    parser.add_argument('selection', nargs='?')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--plan', action='store_true')
    actions.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    os.chdir(fetch.ROOT)
    entries = catalog(args.files)
    choice = args.selection
    if not choice:
        print(' 0  hardware             0 B  Local AMD inventory')
        for i, (total, key, title, rows) in enumerate(entries, 1):
            print(f'{i:2}  {key:15} {size(total):>9}  {title}')
        print('Full file sizes. Engines, dependencies, Qwen3.8 MTP and prepared copies are separate.')
        print('Bolt: local files only (see BOLT.md). Use --files for individual downloads.')
        if args.plan or not sys.stdin.isatty():
            return
        choice = input('Number or key (Enter to quit): ').strip()
        if not choice:
            return
    if choice in ('hardware', '0'):
        if not args.plan:
            raise SystemExit(subprocess.call(['bash', 'detect-amd.sh']))
        return
    for i, (total, key, title, rows) in enumerate(entries, 1):
        if choice in (key, str(i)):
            break
    else:
        parser.error('Unknown selection; use --plan to list choices.')
    print(f'{title}: {size(total)} ({total:,} bytes)')
    for n, path, digest, url in rows:
        print(f'{size(n):>10}  {path}\n  {url}')
    if args.plan:
        return
    if not args.verify:
        if os.geteuid() == 0:
            parser.error('Download as a normal user.')
        if input('Accept upstream terms and download missing files? [y/N] ').strip().lower() != 'y':
            print('Cancelled.')
            return
    for _, path, digest, url in rows:
        if args.verify:
            if not fetch.valid(path, digest):
                raise SystemExit(f'Missing or corrupt: {path}')
        else:
            fetch.download(path, digest, url)
        print('SHA-256 verified:', path)


if __name__ == '__main__':
    main()
