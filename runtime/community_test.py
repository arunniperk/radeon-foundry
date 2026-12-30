"""Fixed HIP, optimized or sustained local testing. No uploads or driver changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import time

import fetch
import gpu_devices
import reference
from compatibility import public_report
from gpu_inventory import inventory
from reference_bench import trial

TIERS = {'quick': ('smol', 1, 1024), 'basic': ('qwen05', 3, 1536),
         'standard': ('qwen17', 3, 3072), 'extended': ('qwen17', 10, 3072)}


def select(cards, external, floor):
    candidates = cards if external else [c for c in cards if gpu_devices.reference(c)]
    if len(candidates) != 1:
        raise SystemExit('Need one validated RX 9070 XT, or one AMD GPU with --server. Try hardware first.')
    card = candidates[0]
    if card['driver'] != 'amdgpu' or not card['gfx'] or not card['render_node']:
        raise SystemExit('Missing AMDGPU, KFD architecture or render node.')
    if (card['free_vram_bytes'] or 0) < floor * 1024**2:
        raise SystemExit(f'Need at least {floor} MiB reported free VRAM for this test.')
    return card


def placement(text, pci):
    layers = re.search(r'offloaded (\d+)/(\d+) layers to GPU', text)
    if (not layers or int(layers[1]) != int(layers[2]) or int(layers[1]) == 0
            or not any('using device ROCm0' in line and f'({pci})' in line for line in text.splitlines())
            or not re.search(r'flash_attn\s+= disabled', text)
            or not re.search(r'n_ubatch\s+= 512\b', text)):
        raise SystemExit('Cannot confirm selected GPU, full placement and baseline settings. No score recorded.')
    return int(layers[1])


def fingerprint(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tier', choices=(*TIERS, 'hardware','optimized','stability'))
    parser.add_argument('--model', choices=('auto',*fetch.REFERENCES),default='auto')
    parser.add_argument('--backend', choices=('auto','hip','vulkan'),default='auto')
    parser.add_argument('--vulkan-server',type=Path)
    parser.add_argument('--minutes',type=int,choices=(15,30,60))
    parser.add_argument('--shared',action='store_true')
    parser.add_argument('--mobile',action='store_true')
    parser.add_argument('--server', type=Path, help='experimental: use a trusted, compatible HIP llama-server executable')
    parser.add_argument('--offline', action='store_true', help='never offer installation or downloads')
    args = parser.parse_args()
    cards = inventory()
    if args.tier == 'hardware':
        print(json.dumps([public_report(c) for c in cards], indent=2))
        return
    if os.geteuid() == 0:
        parser.error('Run as a normal user.')
    if args.tier in ('optimized','stability'):
        from adaptive_run import run
        if args.minutes and args.tier!='stability':
            parser.error('--minutes requires stability')
        return run(cards,args)
    if args.minutes or args.mobile or args.shared or args.vulkan_server or args.model!='auto' or args.backend!='auto':
        parser.error('Adaptive settings require optimized or stability')
    key, count, floor = TIERS[args.tier]
    external = args.server is not None
    server = args.server.resolve() if external else reference.SERVER
    card = select(cards, external, floor)
    print(f"{args.tier}: {key}, {count} launch(es), {card['gfx']}, 4096 context, 512 output tokens", flush=True)
    (model, digest, _), = fetch.records('reference', key)
    if external and (not server.is_file() or not os.access(server, os.X_OK)):
        parser.error('Supply the path to an executable HIP server.')
    if not server.is_file() or not model.is_file():
        if args.offline:
            parser.error(f'Missing local engine or model for {key}. Offline mode stopped.')
        subprocess.run(['./setup.sh', 'downloads', key] if external else ['./setup.sh', key], check=True)
    if not fetch.valid(model, digest):
        raise SystemExit('Missing or corrupt reference model.')
    if not external:
        os.environ['ROCR_VISIBLE_DEVICES'] = gpu_devices.hip_id()
    elif os.getenv('HSA_OVERRIDE_GFX_VERSION'):
        parser.error('Remove the GFX override before community testing.')
    command = reference.command(key, server, external, 'baseline')
    directory = Path('logs') / f'community-{time.time_ns()}'
    directory.mkdir(parents=True, mode=0o700)
    print(f'Local test directory: {directory}', flush=True)
    rows = []
    for i in range(count):
        if select(inventory(), external, floor)['pci'] != card['pci']:
            raise SystemExit('GPU selection changed.')
        path = directory / f'run-{i+1}.json'
        raw = trial(key, 'baseline', path, command=command)
        layers = placement(path.with_suffix('.log').read_text(errors='replace'), card['pci'])
        rows.append(dict(layers=layers, **{k:raw[k] for k in ('predicted_ms','predicted_n','decode_tps',
                                                               'prompt_ms','prompt_n','exact_answer')}))
    rate = statistics.median(r['decode_tps'] for r in rows)
    exact = sum(r['exact_answer'] for r in rows)
    report = dict(protocol='rf-reference-512-v1', tier=args.tier, model=key, model_sha256=digest,
                  hardware=public_report(card), engine_sha256=fingerprint(server), external_server=external,
                  median_decode_tps=rate, runs=rows)
    (directory/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    summary = (f'## Radeon Foundry · {args.tier}\n\n{key} · {card["gfx"]} · HIP · Q4_K_M · 4096 context · '
               f'{count} × 512 tokens · full GPU offload\n\nMedian decode: **{rate:.2f} tokens/s**. '
               f'Exact number: {exact}/{count}.\n\n')
    if external:
        summary += 'Experimental user-supplied engine. Independent review required.\n'
    (directory/'report.md').write_text(summary)
    print(summary, 'Local only. Review report.json and report.md before sharing; keep engine logs private.')


if __name__ == '__main__':
    main()
