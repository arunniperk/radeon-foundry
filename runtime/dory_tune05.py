"""Choose a one-loop Q8_0 candidate, then compare in both orders on changing prompts."""
from pathlib import Path
import json
import subprocess
import sys

from dory05 import ROOT
from dory_report05 import read

DEFAULT = (8,'default','f16','auto')
KEYS = ('waves','graph','kv','fa')


def config(row):
    return tuple(row[k] for k in KEYS)


def variant(row):
    return config(row)+(row.get('rows',1),row.get('projections',False))


def compare_outputs(logs):
    """Compare answer + reasoning together, exporting counts only."""
    batches=[]
    for log in logs:
        folder=Path(Path(log).read_text().splitlines()[0])
        data=json.loads((folder/'report.json').read_text())
        rows={k:r for k,r in data.items() if isinstance(r,dict) and 'tokens' in r}
        if not rows or any(len(r.get('output_hash',''))!=64 for r in rows.values()):
            raise ValueError('Missing answer hashes')
        batches.append(rows)
    if len(batches)!=4 or any(r.keys()!=batches[0].keys() for r in batches):
        raise ValueError('Different workloads')
    return dict(total=len(batches[0]),equal=[sum(all(batches[i][k][f]==batches[j][k][f]
                 for f in ('prompt','tokens','finish','output_hash')) for k in batches[0])
                 for i,j in ((0,1),(3,2),(0,3),(1,2))])


def projections(logs):
    rows=[]
    for log in logs:
        r,=read(log)
        rows.append(r)
    if ([bool(r.get('projections')) for r in rows]!=[False,True,True,False]
            or len({(variant(r)[:-1],r['loops'],r['context'],r['cache']) for r in rows})!=1
            or any(r['offloaded']!=r['total'] or r['context']!=32768 or not r['checks']['math']['exact']
                   or len(r['rates'])<2 for r in rows)):
        raise ValueError('Unmatched projection benchmark')
    gains=[100*(rows[i]['pooled_tps']/rows[j]['pooled_tps']-1) for i,j in ((1,0),(2,3))]
    outputs=compare_outputs(logs)
    return dict(rows=rows,gains=gains,outputs=outputs,
                matches=min(outputs['equal'])==outputs['total'])


def choose(rows):
    usable=[]
    for r in rows:
        if (r['context']!=32768 or r['loops']!=1 or r['cache']!='per_loop'
                or len(r['rates'])<2 or not r['checks']['math']['exact']
                or r['offloaded']!=r['total']):
            raise ValueError('Unmatched candidate')
        if config(r)!=DEFAULT:usable.append(r)
    if sum(config(r)==DEFAULT for r in rows)<2:raise ValueError('Missing controls')
    if not usable:raise ValueError('Missing candidates')
    return config(max(usable,key=lambda r:r['pooled_tps']))


def launch(label,mode,*args):
    out=ROOT/(label+'.log')
    flags=[item for k,v in zip(KEYS,mode) for item in ('--'+k,str(v))]
    with out.open('x') as dst:
        subprocess.run([sys.executable,'-Bu',str(Path(__file__).with_name('dory05.py')),
                        '1','32','per_loop',*flags,*args],stdout=dst,stderr=subprocess.STDOUT,check=True)
    row,=read(out)
    if config(row)!=mode:raise ValueError('Unexpected backend settings')
    print(label,mode,row.get('pooled_tps'),row['peak_mib'],row['hot_c'],flush=True)
    return row


def decision(rows):
    a,b,c,d=rows
    stock=DEFAULT+(1,False)
    if variant(a)!=stock or variant(d)!=stock or variant(b)!=variant(c) or variant(b)==stock:
        raise ValueError('Invalid confirmation order')
    for row in rows:
        if (row['loops']!=1 or row['context']!=32768 or row['cache']!='per_loop' or
            row['seconds']<90 or len(row['rates'])<16 or row['offloaded']!=row['total'] or
            not all(row['checks'][k]['exact'] for k in ('math','end_math'))):
            raise ValueError('Invalid sustained run')
    gains=[100*(r['pooled_tps']/s['pooled_tps']-1) for r,s in ((b,a),(c,d))]
    drift=100*abs(a['pooled_tps']/d['pooled_tps']-1)
    matched=max(abs(r['idle']-s['idle']) for r,s in ((b,a),(c,d)))<=128
    return dict(gains=gains,drift=drift,idle_matched=matched,
                repeatable=matched and drift<=5 and min(gains)>2 and all(r['change_pct']>=-5 for r in rows))


if __name__=='__main__':
    if sys.argv[1:2]==['--projection-report']:
        print(json.dumps(projections(sys.argv[2:]),indent=2,allow_nan=False))
        sys.exit(0)
    screen=[r for log in sorted(ROOT.glob('tune-*.log')) for r in read(log)]
    candidate=choose(screen)
    print('Fastest candidate',candidate,flush=True)
    results=[launch(f'confirm-{i}',mode,'--sustain') for i,mode in enumerate((DEFAULT,candidate,candidate,DEFAULT))]
    outcome=decision(results)
    quality=launch('candidate-quality',candidate,'--quality','--recall','--replies','0')
    print(outcome,flush=True)
    (ROOT/'tuning.json').write_text(json.dumps(dict(screen=screen,confirmation=results,
         decision=outcome,quality=quality),indent=2,allow_nan=False)+'\n')
