"""Offline Profile B screen. Run with an optional directory containing the five logs."""
import json
import math
import re
import sys
from fractions import Fraction
from pathlib import Path

import desktop_policy as policy
from inkling_local import PROFILES

MODELS = ('compact', 'qwen38', 'bolt', 'glimmer', 'inkling')
FINAL = Path(__file__).resolve().parents[3] / 'Profiles/B/final'
PATTERNS = {'compact': r'\d+-\d+-[a-z]+', 'qwen38': r'\d+-\d+-\d+\.\d+',
            'bolt': r'\d+-\d+(?:-p15)?', 'glimmer': r'\d+-[a-z]+'}


def number(value):
    if type(value) in (int, float) and 0 < value < math.inf:
        return value


def variant_name(model, value):
    if not isinstance(value, str):
        return None
    if value == 'desktop' or (model == 'inkling' and (value in PROFILES or value == 'r17')):
        return value
    if model in PATTERNS and re.fullmatch(PATTERNS[model], value, re.ASCII):
        return value


def verify(model, variant, row):
    """Compare available launcher evidence; absent fields stay unverified."""
    args, opts = row.get('command', []), row.get('options', {})
    if not isinstance(args, list) or not isinstance(opts, dict):
        return 'mismatch'
    desktop = variant == 'desktop'
    parts = variant.split('-')
    checks = []

    def check(actual, expected):
        checks.append(None if actual is None else actual == expected)

    if model == 'bolt':
        flag = '--spec-draft-p-min'
        if variant.endswith('-p15') or flag in args:
            check(args[args.index(flag)+1:args.index(flag)+2] if flag in args else [],
                  ['0.15'] if variant.endswith('-p15') else ['0'])
        expected = (('24' if row['idle'] < 1400 else '30'), '4') if desktop else parts
        for flag, value in zip(('--n-cpu-moe', '--spec-draft-n-max'), expected):
            if flag not in args:
                checks.append(None)
            else:
                pos = args.index(flag)
                checks.append(args.count(flag) == 1 and args[pos+1:pos+2] == [value])
    elif model == 'qwen38':
        depth, reserve, pmin = ('3', '2304', '0.5') if desktop else parts
        check(args[-1] if args else None, depth)
        check(opts.get('QWEN38_RESERVE'), reserve)
        check(opts.get('QWEN38_PMIN'), pmin)
    elif model == 'inkling':
        check(args[-1] if args else row.get('profile'),
              '32:6:p0.7:lean:rot' if desktop else PROFILES['greedy' if variant=='r17' else variant])
        check(opts.get('IE_INK_R17_Q4_VER', '0'), '1' if variant=='r17' else '0')
    else:
        if model == 'compact':
            depth, split, mode = ('0', None, 'stock') if desktop else parts
            if desktop:
                checks.append('RF_EXL_SPLIT' not in opts)
            else:
                check(opts.get('RF_EXL_SPLIT'), split)
            key = 'COMPACT_EXL_SPEC'
        else:
            depth, mode = ('15', 'tuned') if desktop else parts
            key = 'GLIMMER_SPEC'
        check(opts.get(key, row.get('profile')), f'32:{depth}:1024:{mode}:q4')
    return 'mismatch' if False in checks else 'verified' if all(checks) else 'unverified'


def trial(model, index, row):
    variant = row.get('variant')
    if variant == 'selected':
        variant = row.get('selected')
    variant = variant_name(model, variant)
    idle, peak, hot = (number(row.get(k)) for k in ('idle', 'peak', 'hot'))
    runs = row.get('runs')
    if not isinstance(runs, list) or not all(isinstance(r, dict) for r in runs):
        runs = []
    tokens = [number(r.get('tokens')) for r in runs]
    speeds = [number(r.get('decode')) for r in runs]
    check = row.get('check')
    answer = check.get('answer') if isinstance(check, dict) else None
    correct = isinstance(answer, str) and answer.strip() in ('112', '112.')
    errors = []
    if row.get('error') or row.get('model') != model or not variant:
        errors.append('report')
    if row.get('k') != 32 or row.get('ctx') != 32768:
        errors.append('context')
    if not (idle and peak and idle <= policy.IDLE[model] and idle < peak <= policy.LIMIT):
        errors.append('memory')
    if 'hot' in row and not (hot and hot < 100):
        errors.append('thermal')
    if tokens != [1024, 1024] or not all(speeds):
        errors.append('runs')
    if not correct:
        errors.append('math')
    command = verify(model, variant, row) if variant and idle else 'unverified'
    if command == 'mismatch':
        errors.append('command')
    # Exact decimal arithmetic keeps a gain of exactly 2% outside the gate.
    rate = None if errors else 2 / sum(1 / Fraction(str(s)) for s in speeds)
    return dict(index=index, variant=variant, idle=idle, peak=peak, hot=hot,
                tokens=tokens, math_ok=correct, command=command, errors=errors,
                decode=float(rate) if rate else None), rate


def series(model, log):
    baseline = policy.EXPERIMENTAL[model]
    result = dict(status='incomplete', retain=False, experimental=baseline, trials=[])
    try:
        with log.open(encoding='utf-8') as stream:
            root = Path(stream.readline().strip())
        if not root.is_absolute():
            return result
        paths = sorted((int(p.parent.name.rsplit('-', 1)[-1]), p)
                       for p in root.glob('*/report.json'))
    except (OSError, ValueError):
        return result
    rates = []
    for index, path in paths:
        try:
            row = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError):
            row = None
        info, rate = trial(model, index, row if isinstance(row, dict) else {})
        result['trials'].append(info)
        rates.append(rate)
    if len(paths) < 4:
        return result
    result['status'] = 'invalid'
    if len(paths) != 4 or len(set(i for i, _ in paths)) != 4 or not all(rates):
        return result
    a, b, c, d = [t['variant'] for t in result['trials']]
    if a != d or b != c or a == b:
        return result
    gains = [rates[1] / rates[0] - 1, rates[2] / rates[3] - 1]
    reference = Fraction(str(baseline))
    result.update(status='complete', control=a, candidate=b,
                  vs_a_pct=[float(100*g) for g in gains],
                  vs_experimental_pct=[float(100*(r/reference-1)) for r in rates[1:3]],
                  retain=all(g > Fraction(1, 50) for g in gains))
    return result


def summarize(directory=FINAL):
    return {'promote_default': False, 'series': {
        m: series(m, Path(directory) / f'{m}.log') for m in MODELS}}


if __name__ == '__main__':
    print(json.dumps(summarize(*sys.argv[1:2]), indent=2, allow_nan=False))
