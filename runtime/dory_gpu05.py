"""Guarded one-loop Dory GPU sweep, using independent names for all trials."""
import json
from pathlib import Path
import sys
from dory_report05 import placement05, read
from dory_tune05 import DEFAULT, ROOT, compare_outputs, decision, launch, variant


def verify():
    trace = ROOT/'gdn-check.log'
    folder = Path(trace.read_text().splitlines()[0])
    placement = placement05((ROOT/'gdn/parity.log').read_text(),
                            (folder/'engine.log').read_text(errors='replace'))
    smoke, = read(trace)
    if not smoke.get('gdn') or not smoke['checks']['math']['exact']:
        raise ValueError('GPU smoke check failed')
    return placement


def pick(rows):
    if len(rows)<3 or any(not r.get('gdn') or r['loops']!=1 or r['context']!=32768 or
            r['cache']!='per_loop' or not r['checks']['math']['exact'] or
            r['total']!=r['offloaded'] or len(r['rates'])!=2 for r in rows):
        raise ValueError('Inconsistent GPU sweep')
    stock=DEFAULT+(1,False)
    if variant(rows[0])!=stock or variant(rows[-1])!=stock:
        raise ValueError('Missing GPU controls')
    best=max(rows[1:-1],key=lambda r:r['pooled_tps'])
    return variant(best) if best['pooled_tps']>1.02*max(rows[0]['pooled_tps'],rows[-1]['pooled_tps']) else stock


def trial(label, mode, *options):
    flags=['--gdn','--rows',str(mode[4]),*options]
    if mode[5]:flags.append('--projections')
    log=ROOT/(label+'.log')
    if log.exists():
        row,=read(log)
    else:
        row=launch(label,mode[:4],*flags)
    if variant(row)!=mode or not row.get('gdn'):
        raise ValueError('Wrong GPU dispatch')
    return row


def run():
    result={'parity':verify()}
    stock=DEFAULT+(1,False)
    modes=[stock,*[(n,*DEFAULT[1:],r,False) for r in (1,2) for n in (1,2,4)],
           (8,'whole','f16','auto',1,False),(8,'opt','f16','auto',1,False),
           (8,'default','q8_0','auto',1,False),(8,'default','q4_0','auto',1,False),stock]
    screen=[trial(f'hip-screen-{i}',mode) for i,mode in enumerate(modes)]
    winner=pick(screen)
    result.update(screen=screen,winner=winner)
    modes=[stock,winner,winner,stock] if winner!=stock else [stock,stock]
    sustained=[trial(f'hip-long-{i}',mode,'--sustain') for i,mode in enumerate(modes)]
    result['sustained']=sustained
    if winner!=stock:
        result['decision']=decision(sustained)
        result['matched_outputs']=compare_outputs([ROOT/f'hip-long-{i}.log' for i in range(4)])
    quality=trial('hip-accuracy',winner,'--quality','--recall','--replies','0')
    result['quality']=quality
    result['all_exact']=set(quality['checks'])=={'math','trace','code','number','order','ledger'} and all(
        check['exact'] for check in quality['checks'].values())
    (ROOT/'hip-sweep.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(winner,result.get('decision'),result['all_exact'])


if __name__=='__main__':
    if sys.argv[1:]!=['--run']:raise SystemExit('Use --run after numerical and graph placement checks')
    run()
