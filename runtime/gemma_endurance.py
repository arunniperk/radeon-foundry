"""Verify the private Gemma fixed-input endurance series offline."""
from pathlib import Path
from statistics import median
import json
import sys


def summarize(pairs, samples, cycles=114):
    if cycles not in (20,34,48,54,114) or len(pairs) != cycles or not all(0 < a < 1000 and 0 < b < 1000 for a,b in pairs):
        raise ValueError('Invalid rates or incomplete test')
    if len(samples) < (3000 if cycles<54 else 9000) or any(len(r)!=5 or not (0<r[1]<=15850 and 0<r[3]<100 and 0<r[4]<100) for r in samples):
        raise ValueError('Incomplete sensors or safety stop')
    if any(not 0 < b[0]-a[0] < 1 for a,b in zip(samples,samples[1:])):
        raise ValueError('Sensor gap')
    rates=[2/(1/a+1/b) for a,b in pairs]
    k=cycles//3
    first,last=median(rates[:k]),median(rates[-k:])
    if last < .95*first:
        raise ValueError('More than 5% slowdown')
    return dict(median=median(rates), first=first, last=last, drift_pct=100*(last/first-1),
                peak_mib=max(r[1] for r in samples), junction=max(r[3] for r in samples),
                memory=max(r[4] for r in samples), peak_w=max(r[2] for r in samples))


def verify_duration(elapsed,wall,samples):
    if not (samples and 300<=elapsed<=wall<=600 and elapsed-1<=samples[-1][0]<=wall):
        raise ValueError('Invalid capped duration or truncated telemetry')


def audit(log):
    lines=log.read_text().splitlines()
    root=log.parent/Path(lines[0]).name
    if not root.exists():root=Path(lines[0])
    folder,=root.glob('0-3:1:*:*')
    budget,ctx=folder.name.split(':')[2:]
    experts={('14136','8192'):'3840',('12800','8192'):'3421',('12288','8192'):'3260',
             ('13984','32768'):'3752'}[(budget,ctx)]
    ranked='ranking U' in lines
    if ranked and 'placement=uniform' not in (folder/'log').read_text():
        raise ValueError('Uniform placement missing')
    cycles=114 if experts=='3840' or ranked else 54
    capped='limit 600' in lines
    if capped:
        cycles=48 if experts=='3840' else 34 if ranked else 20
        wall,=[float(s.split()[1]) for s in lines if s.startswith('wall ')]
    checks=['math'+str(i) for i in range(cycles)]+['count','python','math','recall','warm','exact']
    if [s for s in lines if s.endswith((' True',' False'))] != [c+' True' for c in checks]:
        raise ValueError('Missing or failed answer')
    rows=[s.split() for s in (folder/'rates').read_text().splitlines()]
    if len(rows)!=cycles*3+8 or any(r[7:]!=[experts,ctx] for r in rows):
        raise ValueError('Placement changed or missing tasks')
    pairs=[]
    for i in range(cycles):
        group=rows[3*i:3*i+3]
        for r,task in zip(group,['adventure','sqlite','math']):
            if r[0]!=task+str(i) or (task!='math' and r[2]!='1024'):
                raise ValueError('Unexpected task or token count')
            if (folder/(r[0]+'.ids')).read_bytes()!=(folder/(task+'.ids')).read_bytes():
                raise ValueError('Output changed: '+r[0])
        pairs.append([float(r[4]) for r in group[:2]])
    start=float((folder/'adventure0.clock').read_text().split()[0])
    end,duration=map(float,(folder/f'math{cycles-1}.clock').read_text().split())
    elapsed=end+duration-start
    samples=json.loads((folder/'sensors.json').read_text())
    if capped:
        verify_duration(elapsed,wall,samples)
    elif not elapsed>=900:raise ValueError('Incomplete historical series')
    return dict(seconds=elapsed,wall_seconds=wall if capped else None,cycles=cycles,checks=len(checks),resident=int(experts),ctx=int(ctx),
                adventure_median=median(a for a,b in pairs),sqlite_median=median(b for a,b in pairs),**summarize(pairs,samples,cycles))


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
