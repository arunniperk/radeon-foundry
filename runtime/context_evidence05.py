"""Combine check_core05 JSONL files; supply failed answer reruns via --repeat FILE.

Reports advertised capacity and a short answer check, not full-window inference.
Only complete, safe failures without an ambiguous runtime error can be retried.
"""
import argparse
import json
import math
import sys

import desktop_policy


MODELS = {
    'qwen4-35b': 'qwen4', 'inkling-2-mini': 'inkling', 'gemma4-26b': 'gemma',
    'nemotron-cascade-3-30b': 'cascade', 'qwen38-122b': 'qwen38',
    'muse-glimmer-30b': 'glimmer', 'mistral5-nano-95b': 'compact',
}
CELLS = tuple((m, k) for m in MODELS for k in (32, 64, 128, 256))


def require(condition):
    if not condition:
        raise ValueError('Invalid context evidence')


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj)
        obj[key] = value
    return obj


def validate(row):
    require(type(row) is dict and 'error' not in row and type(row.get('ok')) is bool)
    model, window = row.get('model'), row.get('window')
    require(type(model) is str and type(window) is int and (model, window) in CELLS)
    require(type(row.get('tokens')) is int and
            row['tokens'] == desktop_policy.capacity(MODELS[model], window))
    route, policy = row.get('route'), row.get('policy')
    require(policy in ('safe', 'auto', 'experimental'))
    require(route == 'desktop' or (window == 32 and (
        (model, policy, route) == ('inkling-2-mini', 'auto', 'inkling-p65') or
        (model, policy) == ('nemotron-cascade-3-30b', 'experimental') and route in ('valinor','RF HIP Adaptive'))))
    for field in ('peak', 'hot', 'loaded_s', 'seconds'):
        value = row.get(field)
        require(type(value) in (int, float) and 0 < value < math.inf)
    require(row['peak'] <= desktop_policy.LIMIT and row['hot'] < 100 and
            row['loaded_s'] <= row['seconds'])
    return model, window


def read_rows(paths):
    rows = {}
    for path in paths:
        before = len(rows)
        with open(path, encoding='utf-8') as source:
            for line in source:
                row = json.loads(line, object_pairs_hook=unique_object)
                cell = validate(row)
                require(cell not in rows)
                rows[cell] = row
        require(len(rows) > before)
    return rows


def combine(inputs, repeats=()):
    first = read_rows(inputs)
    require(first.keys() == set(CELLS))
    retry = read_rows(repeats)
    require(retry.keys() == {cell for cell, row in first.items() if not row['ok']})
    results = []
    for cell in CELLS:
        initial = first[cell]
        final = retry.get(cell, initial)
        require(final['ok'] and final['route'] == initial['route'] and
                final['policy'] == initial['policy'])
        results.append(dict(model=cell[0], window=cell[1], tokens=final['tokens'],
                            policy=final['policy'], route=final['route'],
                            first_ok=initial['ok'], repeated=cell in retry, ok=True,
                            peak=max(initial['peak'], final['peak']),
                            hot=max(initial['hot'], final['hot'])))
    return dict(ok=True, scope='reported_context_and_short_answer',
                passed=len(results), repeats=len(retry), results=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', nargs='+')
    parser.add_argument('--repeat', action='append', default=[], metavar='FILE')
    args = parser.parse_args(argv)
    try:
        report = combine(args.inputs, args.repeat)
    except (OSError, ValueError, RecursionError):
        report = dict(ok=False, error='Missing, invalid, unsafe or unresolved context evidence')
    print(json.dumps(report, allow_nan=False))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
