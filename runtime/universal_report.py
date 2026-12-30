"""Verify raw 32K timing records and compare each drafter to both controls."""
import json, math, sys
from pathlib import Path

def pooled(values):
    return len(values)/sum(1/x for x in values)

def report(log):
    directory,*lines=Path(log).read_text().splitlines()
    local=Path(log).parent
    folder=local/Path(directory).name
    if not folder.is_dir():folder=Path(directory)
    order=[line.split()[0] for line in lines]
    if order!=['stock','stage1','stage2','stage2','stage1','stock'] or list(folder.glob('*.guard')):
        raise ValueError('Incomplete or interrupted 32K series')
    runs={name:[] for name in order}
    for i,line in enumerate(lines):
        label,_,_,_,peak,path=line.split()
        sensors=json.loads((folder/f'{i}-sensors.json').read_text())
        thermal=max(max(s[2:]) for s in sensors)
        if not (0<thermal<100 and 0<int(peak)<=15850):raise ValueError('Guard')
        raw=local/Path(path).name
        rows=json.loads((raw if raw.is_file() else Path(path)).read_text())['results']
        data={r['task']:r for r in rows}
        if len(rows)!=9 or len(data)!=9 or any(r['check'] is not True for r in rows if r['task'] not in ('adventure','sqlite')):
            raise ValueError('Failed answer')
        pair=[]
        for task in ('adventure','sqlite'):
            row=data[task];rate=row['decode_tok_s']
            if row['tokens']!=1024 or not math.isfinite(rate) or not 0<rate<1000:raise ValueError(task)
            pair.append(rate)
        runs[label].append((*pair,int(peak),thermal))
    ref=pooled([r[0] for r in runs['stock']]);results={}
    for k,v in runs.items():
        a,b,peak,temp=zip(*v);adv=pooled(a);sql=pooled(b)
        results[k]=dict(adventure=round(adv,2),sqlite=round(sql,2),combined=round(pooled(a+b),2),
            historical_pct=round(100*(adv/174.07-1),2),matched_pct=round(100*(adv/ref-1),2),
            peak=max(peak),temperature=max(temp),checks=14,
            preliminary_pass=adv>=1.05*max(ref,174.07) and max(a)<=1.1*min(a) and
                max(r[0] for r in runs['stock'])<=1.1*min(r[0] for r in runs['stock']) and
                all(x[0]>=1.05*max(y[0],174.07) for x,y in zip(v,runs['stock'])))
    return results

if __name__=='__main__':print(json.dumps(report(sys.argv[1]),indent=2))
