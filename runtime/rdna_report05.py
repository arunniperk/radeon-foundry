"""Reduce paired HIP trials without publishing prompts, paths or generated text."""
import json
import math
import re
import statistics
import sys
from pathlib import Path

from desktop_policy import EXPERIMENTAL

ORDER = ('base', 'stride', 'pipeline', 'group', 'kv')


def reduce_run(row):
    ledger = row['quality']['ledger']
    runs = row['runs']
    if (row.get('error') or row['model'] != 'qwen4' or row['ctx'] != 32768
            or row['reserve_mib'] != 1536 or not 0 < row['peak'] <= 15850
            or not 0 < row['hot'] < 100 or not 0 < row['idle'] <= (1100 if row.get('expert_cap')==8000 else 800)
            or row['check']['answer'].strip() != '112' or row['check']['finish'] != 'stop'
            or not ledger['exact'] or ledger['prompt'] < 4000 or len(runs) != 3
            or any(r['tokens'] != 1024 or not math.isfinite(r['decode']) or r['decode'] <= 0 for r in runs)):
        raise ValueError('Incomplete, unsafe or incorrect launch: '+row['variant'])
    return dict(arm=row['variant'].removeprefix('rd-'), binary=row['kernel_sha256'],
                rates=[r['decode'] for r in runs], idle=row['idle'], peak=row['peak'], hot=row['hot'],
                ledger_tokens=ledger['prompt'], ledger_seconds=ledger['seconds'], ledger_reply=ledger['tokens'],
                expert_cap=row.get('expert_cap'),prefill=ledger.get('prefill'),arithmetic=True, recall=True)


def summarize(pairs):
    if len(pairs) != 2 or not pairs[0]:raise ValueError('Missing pair')
    order=tuple(r['arm'] for r in pairs[0])
    if order[0]!='base' or len(set(order))!=len(order) or not set(order)<=set(ORDER) or any(tuple(r['arm'] for r in rows) != order[::step]
                             for rows, step in zip(pairs, (1, -1))):
        raise ValueError('Expected forward and reversed order')
    floor = EXPERIMENTAL['qwen4']
    if len({r['ledger_tokens'] for rows in pairs for r in rows})!=1:raise ValueError('Mixed prompt lengths')
    summary = {}
    for a, b in zip(pairs[0], reversed(pairs[1])):
        if a['binary'] != b['binary'] or a['ledger_tokens'] != b['ledger_tokens']:
            raise ValueError('Mismatched binary or prompt length')
        rates = [statistics.harmonic_mean(r['rates']) for r in (a,b)]
        if a['arm'] == 'base':
            control = rates
        gains = [100*(x/y-1) for x,y in zip(rates,control)]
        summary[a['arm']] = dict(pooled=round(statistics.harmonic_mean(rates),2),
            launch_rates=[round(x,2) for x in rates], control_delta_pct=[round(x,2) for x in gains],
            recall_wall_s=[a['ledger_seconds'], b['ledger_seconds']],
            speed_screen=min(gains)>2 and min(rates)>=floor)
    return dict(v03=floor,summary=summary,launches=pairs)


def measurement(path):
    result=reduce_run(json.loads(path.read_text()))
    lines=[line for line in path.with_name('engine.log').read_text().splitlines() if ' done ' in line]
    ledger=next(line for line in reversed(lines) if f"pp={result['ledger_tokens']}/0c" in line)
    result['ledger_pp_tps']=int(re.search(r' (\d+)t/s +tg=',ledger)[1])
    result['ledger_ttft_s']=float(re.search(r'ttft=([\d.]+)s',ledger)[1])
    result['accept_pct']=[int(re.search(r'acc=(\d+)%',line)[1]) for line in lines if 'tg=1024 ' in line][-3:]
    return result


def load(log):
    folder = Path(Path(log).read_text().splitlines()[0])
    paths = sorted(folder.glob('*/report.json'), key=lambda p:int(p.parent.name.split('-')[-1]))
    return [measurement(p) for p in paths]


