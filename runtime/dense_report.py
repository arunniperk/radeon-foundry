"""Check kernel-only A/B results. Do not copy generated responses into the summary."""
import json
from pathlib import Path
import sys

from speed_gate import screen


def compare(runs):
    if len(runs) != 2:
        raise ValueError('Expected a control and a candidate')
    rates = []
    for rows in runs:
        if len(rows) != 9 or any(r['check'] is not True for r in rows[:-1]):
            raise ValueError('Incomplete checks')
        for name, i in [('adventure', 8), ('sqlite', 5)]:
            if rows[i]['task'] != name or rows[i]['tokens'] != 1024:
                raise ValueError('Incomplete decode')
            rates.append(rows[i]['decode_tok_s'])
    control, trial, gain, _ = screen(*rates)
    gains = dict(pooled=(control,trial), adventure=(rates[0],rates[2]), sqlite=(rates[1],rates[3]))
    keep = [name for name,(a,b) in gains.items() if b > a * 1.02]
    changed = [a['task'] for a, b in zip(*runs) if a['task'] != b['task'] or
               a['response'] != b['response'] or a['tokens'] != b['tokens']]
    different = [a['task'] for a,b in zip(*runs) if a['task'] not in ('adventure','sqlite')
                 and a['response'].get('content') != b['response'].get('content')]
    return dict(control=round(control, 2), candidate=round(trial, 2),
                gain_pct=round(gain, 2), changed=changed, rates=rates,
                keep=keep, different_answers=different,
                qualify='pooled' in keep and rates[2] > 174.07*1.02 and not changed)


def report(path, keys=('0','1')):
    folder, *lines = path.read_text().splitlines()
    directory = Path(folder)
    if list(directory.glob('*.guard')) or len(lines) != 2:
        raise ValueError('Board guard or incomplete trial')
    runs = {}
    for i, line in enumerate(lines):
        key, _, _, _, peak, result = line.split()
        sensors = json.loads((directory/f'{i}-sensors.json').read_text())
        if key not in keys or key in runs or not 0 < int(peak) <= 15850 or not sensors or any(
                len(sample) != 4 or not all(0 < t < 100 for t in sample[2:]) for sample in sensors):
            raise ValueError('Invalid order or unsafe readings')
        runs[key] = json.loads(Path(result).read_text())['results']
    return compare([runs[k] for k in keys])


if __name__ == '__main__':
    for item in sys.argv[1:]:
        print(item, json.dumps(report(Path(item))))
