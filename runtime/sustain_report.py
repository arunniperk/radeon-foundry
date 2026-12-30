"""Audit a private Qwen4 or Inkling endurance series before saving a local preset."""
import json
from pathlib import Path
from statistics import median
import sys


def timing(rows):
    if len(rows) < 18 or len(rows) % 3:
        raise ValueError('Incomplete run')
    if any('limit' in r for r in rows):
        if not all(r.get('limit')==600 for r in rows) or not 450<=rows[-1]['seconds']<=600:
            raise ValueError('Invalid capped run')
    elif rows[-1]['seconds'] < 900:raise ValueError('Incomplete historical series')
    rates = []
    for i, row in enumerate(rows):
        if ((row['cycle'], row['task']) != divmod(i, 3) or not 0 < row['rate'] < 1000
                or not 0 < row['seconds'] < float('inf')
                or (i and row['seconds'] <= rows[i-1]['seconds'])):
            raise ValueError('Invalid cycle or timing')
        if i % 3 != 2:
            if row['tokens'] != 1024:
                raise ValueError('Short sample')
        else:
            rates.append(2 / (1 / rows[i-2]['rate'] + 1 / rows[i-1]['rate']))
    k = len(rates)//3
    first, last = median(rates[:k]), median(rates[-k:])
    if last < first*.95:
        raise ValueError('Throughput dropped more than 5%')
    return dict(cycles=len(rates), seconds=round(rows[-1]['seconds'], 2),
                 median=round(median(rates), 2), first=round(first, 2), last=round(last, 2))


def assess(rows, memory, sensors):
    if (len(memory) < 3000 or len(sensors) < .95*len(memory) or not 0 < min(memory)
            or max(memory) > 15850 or any(len(s) != 4 or not all(0 < t < 100 for t in s[1:]) for s in sensors)):
        raise ValueError('Missing telemetry or board limit exceeded')
    return dict(timing(rows), peak_mib=max(memory), peak_junction=max(s[2] for s in sensors),
                peak_mem_c=max(s[3] for s in sensors))


def inkling(rows, record):
    # Inkling stores whole-launch maxima, not the individual sensor samples.
    junction, memory = record['thermal']
    if record.get('guard') or not (0 < record['peak'] <= 15850 and 0 < junction < 100 and 0 < memory < 100):
        raise ValueError('Invalid Inkling peak or board guard')
    checks = {'count', 'python', 'math', 'recall', 'warm', 'exact', 'context'}
    answers = record['answers']
    if len(answers) != 9 or {a['task'] for a in answers} != checks | {'code','sqlite'}:
        raise ValueError('Missing final tasks')
    for a in answers:
        if a['task'] in checks:
            if a['ok'] is not True:
                raise ValueError('Failed final answer')
        elif a['usage']['completion_tokens'] != 1024:
            raise ValueError('Short final decode')
    result = timing(rows)
    if any(result[k] != round(record['endurance'][k], 2) for k in ('cycles','median','first','last')):
        raise ValueError('Trace disagrees with engine summary')
    return dict(result, peak_mib=record['peak'], peak_junction=junction, peak_mem_c=memory)


def audit(folder):
    if folder.name.startswith('ie-'):
        report, = folder.glob('*.json')
        record = json.loads(report.read_text())
        trace = record['endurance']['trace']
        if Path(trace).name != trace or not trace.startswith('ink-sustain-'):
            raise ValueError('Invalid trace name')
        return inkling([json.loads(line) for line in (folder.parent/trace).read_text().splitlines()], record)
    if not (folder/'endurance.ok').is_file() or any(folder.glob('*.guard')):
        raise ValueError('Final checks missing or guard tripped')
    log, = folder.glob('0-*.log')
    trace, = [line for line in log.read_text().splitlines() if line.startswith('logs/q4-sustain-')]
    rows = [json.loads(line) for line in (folder.parent/Path(trace).name).read_text().splitlines()]
    return assess(rows, json.loads((folder/'memory.json').read_text()),
                  json.loads((folder/'0-sensors.json').read_text()))


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
