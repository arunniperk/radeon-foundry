"""Print a public-safe metrics table from one local regression results.json."""
import argparse
import json
import math
from pathlib import Path


MODELS = ('qwen4', 'qwen38', 'gemma', 'compact', 'inkling', 'glimmer', 'bolt')


def number(value, *, positive=False):
    if (type(value) not in (int, float) or not 0 <= value <= 1e9
            or not math.isfinite(value) or (positive and value == 0)):
        raise ValueError('Invalid measurement')
    return value


def report(results):
    if not isinstance(results, dict) or not results or results.keys() - set(MODELS):
        raise ValueError('Expected a regression results object with known profiles')
    lines = ['| Profile | Decode tok/s | Peak board MiB | Trial mean W |',
             '|---|---:|---:|---:|']
    for model in MODELS:
        if model not in results:
            continue
        row = results[model]
        if not isinstance(row, dict):
            raise ValueError('Invalid profile result')
        if 'error' in row:
            lines.append(f'| {model} | Failed | — | — |')
            continue
        rate = number(row['decode_tok_s'], positive=True)
        peak = number(row['board_peak_mib'], positive=True)
        power = row.get('whole_trial', {}).get('power_w', {}).get('mean')
        watts = '—' if power is None else f'{number(power):.1f}'
        lines.append(f'| {model} | {rate:.2f} | {peak:.0f} | {watts} |')
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    args = parser.parse_args()
    try:
        print(report(json.loads(args.results.read_text(encoding='utf-8'))))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        parser.error('Cannot read valid regression results. Check the file and measurements.')
