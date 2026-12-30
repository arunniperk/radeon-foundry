"""Run isolated 32K engine changes in both orders. Never modifies a live profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from muse100 import paired_screen,export


TRIALS = dict.fromkeys(('interior','codebook'),'glimmer')
TRIALS.update(dict.fromkeys(('prefetch05','pack05','pack-prefetch05','suffix4','suffix8'),'compact'))
TRIALS.update(dict.fromkeys(('traffic-hot','traffic-cap','traffic-wide','traffic-recent'),'qwen38'))


def collect(directory, names):
    result={}
    for name in names:
        if name=='transition':
            result.update(export(directory,[name]))
            continue
        model=TRIALS[name]
        screen=paired_screen(directory/(name+'.log'),model)
        confirm=directory/(name+'-confirm.log')
        if max(r['pooled_tps'] for r in screen['launches'][1:3])>100:
            check=paired_screen(confirm,model,16,90)
            if [r['variant'] for r in screen['launches']]!=[r['variant'] for r in check['launches']]:
                raise ValueError('Confirmation used different settings')
            screen['confirmation']=check
        elif confirm.exists():
            raise ValueError('Unexpected confirmation for '+name)
        result[name]=screen
    return result


def run(log, model, control, candidate, long=False):
    log=Path(log).resolve()
    if log.exists():
        raise FileExistsError(log)
    calls=[model+':32@'+name for name in (control,candidate,candidate,control)]
    env={k:v for k,v in os.environ.items() if not k.startswith(('RF_','STRATA_','EXL3_','QWEN38_'))}
    replies,seconds=(16,90) if long else (5,1)
    env.update(RF_DEV_OUTPUT=str(log.parent), RF_WARM_CODING='1', RF_MIN_REPLIES=str(replies),
               RF_SOAK=str(seconds), RF_RECHECK='1', RF_MATCH_IDLE05='1')
    with log.open('x') as out:
        subprocess.run([sys.executable,'-Bu',str(Path(__file__).with_name('final_workstation.py')),*calls],
                       env=env,stdout=out,check=True)
    result=paired_screen(log,model,replies,seconds)
    rates=[round(x['pooled_tps'],3) for x in result['launches']]
    print(log.stem,rates,json.dumps({k:v for k,v in result.items() if k!='launches'}),flush=True)
    if not long and max(x['pooled_tps'] for x in result['launches'][1:3])>100:
        run(log.with_name(log.stem+'-confirm.log'),model,control,candidate,True)
    return result


if __name__=='__main__':
    if sys.argv[1:2]==['--collect']:
        print(json.dumps(collect(Path(sys.argv[2]),sys.argv[3:] or [*TRIALS,'transition']),indent=2,allow_nan=False))
        sys.exit(0)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('model',choices=['compact','glimmer','qwen38'])
    parser.add_argument('control')
    parser.add_argument('candidate')
    options=parser.parse_args()
    run(**vars(options))
