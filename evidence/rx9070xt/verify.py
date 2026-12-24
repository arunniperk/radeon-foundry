"""Recompute the published means from the sanitized trial records."""
import json
from pathlib import Path
from statistics import mean, median

root = Path(__file__).resolve().parent
for model, order, expected in [
    ('qwen38', 'base embed pool pool embed base', {'base': 80.10, 'embed': 80.65, 'pool': 82.75}),
    ('gemma', 'control adapt4 adapt4 control', {'control': 193.56, 'adapt4': 211.01}),
    ('qwen4', 'learned base base learned base learned learned base', {'base': 160.60, 'learned': 178.10}),
    ('inkling', 'depth5 depth6 depth6 depth5', {'depth5': 168.20, 'depth6': 174.95}),
    ('compact', 'stock 1024 2048 2048 1024 stock', {'stock': 68.80, '1024': 69.05, '2048': 69.30}),
    ('glimmer', 'main dev dev main', {'main': 101.52, 'dev': 101.38}),
    ('bolt', 'depth4 depth2 depth0 depth0 depth2 depth4', {'depth0': 56.57, 'depth2': 75.74, 'depth4': 95.22}),
]:
    rates = {name: [] for name in expected}
    for index, name in enumerate(order.split(), 1):
        path = root / model / f'{index:02d}-{name}.json'
        record = json.loads(path.read_text())
        rows = record['results']
        prefix = 'count python math recall warm '
        sequence = {
            'glimmer': 'warmup math count adventure recall sqlite fixed deep',
            'compact': prefix + 'document adventure',
            'inkling': prefix + 'adventure sqlite exact context',
            'bolt': prefix + 'sqlite adventure' + (' count150 long' if index <= 3 else ''),
        }.get(model, prefix + 'adventure')
        if [r['task'] for r in rows] != sequence.split():
            raise SystemExit(f'Unexpected task sequence: {path}')
        for row in rows:
            task = row['task']
            if task in ('adventure', 'sqlite'):
                if row['tokens'] != 1024 or row['check'] is not None:
                    raise SystemExit(f'Unexpected coding request: {path}')
            elif task == 'count150' and model == 'bolt':
                if row['check'] is not False or row['finish'] != 'length':
                    raise SystemExit(f'Expected the historical truncated count: {path}')
            elif task != 'warmup' and (row['check'] is not True or row['finish'] != 'stop'):
                raise SystemExit(f'Failed check: {path} {task}')
            if 'raw' in row:
                key = {'inkling': 'response_token/s', 'glimmer': 'completion_tokens_per_sec'}.get(model, 'predicted_per_second')
                if row['raw'][key] != row['decode_tok_s']:
                    raise SystemExit(f'Rate mismatch: {path} {task}')
        if not record['engine_excerpt']:
            raise SystemExit(f'Incomplete record: {path}')
        rates[name].append(next(r['decode_tok_s'] for r in rows if r['task'] == 'adventure'))
    for name, values in rates.items():
        result = round(mean(values), 2)
        print(f'{model} {name}: {len(values)} runs, {result:.2f} tok/s')
        if result != expected[name]:
            raise SystemExit('Mean differs from published value')

stability = {
    'gemma-q8': (202.37, dict(GEMMA_ENGINE='boosts-adaptive', GEMMA_MTP='4', GEMMA_KV='q8_0',
                             GEMMA_RESERVE='1536', UBATCH='256', GEMMA_CTX='8192')),
    'qwen38-mtp4': (82.30, dict(QWEN38_CHECKPOINT='4096', QWEN38_CHUNK='4096',
                               QWEN38_RESERVE='1536', DEPTH='4', QWEN38_PMIN='0.5')),
}
for variant, count, expected in [('qwen38-4096', 2, 76.45), ('gemma-guard', 1, 203.56),
                                 ('gemma-2304', 2, 90.41), ('gemma-q8', 3, 202.48),
                                 ('qwen38-mtp4', 3, 82.77)]:
    values = []
    for index in range(1, count + 1):
        path = root / 'repeats' / f'{variant}-{index}.json'
        record = json.loads(path.read_text())
        rows = record['results']
        passed = 0 < record['peak_board_mib'] <= 15850
        if passed != record['guard_pass'] or passed != (variant != 'gemma-guard'):
            raise SystemExit(f'Unexpected memory guard status: {path}')
        if ([r['task'] for r in rows] != 'count python math recall warm adventure'.split()
                or any(r['check'] is not True or r['finish'] != 'stop' for r in rows[:-1])
                or rows[-1]['tokens'] != 1024 or rows[-1]['check'] is not None):
            raise SystemExit(f'Unexpected repeat workload: {path}')
        lines = record['engine_excerpt']
        if variant in stability and (record['options'] != stability[variant][1]
                or not 0 <= record['initial_board_mib'] <= record['peak_board_mib']):
            raise SystemExit(f'Unexpected stability settings: {path}')
        if variant == 'gemma-q8' and ('ROCm_HostMap' in str(lines) or any(
                f'offloaded {n}/{n} layers to GPU' not in str(lines) for n in (31, 5))):
            raise SystemExit(f'Unexpected Q8 placement: {path}')
        if variant.startswith('gemma'):
            if sum('offloaded' in line for line in lines) != 2:
                raise SystemExit(f'Missing target or assistant placement: {path}')
        elif ([r['ok'] for r in record['prefix_probes']] != [True] * 4
              or not any('expert cache auto:' in line for line in lines)):
            raise SystemExit(f'Missing prefix or cache data: {path}')
        values.append(rows[-1]['decode_tok_s'])
    result = round(mean(values), 2)
    if result != expected:
        raise SystemExit(f'Unexpected repeat mean: {variant}')
    print(f'{variant}: {count} runs, {result:.2f} tok/s' + ('' if passed else ' (excluded)'))
    if variant in stability:
        mid = round(median(values), 2)
        if mid != stability[variant][0]:
            raise SystemExit(f'Unexpected median: {variant}')
        print(f'  median: {mid:.2f} tok/s')
