"""Recompute the published means from the sanitized trial records."""
import json
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
for model, order, expected in [
    ('qwen38', 'base embed pool pool embed base', {'base': 80.10, 'embed': 80.65, 'pool': 82.75}),
    ('gemma', 'control adapt4 adapt4 control', {'control': 193.56, 'adapt4': 211.01}),
    ('qwen4', 'learned base base learned base learned learned base', {'base': 160.60, 'learned': 178.10}),
]:
    rates = {name: [] for name in expected}
    for index, name in enumerate(order.split(), 1):
        path = root / model / f'{index:02d}-{name}.json'
        record = json.loads(path.read_text())
        rows = record['results']
        if [r['task'] for r in rows] != ['count', 'python', 'math', 'recall', 'warm', 'adventure']:
            raise SystemExit(f'Unexpected task sequence: {path}')
        if not all(r['check'] is True and r['finish'] == 'stop' for r in rows[:5]):
            raise SystemExit(f'Failed short check: {path}')
        if rows[-1]['tokens'] != 1024 or not record['engine_excerpt']:
            raise SystemExit(f'Incomplete record: {path}')
        rates[name].append(rows[-1]['decode_tok_s'])
    for name, values in rates.items():
        result = round(mean(values), 2)
        print(f'{model} {name}: {len(values)} runs, {result:.2f} tok/s')
        if result != expected[name]:
            raise SystemExit('Mean differs from published value')
