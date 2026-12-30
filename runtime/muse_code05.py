"""Approximate the upstream workload. Never execute generated code."""
import ast
import json
from pathlib import Path
from tempest05 import native_log, verified, draft_counts

LRU='Implement a Python LRU cache with TTL, get and put, using OrderedDict and monotonic time. Return only Python code.'
TASKS=[LRU, 'Write a Python class for a token bucket rate limiter using monotonic time and a lock.',
       'Implement a Python trie with insert, search, and prefix matching.',
       'Implement a Python priority queue with stable ordering and task cancellation.',
       'Write a Python class for a rolling median using two heaps.',
       'Implement a Python function for topological sorting with cycle detection.']

def pooled(rows,key):
    return sum(x['tokens'] for x in rows)/sum(x['tokens']/x[key] for x in rows)

def run(row,ask,folder,series=False):
    fmt=row['variant'].split('-')[2]
    if f"context {row['ctx']} x 1 sessions, {fmt} kv" not in native_log(folder).lower():
        raise ValueError('Unverified cache layout')
    row['warm'].pop('visible',None)
    def request(label,text,n):
        r=ask(text,n)
        answer=r.pop('visible')
        r.update(task=label,visible_chars=len(answer))
        if not r['decode'] or not r['tokens']:raise ValueError('Missing timing')
        row['runs'].append(r)
        if label in ('coding','repeat','lru'):
            try:
                tree=ast.parse(answer.removeprefix('```python').removesuffix('```').strip())
                r['parsed']=any(isinstance(t,(ast.ClassDef,ast.FunctionDef)) for t in tree.body)
            except (ValueError,SyntaxError):r['parsed']=False
        return r,answer
    if series:
        row['workload']='lru-changing'
        for i in range(72):
            r,answer=request('lru',LRU+f' Name the cache class Cache{i:02d}.',320)
            r['named']=f'class Cache{i:02d}' in answer
        r,answer=request('math','What is 17 times 23? Reply with just the number.',128)
        r['exact']=answer=='391'
        for metric in ('decode','wall'):row[metric]=round(pooled(row['runs'][:-1],metric),2)
        return
    for text in TASKS:request('coding',text,320)
    for _ in range(3):request('repeat',LRU,320)
    target=json.dumps([dict(id=i,sku=f'ITEM-{i:03}',stock=i*7) for i in range(45)],separators=(',',':'))
    r,answer=request('copy','Copy the following JSON array exactly. No markdown or explanation.\n'+target,2048)
    r['exact']=answer==target
    r,answer=request('math','What is 17 times 23? Reply with just the number.',128)
    r['exact']=answer=='391'
    for metric in ('decode','wall'):
        row[metric]=round(pooled(row['runs'][:len(TASKS)],metric),2)

def evidence(log):
    folder=Path(Path(log).read_text().splitlines()[0])
    out=[]
    for path in sorted(folder.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1])):
        row=json.loads(path.read_text())
        v=row['variant']
        runs=row['runs']
        if (row.get('error') or row['runtime']['stop_reason'] or row['peak']>15850 or row['hot']>=100
                or row['model']!='glimmer' or not v.endswith('-eager-vision') or not verified('glimmer',v,row)
                or row['ctx']!=row['k']*1024 or [r['task'] for r in runs]!=['coding']*6+['repeat']*3+['copy','math']):
            raise ValueError('Incomplete or unsafe run: '+path.parent.name)
        record=dict(variant=v,context=row['ctx'],peak_mib=row['peak'],hot_c=row['hot'],arithmetic=runs[-1]['exact'],copy_exact=runs[-2]['exact'])
        for label in ('coding','repeat','copy'):
            batch=[r for r in runs if r['task']==label]
            record[label]=dict(decode=pooled(batch,'decode'),wall=pooled(batch,'wall'),draft=draft_counts(batch),
                replies=[{k:r[k] for k in ('tokens','prompt','decode','thinking','visible_chars','parsed','finish') if k in r} for r in batch])
        out.append(record)
    if not out:raise ValueError('No reports')
    return out

def series_evidence(log):
    from stability05 import memory_trend
    folder=Path(Path(log).read_text().splitlines()[0])
    out=[]
    for path in sorted(folder.glob('*/report.json')):
        row=json.loads(path.read_text())
        runs=row['runs'][:-1]
        if (row.get('error') or row['runtime']['stop_reason'] or row['peak']>15850 or row['hot']>=100
                or row['model']!='glimmer' or row['variant']!='tempest-16-nvfp4-eager-vision'
                or not verified('glimmer',row['variant'],row) or row['workload']!='lru-changing'
                or len(runs)!=72 or any(r['task']!='lru' or not 0<r['tokens']<=320 for r in runs)
                or row['runs'][-1]['task']!='math'):
            raise ValueError('Invalid LRU trial')
        out.append(dict(context=row['ctx'],peak_mib=row['peak'],hot_c=row['hot'],
                        arithmetic=row['runs'][-1]['exact'],tokens=sum(r['tokens'] for r in runs),
                        replies=len(runs),named=sum(r['named'] for r in runs),parsed=sum(r['parsed'] for r in runs),
                        complete=sum(r['finish']=='stop' for r in runs),draft=draft_counts(runs),
                        decode=pooled(runs,'decode'),wall=pooled(runs,'wall'),
                        seconds=sum(r['tokens']/r['wall'] for r in runs),
                        change_pct=100*(pooled(runs[-18:],'decode')/pooled(runs[:18],'decode')-1),
                        memory=memory_trend(runs)['status']))
    if sorted(r['context'] for r in out)!=[32768,262144]:raise ValueError('Missing context')
    return out
