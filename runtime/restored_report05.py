"""Offline, fail-closed summary of the staged 32K soak (original Qwen profiles)."""
import json
import sys
from pathlib import Path
from readiness05 import sustained


def collect(logs):
    results = []
    for log in logs:
        folder = Path(log.read_text().splitlines()[0])
        for path in sorted(folder.glob('*/report.json')):
            row = json.loads(path.read_text())
            if row['variant'] not in ('restored05','fallback05') or row['ctx'] != 32768:
                raise ValueError('Not a staged 32K check')
            if row.get('error'):
                if row['peak'] or row['error'] != 'Idle VRAM admission timeout':
                    raise ValueError('Failed launch; review private report')
                results.append(dict(model=row['model'], variant=row['variant'], admitted=False))
                continue
            if row['duration'] < 120:
                raise ValueError('Truncated sustained test')
            results.append(dict(sustained(row), admitted=True))
    if {r['model'] for r in results} != {'qwen38','qwen4','glimmer'}:
        raise ValueError('Incomplete model coverage')
    blocked = sorted({'qwen38','qwen4','glimmer'} - {r['model'] for r in results if r['admitted'] and r['variant']=='restored05'})
    return dict(attempts=results, blocked=blocked, complete=not blocked,
                passed=not blocked and all(r['sustained_pass'] for r in results if r['admitted']))


if __name__ == '__main__':
    print(json.dumps(collect(map(Path,sys.argv[1:])),indent=2,allow_nan=False))
