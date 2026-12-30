"""Combine promising Dory settings, then require fresh matched comparisons."""
import json
import sys

from dory_tune05 import ROOT, DEFAULT, variant, projections, launch, compare_outputs, decision, read

STOCK=DEFAULT+(1,False)


def select(tiles, wave, projection):
    if len(tiles)!=5 or variant(tiles[0])!=STOCK or variant(tiles[-1])!=STOCK:
        raise ValueError('Missing bookend controls')
    if [variant(r) for r in tiles[1:-1]]!=[(n,'default','f16','auto',2,False) for n in (1,2,4)]:
        raise ValueError('Unexpected row sweep')
    if any(r['context']!=32768 or r['loops']!=1 or r['cache']!='per_loop' or
           not r['checks']['math']['exact'] or len(r['rates'])!=2 or r['offloaded']!=r['total'] for r in tiles):
        raise ValueError('Incomplete row screen')
    baseline=max(tiles[0]['pooled_tps'],tiles[-1]['pooled_tps'])
    best=max(tiles[1:-1],key=lambda r:r['pooled_tps'])
    mode=wave if wave else STOCK
    if best['pooled_tps']>baseline*1.02:
        mode=(best['waves'],*mode[1:4],2,False)
    if projection and projection['matches'] and min(projection['gains'])>2:
        mode=(*mode[:-1],True)
    return mode


def run():
    tiles=list(read(ROOT/'tiles.log'))
    wave=None
    if (ROOT/'tuning.json').exists():
        first=json.loads((ROOT/'tuning.json').read_text())
        if decision(first['confirmation'])['repeatable']:
            wave=variant(first['confirmation'][1])
    paths=[ROOT/f'projection-{i}.log' for i in range(4)]
    projection=projections(paths) if all(p.exists() for p in paths) else None
    mode=select(tiles,wave,projection)
    result=dict(tiles=tiles,projection=projection,chosen=mode)
    if mode!=STOCK and mode!=wave:
        runs=[]
        for i,setting in enumerate((STOCK,mode,mode,STOCK)):
            flags=['--rows',str(setting[4]),'--sustain']
            if setting[5]:flags.append('--projections')
            row=launch(f'combo-{i}',setting[:4],*flags)
            if variant(row)!=setting:raise ValueError('Wrong combination')
            runs.append(row)
        result.update(confirmation=runs,decision=decision(runs),
                      outputs=compare_outputs([ROOT/f'combo-{i}.log' for i in range(4)]))
        for label,setting in (('stock',STOCK),('optimized',mode)):
            flags=['--rows',str(setting[4]),'--quality','--recall','--replies','0']
            if setting[5]:flags.append('--projections')
            result[label]=launch(f'combo-{label}',setting[:4],*flags)
        result['quality_preserved']=all(not check['exact'] or result['optimized']['checks'][name]['exact']
                                        for name,check in result['stock']['checks'].items())
    print(mode,result.get('decision'),result.get('quality_preserved'),flush=True)
    (ROOT/'combo.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    if sys.argv[1:]!=['--run']:raise SystemExit('Use --run after the comparison logs are complete')
    run()
