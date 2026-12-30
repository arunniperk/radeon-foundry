"""Offline B8 chooser for the Profile B Qwen4 32K development runs."""
import argparse
from fractions import Fraction
import json
from pathlib import Path

from dev_profiles import CACHE, plan
from speed_gate import screen


PROFILE = Path(__file__).resolve().parents[3] / 'Profiles/B/profile115.json'
TASKS = ('adventure', 'sqlite')
WORKLOADS = (*TASKS, 'pooled')
BASE = plan('B', 'kernel', ['draft115'], {'profile': 'B'})[2]
BASE['DRAFTER'] = 'dflash2'
TRIALS = {name: ('RF_SAVED_KERNEL', 'draft115', name) for name in
          ('draft115-tile4', 'draft115-tile4-groups32', 'draft115-tile4-groups48')}
for trial, spec in CACHE.items():
    prefix = 'ple' if trial in ('ram', 'drive', 'rows') else 'cache'
    TRIALS[f'{prefix}115-{trial}'] = spec
    BASE[spec[0]] = spec[1]


def positive(value):
    return type(value) in (float, int) and 0 < value < float('inf')


def gains(pair):
    # Equal token counts: pool times before comparing. The saved pooled
    # rates and percentages are rounded and cannot decide a boundary case.
    tasks = pair['tasks']
    if not isinstance(tasks, dict) or set(tasks) != set(TASKS):
        raise ValueError('Expected Adventure and SQLite')
    rates = [tasks[t][side] for side in ('control', 'candidate') for t in TASKS]
    if not all(positive(x) for x in rates):
        raise ValueError('Invalid decode rate')
    pooled = screen(*rates)[:3]
    for field, value in zip(('control', 'candidate', 'gain_pct'), pooled):
        saved = pair['pooled'][field]
        if type(saved) not in (int, float) or saved != round(value, 2):
            raise ValueError('Inconsistent pooled summary')
    a, b, c, d = (Fraction(str(x)) for x in rates)
    ratios = (c/a, d/b, (1/a + 1/b)/(1/c + 1/d))
    return {task: 100*(ratio-1) for task, ratio in zip(WORKLOADS, ratios)}


def evaluate(name, group):
    key, control, candidate = TRIALS[name]
    pairs = group['pairs']
    if not isinstance(pairs, list) or len(pairs) not in (1, 2):
        raise ValueError('Expected one or two pairs')
    orders = {}
    safe = True
    for pair in pairs:
        reverse = pair['reverse']
        if (type(reverse) is not bool or reverse in orders or pair['scale'] != 115
                or (pair['key'], pair['control'], pair['candidate']) != TRIALS[name]):
            raise ValueError('Unexpected comparison or duplicate order')
        arms = pair['arms']
        expected = [candidate, control] if reverse else [control, candidate]
        if not isinstance(arms, list) or [arm['name'] for arm in arms] != expected:
            raise ValueError('Unexpected launch order')
        if not isinstance(pair['different_answers'], list):
            raise ValueError('Invalid answer checks')
        if pair['different_answers']:
            safe = False
        for arm in arms:
            peak, hot = arm['peak_mib'], arm['hot_c']
            if not positive(peak) or not positive(hot):
                raise ValueError('Invalid sensor reading')
            if peak > 15850 or hot >= 100:
                safe = False
            if key == 'STQ_PLE' and (arm['ple'] != arm['name'] or
                                     arm['ram_placement'] is not (arm['name'] == 'ram')):
                raise ValueError('Unexpected PLE placement')
            if key == 'STQ_ROWS' and arm['configured_rows'] != int(arm['name']):
                raise ValueError('Unexpected row count')
        orders[reverse] = gains(pair)
    return orders, safe


def choose(data, available_ram_mib, idle_mib, workload='pooled'):
    """Select one change by worst-order gain; break ties by trial name."""
    if workload not in WORKLOADS:
        raise ValueError('Unknown workload')
    if not positive(available_ram_mib) or available_ram_mib < 18*1024:
        raise ValueError('Need 18 GiB available including OS reserve')
    if not positive(idle_mib) or idle_mib > 1100:
        raise ValueError('Need idle VRAM in (0, 1100] MiB for fixed 1536 MiB reserve')
    if not isinstance(data, dict) or not data or not data.keys() <= TRIALS.keys():
        raise ValueError('Expected known Profile B trials')
    history = {task: {} for task in WORKLOADS}
    selected, best = 'fixed115', 2
    for name in sorted(data):
        try:
            orders, safe = evaluate(name, data[name])
            for reverse, changes in orders.items():
                for task, gain in changes.items():
                    direction = 'reverse' if reverse else 'forward'
                    history[task].setdefault(name, {})[direction] = float(gain)
        except (KeyError, TypeError, ArithmeticError, ValueError) as exc:
            raise ValueError(f'Invalid evidence for {name}: {exc}') from exc
        if not safe or len(orders) != 2:
            continue
        if name == 'ple115-ram' and available_ram_mib < 24*1024:
            continue
        score = min(row[workload] for row in orders.values())
        if score > best:
            selected, best = name, score
    settings = BASE.copy()
    if selected != 'fixed115':
        key, _, value = TRIALS[selected]
        settings[key] = value
    return dict(selected=selected, workload=workload, settings=settings, gains_pct=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=PROFILE)
    parser.add_argument('--available-ram-mib', type=int, required=True)
    parser.add_argument('--idle-mib', type=float, required=True)
    parser.add_argument('--workload', choices=WORKLOADS, default='pooled')
    args = parser.parse_args()
    try:
        result = choose(json.loads(args.profile.read_text()), args.available_ram_mib,
                        args.idle_mib, args.workload)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
