"""Recompute changing-prompt decode rates and audit sustained decisions offline."""
import json
import math
from pathlib import Path
import statistics

from desktop_policy import EXPERIMENTAL
from muse100 import qualify


def check(row):
    rates = row['rates']
    if (len(rates) != row['replies'] or len(rates) < 5 or row['tokens_per_reply'] != 1024
            or not all(0 < x < 10000 for x in rates) or not 0 < row['seconds'] < 600
            or not 0 < row['peak_mib'] <= 15850 or not 0 < row['hot_c'] < 100):
        raise ValueError('Invalid measurement or board telemetry')
    n = len(rates) // 3
    change = 100 * (statistics.harmonic_mean(rates[-n:]) / statistics.harmonic_mean(rates[:n]) - 1)
    stable = change >= -5 and not row['growth'] and row['trend'] in ('transient', 'bounded')
    if (not math.isclose(statistics.harmonic_mean(rates), row['pooled_tps'])
            or not math.isclose(change, row['rate_change_pct'], abs_tol=1e-8)
            or stable != row['stable']):
        raise ValueError('Rate or stability mismatch: ' + row['variant'])


def audit(data):
    summary = {}
    for name, trial in data.items():
        if name == 'order05':  # Additional acceptance analysis of existing runs.
            continue
        rows = trial.get('screen') or trial['launches']
        model = rows[0]['model']
        record = summary.setdefault(model, dict(v03=EXPERIMENTAL[model], launches=0,
                                                 replies=0, fastest_screen=0, qualified=[]))
        if trial.get('v03', record['v03']) != record['v03']:
            raise ValueError('Reference changed: ' + name)
        record['fastest_screen'] = max(record['fastest_screen'], *(r['pooled_tps'] for r in rows))
        groups = [rows]
        if 'confirmation' in trial:
            pair = trial['confirmation']
            runs = pair['launches']
            if runs[1]['variant'] not in {r['variant'] for r in rows}:
                raise ValueError('Confirmation missing screen')
            decision = qualify(runs, model)
            if any(decision[k] != pair[k] for k in ('eligible', 'sustained', 'idle_matched', 'v03', 'gains')):
                raise ValueError('Confirmation mismatch: ' + name)
            if decision['eligible']:
                record['qualified'].append(runs[1]['variant'])
            groups.append(runs)
        for batch in groups:
            for row in batch:
                if row['model'] != model:
                    raise ValueError('Mixed models: ' + name)
                check(row)
                record['launches'] += 1
                record['replies'] += row['replies']
    return summary


if __name__ == '__main__':
    path = Path(__file__).parents[1] / 'evidence' / 'target100.json'
    print(json.dumps(audit(json.loads(path.read_text())), indent=2, allow_nan=False))