def gemma(log):
    lines=Path(log).read_text().splitlines()
    widths=[int(line.split()[1]) for line in lines if line.startswith('LDS ')]
    if widths!=[72,80,80,72]:raise ValueError('Expected two reverse pairs')
    rows=[]
    originals={}
    for i,width in enumerate(widths):
        path,=Path(lines[0]).glob(f'{i}-3:1:*:32768')
        samples=json.loads((path/'sensors.json').read_text())
        row=dict(stride=width,budget=int(path.name.split(':')[2]),peak=round(max(s[1] for s in samples),2),
                 hot=max(max(s[3:]) for s in samples),long_ms=[],different=[])
        if not 0<row['peak']<=15850 or not 0<row['hot']<100:raise ValueError('Guard')
        for line in (path/'rates').read_text().splitlines():
            task,n,count,first,rate,accepted,offered,resident,capacity=line.split()
            ids=(path/(task+'.ids')).read_bytes()
            if originals.setdefault(task,ids)!=ids: row['different'].append(task)
            if task.startswith('long'):
                if int(n)<6400:raise ValueError('Short prompt')
                row['long_ms'].append(round(float(first)*1000,2))
            if task in ('adventure','sqlite'):
                if int(count)!=1024:raise ValueError('Short reply')
                row[task]=float(rate)
                row['resident']=int(resident)
        if len(row['long_ms'])!=3 or not {'adventure','sqlite'}<=row.keys():raise ValueError('Incomplete')
        rows.append(row)
    checks=[line for line in lines if line.endswith((' True',' False'))]
    if len(checks)!=24:raise ValueError('Missing checks')
    return dict(correct=sum(line.endswith(' True') for line in checks),checks=len(checks),launches=rows)


def muse_pairs(rows,soak=False):
    expected=[8192,0,0,8192] if soak else [0,8192,8192,0]
    if [r['columns'] for r in rows]!=expected or len({r.get('heldout') for r in rows})!=1:
        raise ValueError('Mixed workloads or incorrect order')
    if rows[0].get('heldout'):
        seeds=[r.get('seed') for r in rows if r['columns']]
        if seeds[0]!=seeds[1] or not re.fullmatch('[0-9a-f]{64}',seeds[0] or ''):
            raise ValueError('Missing or inconsistent seed')
    def pooled(columns):
        return statistics.harmonic_mean([rate for r in rows if r['columns']==columns for rate in r['rates']])
    pairs=((0,1),(3,2)) if soak else ((1,0),(2,3))
    return dict(launches=rows,delta_pct=[round(100*(rows[i]['decode']/rows[j]['decode']-1),2)
                                         for i,j in pairs],v03=EXPERIMENTAL['glimmer'],
                control=round(pooled(0),2),shortlist=round(pooled(8192),2))


def muse(log,soak=False):
    from stability05 import summarize as check_stability
    from replay05 import settings_ok
    folder=Path(Path(log).read_text().splitlines()[0])
    rows=[]
    order=(8192,0,0,8192) if soak else (0,8192,8192,0)
    for index,columns in enumerate(order):
        path=folder/f'glimmer-32-head{columns}-{index}'
        report=json.loads((path/'report.json').read_text())
        variant='head'+str(columns)
        if (report.get('error') or report['model']!='glimmer' or report['variant']!=variant
                or not settings_ok('glimmer',variant,report) or report['check']['finish']!='stop'
                or report['ctx']!=32768 or report['check']['answer'].strip()!='112'
                or report['peak']>15850 or report['hot']>=100 or (not soak and len(report['runs'])!=3)
                or any(r['tokens']!=1024 or not 0<r['decode']<10000 for r in report['runs'])):
            raise ValueError('Missing or ineligible Muse launch')
        rates=[r['decode'] for r in report['runs']]
        row=dict(columns=columns,rates=rates,peak=report['peak'],hot=report['hot'],
                 idle=report['idle'],arithmetic=True,decode=statistics.harmonic_mean(rates))
        if 'warm_coding' in report:row['warmup']=report['warm_coding']['decode']
        if 'heldout' in report:row.update(heldout=report['heldout'],seed=report.get('seed_sha256'))
        if soak:
            stable=check_stability(report,'glimmer','head'+str(columns),90)
            row.update({k:stable[k] for k in ('seconds','stable','growth','rate_change_pct')})
            row['trend']=stable['memory_trend']['status']
        rows.append(row)
    return muse_pairs(rows,soak)


def muse_series(directory):
    series={}
    for key,suffix in [('muse',''),('sustained','-sustain'),('sqlite','-sqlite')]:
        trial=muse(Path(directory)/f'head{suffix}.log',key=='sustained')
        if any(r.get('heldout')!=('sqlite' if key=='sqlite' else None) for r in trial['launches']):
            raise ValueError('Workload does not match the experiment')
        series[key]=trial
    return series


if __name__ == '__main__':
    if sys.argv[1:2]==['--muse']:
        print(json.dumps(muse_series(sys.argv[2]),indent=2))
    else:
        print(json.dumps(summarize([load(log) for log in sys.argv[1:]]),indent=2))
