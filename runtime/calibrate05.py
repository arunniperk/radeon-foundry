"""Offline recommendation from one private final_workstation.py ctx-* directory.

Legacy reports lack hardware and workload IDs. The caller attests both; only
the greedy-speed benchmark from this producer is supported. Never launch or
emit a command, environment, report path, prompt or response.
"""
import argparse
from fractions import Fraction
from desktop_policy import EXPERIMENTAL
import json
from pathlib import Path
import re
import sys


def require(condition):
    if not condition:
        raise ValueError('Invalid or mismatched calibration evidence')


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}', value))
    return value


def measurement(value, limit):
    require(type(value) in (float, int) and 0 < value <= limit)
    return value


def launch(row, model, hardware, workload):
    require(row['model'] == model and row.get('hardware', hardware) == hardware
            and row.get('workload', workload) == workload and not row.get('error')
            and row['ctx'] == 32768 and row['k'] == 32)
    identifier(row['variant'])
    measurement(row['idle'], measurement(row['peak'], 15850))
    require(measurement(row['hot'], 100) < 100 and row['idle'] < row['peak'])
    if 'runtime' in row:
        runtime = row['runtime']
        require(not runtime['stop_reason'] and runtime['samples'] > 0)
        peak = measurement(runtime['peak_used_mib'], 15850)
        hot = max(measurement(runtime[key], 100) for key in ('peak_memory_c', 'peak_junction_c'))
        require(round(peak, 3) == row['peak'] and hot == row['hot'])
    if 'steady' in row:
        # A separate post-warm-up interval must sit inside the whole-board trace.
        stage = row['steady']
        require('runtime' in row and not stage['stop_reason'] and
                10 <= stage['samples'] <= runtime['samples'] and
                type(stage['sustained_growth']) is bool and
                0 < stage['peak_used_mib'] <= peak and
                0 < stage['peak_memory_c'] <= runtime['peak_memory_c'] and
                0 < stage['peak_junction_c'] <= runtime['peak_junction_c'])
    check = row['check']
    require(check['finish'] == 'stop' and check['answer'].strip() in ('112', '112.'))
    runs = row['runs']
    require(isinstance(runs, list) and len(runs) >= 2)
    prompt = runs[0]['prompt']
    require(type(prompt) is int and 0 < prompt <= 31744)
    require('initial_coding' not in row or 'warm_coding' in row)
    for name in ('initial_coding', 'warm_coding'):
        if name in row:
            require(row[name]['tokens'] == 1024 and row[name]['prompt'] == prompt)
    elapsed = 0
    for run in runs:
        require(run['tokens'] == 1024 and run['prompt'] == prompt and run['finish'] == 'length')
        require(measurement(run['decode'], 10000) < 10000)
        # Exact harmonic mean: a gain of precisely 2% must never round up.
        elapsed += 1 / Fraction(str(run['decode']))
    return len(runs) / elapsed


def _evaluate(rows, model, hardware, workload, control):
    rates = [launch(r, model, hardware, workload) for r in rows]
    a, b, c, d = rows
    for x, y in ((a, d), (b, c)):
        require(isinstance(x['command'], list) and x['command'] and isinstance(x['options'], dict))
        require(all(x[key] == y[key] for key in ('variant', 'options', 'command')))
    require(a['variant'] != b['variant'] and control in (a['variant'], b['variant']))
    require(len({(len(r['runs']), r['runs'][0]['prompt'], 'warm_coding' in r,
                  'initial_coding' in r) for r in rows}) == 1)
    baseline, trial = (0, 1) if a['variant'] == control else (1, 0)
    controls = rates[baseline], rates[3-baseline]
    candidates = rates[trial], rates[3-trial]
    gains = [100 * (y / x - 1) for x, y in zip(controls, candidates)]
    drift = 100 * (max(controls) / min(controls) - 1)
    idle = [r['idle'] for r in rows]
    spread = max(idle) - min(idle)
    reasons = []
    if len({r.get('reserve_mib') for r in rows}) != 1:
        reasons.append('reserve_mismatch')
    require(len({'steady' in r for r in rows}) == 1)
    if any(r.get('steady', r.get('runtime', {})).get('sustained_growth') for r in rows):
        reasons.append('sustained_growth')
    if spread > 128:
        reasons.append('idle_spread')
    if drift > 5:
        reasons.append('control_drift')
    if min(gains) <= 2:
        reasons.append('gain')
    floor = EXPERIMENTAL.get(model)
    if floor is not None and min(candidates) < Fraction(str(floor)):
        reasons.append('below_v03')
    candidate = rows[trial]['variant']
    return dict(model=model, hardware=hardware, workload=workload, ctx=32768,
                baseline_v03_tps=floor, control=control, candidate=candidate, recommended=candidate if not reasons else control,
                reasons=reasons, gains_pct=list(map(float, gains)), control_drift_pct=float(drift),
                idle_spread_mib=spread, peak_mib=max(r['peak'] for r in rows),
                hot_c=max(r['hot'] for r in rows), runs_per_launch=len(a['runs']),
                coding_warmups=sum(name in a for name in ('initial_coding', 'warm_coding')),
                candidate_launch_tps=list(map(float, candidates)),
                control_tps=float(2 / sum(1 / rate for rate in controls)),
                candidate_tps=float(2 / sum(1 / rate for rate in candidates)),
                growth_window='post-warmup' if 'steady' in a else 'whole-launch')


def calibrate(directory, *, model, hardware, workload, control):
    """Read four indexed launch folders; reject malformed or unsafe evidence."""
    for value in (model, hardware, control):
        identifier(value)
    require(workload == 'greedy-speed')
    try:
        paths = sorted(Path(directory).glob('*/report.json'),
                       key=lambda p: int(p.parent.name.rsplit('-', 1)[-1]))
        require(len(paths) == 4)
        rows = [json.loads(p.read_text(encoding='utf-8')) for p in paths]
        # The producer counts all directory entries, including non-report files.
        indices = [int(path.parent.name.rsplit('-', 1)[-1]) for path in paths]
        require(len(set(indices)) == 4)
        for i, path, row in zip(indices, paths, rows):
            require(path.parent.name == f"{model}-32-{row['variant']}-{i}")
        return _evaluate(rows, model, hardware, workload, control)
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, OSError,
            ArithmeticError, RecursionError):
        raise ValueError('Invalid or mismatched calibration evidence') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', help='ctx-* batch directory')
    parser.add_argument('--model', required=True)
    parser.add_argument('--hardware', required=True, help='measured hardware ID, e.g. rx9070xt-16gb')
    parser.add_argument('--workload', required=True, choices=['greedy-speed'])
    parser.add_argument('--control', required=True, help='baseline variant (outer or inner pair)')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(calibrate(**vars(args)), allow_nan=False, indent=2))
    except ValueError:
        print('{"error":"invalid_evidence"}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
