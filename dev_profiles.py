"""Local development runs only. Never change the live desktop policy."""
import argparse, fcntl, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BUILD=ROOT/'build'
PROFILES=ROOT/'Profiles'
MODELS=('compact','qwen38','bolt','glimmer','inkling','qwen4','gemma')

def plan(profile,mode,args,settings):
    if profile not in ('A','B') or settings['profile']!=profile:raise ValueError('Invalid development profile')
    if mode=='context':
        if not args:raise ValueError('Specify a model, e.g. qwen4:32@desktop')
        for task in args:
            if not re.fullmatch(r'[a-z0-9]+:(32|64|128|256)(@[A-Za-z0-9.-]+)?',task) or task.split(':')[0] not in MODELS:
                raise ValueError('Expected model:32, :64, :128 or :256 with optional @variant')
        return ROOT,[sys.executable,'-B','-u',str(BUILD/'rf-context-speed.py'),*args],{}
    if mode not in ('qwen4','cost') or args:raise ValueError('Qwen4 comparisons take no extra arguments')
    cfg=settings['qwen4'];width=cfg['width'];reserve=cfg['reserve_mib']
    if mode=='cost':reserve=cfg.get('cost_reserve_mib',reserve)
    if width not in range(2,9) or reserve not in (1536,1792,2048,2304):raise ValueError('Invalid Qwen4 settings')
    folder=BUILD/'rf-final-validation'
    trial=['RF_UNIVERSAL','stock','both'] if mode=='qwen4' else ['RF_COST','0','1']
    return folder,['tools/native-python/bin/python','-Bu','confirm-speed.py','qwen4',*trial],dict(
        RF_PRELIM='1' if mode=='cost' else '0',
        STQ_RESERVE=str(reserve),STQ_CTX='32768',WIDTH=str(width),STQ_EVERY='1',STQ_DECAY='0.85',
        RF_HOT=str(folder/'logs/hot-1798023568420009953/expert.bin'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',choices=['A','B'],default='B');p.add_argument('--run',action='store_true')
    p.add_argument('mode',choices=['context','qwen4','cost']);p.add_argument('tasks',nargs='*');a=p.parse_args()
    base=PROFILES/a.profile;settings=json.loads((base/'settings.json').read_text())
    cwd,cmd,opts=plan(a.profile,a.mode,a.tasks,settings)
    dest=base/'runs'/f'{time.time_ns()}-{a.mode}'
    meta=dict(profile=a.profile,settings=settings,command=cmd,options=opts,output=str(dest))
    print(json.dumps(meta,indent=2),flush=True)
    if not a.run:return
    os.umask(0o077);dest.mkdir(parents=True)
    (dest/'plan.json').write_text(json.dumps(meta,indent=2))
    env={k:os.environ[k] for k in ('HOME','PATH','LANG','USER','XDG_RUNTIME_DIR') if k in os.environ}
    env.update(opts,RF_DEV_OUTPUT=str(dest),RF_DEV_PROFILE=a.profile)
    with (BUILD/'rf-gpu.lock').open('a') as lock,(dest/'run.log').open('x') as log:
        if a.mode!='context':fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        result=subprocess.run(cmd,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
    (dest/'exit-code').write_text(str(result.returncode)+'\n')
    raise SystemExit(result.returncode)

if __name__=='__main__':main()
