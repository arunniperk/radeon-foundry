"""Summarize local Valinor trials without exporting text or user paths."""
import json
from pathlib import Path
from statistics import harmonic_mean
import sys


def summarize(log):
    folder=Path(log.read_text().splitlines()[0])
    if folder.resolve().parent != log.resolve().parent or not folder.name.startswith('ctx-'):
        raise ValueError('Unexpected result directory')
    entries=[]
    for file in sorted(folder.glob('*/report.json'), key=lambda p:int(p.parent.name.split('-')[-1])):
        r=json.loads(file.read_text())
        v=r['variant']
        runs=r['runs']
        safe=(not r.get('error') and r['ctx']==32768 and 0<r['peak']<=15850 and 0<r.get('hot',0)<100)
        if v.startswith('val-'):
            safe=safe and r['command'][0]=='hip/bin/llama-server' and r['options']['GGML_CUDA_MOE_CACHE_RESERVE_MB']=='1536'
        if 'quality' in r:
            checks={k:dict(prompt=x['prompt'],exact=x['exact'],finish=x['finish'])
                    for k,x in r['quality'].items() if k in ('trace','code','order','number','ledger')}
            entries.append(dict(model=r['model'],variant=v,quality=checks,peak=r['peak'],hot=r.get('hot'),
                                complete=safe and len(checks)==5,direct=v.startswith('val-')))
            continue
        sustained=log.stem.endswith('-soak')
        length_ok=(120<=r.get('duration',0)<600 and len(runs)>=3) if sustained else len(runs) in (2,3)
        valid=(safe and length_ok and
               all(x['tokens']==1024 and 0<(x.get('decode') or 0)<10000 for x in runs) and
               r.get('check',{}).get('answer','').strip().rstrip('.')=='112')
        entries.append(dict(model=r['model'],variant=v,direct=v.startswith('val-'),valid=valid,
                            peak=r['peak'],hot=r.get('hot'),idle=r.get('idle'),warm='warm_coding' in r,
                            prompts=[x['prompt'] for x in runs],rates=[x['decode'] for x in runs],
                             tps=harmonic_mean(x['decode'] for x in runs) if valid else None))
        if sustained:entries[-1]['seconds']=r.get('duration')
    result=dict(label=log.stem,launches=entries)
    if len(entries)==4 and all(e.get('valid') for e in entries):
        a,b,c,d=entries
        if a['variant']!=d['variant'] or b['variant']!=c['variant'] or a['variant']==b['variant']:
            raise ValueError('Unexpected order')
        ratios=[100*(y['tps']/x['tps']-1) for x,y in ((a,b),(d,c))]
        matched=(max(e['idle'] for e in entries)-min(e['idle'] for e in entries)<=128
                 and len({(e['model'],e['warm'],tuple(e['prompts'])) for e in entries})==1)
        result.update(first=harmonic_mean(a['rates']+d['rates']),second=harmonic_mean(b['rates']+c['rates']),
                      paired_pct=ratios,matched=matched)
    return result


if __name__=='__main__':
    print(json.dumps([summarize(Path(s)) for s in sys.argv[1:]],indent=2,allow_nan=False))
