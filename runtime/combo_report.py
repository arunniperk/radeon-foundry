"""Verify explicitly named, completed Profile B draft115 pairs offline."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

import dense_report
from dev_profiles import plan


def telemetry(path, launches):
    # Cache trials append both processes to the same kernel's file. Each
    # process starts its cumulative select counter at the first 64 calls.
    calls = starts = commits = windows = verified = kept = changed = selected = 0
    for line in path.read_text().splitlines():
        fields = line.split()
        if fields[:1] == ['commit']:
            w, v, k = map(int, fields[1:])
            if w == 64:
                commits += 1
                windows = verified = kept = 0
            if w == windows + 64 and 64 <= k-kept <= v-verified:
                windows, verified, kept = w,v,k
                continue
        elif fields[:2] == ['select', '115']:
            count, c, s = map(int, fields[2:])
            if count == 64:
                starts += 1
                calls = changed = selected = 0
            if count == calls + 64 and 0 <= c-changed <= 64 <= s-selected:
                calls, changed, selected = count,c,s
                continue
        raise ValueError(f'Invalid draft115 telemetry: {path}')
    if starts != launches or commits != launches:
        raise ValueError(f'Expected {launches} draft115 launches: {path}')


def report(path):
    match = re.fullmatch(r'(?:(draft115-tile4(?:-groups32|-groups48)?)-(?:pair|reverse)'
                         r'|(?:cache|ple)115-(decay|interval|swaps|rows|ram|drive)(?:-reverse)?)\.log', path.name)
    if not match:
        raise ValueError('Unknown pair filename')
    kernel, cache = match.groups()
    text = path.read_text().strip()
    meta, end = json.JSONDecoder().raw_decode(text)
    summary = json.loads(text[end:])
    if not isinstance(meta, dict) or meta['profile'] != 'B':
        raise ValueError('Expected Profile B metadata')
    _, command, options = plan('B', 'kernel' if kernel else 'cache',
                               [kernel or cache], meta['settings'])
    key, control, candidate = command[-3:]
    reverse = path.name.endswith('-reverse.log')
    if reverse:
        command[-2:] = [candidate, control]
    if meta['command'] != command or meta['options'] != options:
        raise ValueError('Unexpected command, controls or options')
    dest = Path(meta['output'])
    if (dest/'exit-code').read_text().strip() != '0':
        raise ValueError('Trial failed')
    run = dest/'run.log'
    if [line.split()[0] for line in run.read_text().splitlines()[1:]] != command[-2:]:
        raise ValueError('Run order differs from command')
    result = dense_report.report(run, (control, candidate))
    if result != summary:
        raise ValueError('Saved results disagree with printed summary')
    legacy = {}
    for i, value in enumerate(command[-2:]):
        name = value if kernel else 'draft115'
        arm = dest/f'draft-115-{name}-{i}.txt'
        if arm.exists():
            telemetry(arm, 1)
        else:
            legacy[name] = legacy.get(name,0)+1
    for name, count in legacy.items():
        telemetry(dest/f'draft-115-{name}.txt', count)

    rates = result['rates']
    tasks = {}
    keep = []
    for name, a, b in zip(('adventure', 'sqlite'), rates[:2], rates[2:]):
        tasks[name] = dict(control=a, candidate=b, gain_pct=round(100*(b/a-1), 4))
        if Decimal(str(b)) > Decimal(str(a)) * Decimal('1.02'):
            keep.append(name)
    return dict(log=str(path), key=key, control=control, candidate=candidate,
                 reverse=reverse, scale=115, tasks=tasks, keep=keep, keep_pooled='pooled' in result['keep'],
                pooled={k: result[k] for k in ('control', 'candidate', 'gain_pct')},
                output_changed=bool(result['changed']), changed=result['changed'],
                different_answers=result['different_answers'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', type=Path, nargs='+')
    for path in parser.parse_args().logs:
        try:
            print(json.dumps(report(path), allow_nan=False))
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            parser.error(f'{path}: {exc}')


if __name__ == '__main__':
    main()
