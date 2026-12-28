"""Local development runs only. Never change the live desktop policy."""
import argparse, fcntl, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BUILD=ROOT/'build'
PROFILES=ROOT/'Profiles'
MODELS=('compact','qwen38','bolt','glimmer','inkling','qwen4','gemma')
CACHE={'interval':('STQ_EVERY','1','2'),'decay':('STQ_DECAY','0.85','0.70'),'swaps':('STQ_SWAPS','auto','16')}
CACHE.update(ram=('STQ_PLE','direct','ram'),rows=('STQ_ROWS','1048576','4194304'))
CACHE['drive']=('RF_PLE_DRIVE','system','dedicated')

def plan(profile,mode,args,settings):
    if profile not in ('A','B') or settings['profile']!=profile:raise ValueError('Invalid development profile')
    if mode=='context':
        if not args:raise ValueError('Specify a model, e.g. qwen4:32@desktop')
        for task in args:
            if not re.fullmatch(r'[a-z0-9]+:(32|64|128|256)(@[A-Za-z0-9.-]+)?',task) or task.split(':')[0] not in MODELS:
                raise ValueError('Expected model:32, :64, :128 or :256 with optional @variant')
        return ROOT,[sys.executable,'-B','-u',str(BUILD/'rf-context-speed.py'),*args],{}
    if mode=='cache':
        if profile!='B' or len(args)!=1 or args[0] not in CACHE:raise ValueError('Choose interval, decay, swaps, ram or rows for Profile B')
        folder,command,opts=plan(profile,'kernel',['draft115'],settings)
        if args[0] in ('rows','drive'):opts['STQ_PLE']='direct'
        return folder,command[:-3]+list(CACHE[args[0]]),opts
    if mode=='kernel':
        if profile=='B' and len(args)==1 and args[0] in ('draft115','draft115-tile4','draft115-tile4-groups32','draft115-tile4-groups48'):
            folder,command,opts=plan(profile,mode,['tile4'],settings)
            config=settings.get('qwen4',{})
            if config.get('draft_scale_pct',115)!=115:
                raise ValueError('Saved comparison requires 115%')
            opts.update(RF_SAVED_KERNEL=args[0],RF_SCALE='115')
            if args[0]=='draft115':return folder,command[:-3]+['RF_SCALE','100','115'],opts
            return folder,command[:-3]+['RF_SAVED_KERNEL','draft115',args[0]],opts
        if profile!='B' or len(args)!=1 or args[0] not in ('tile4','groups32','groups48'):
            raise ValueError('Profile B kernel: tile4, groups32 or groups48')
        folder=BUILD/'rf-final-validation'
        return folder,['tools/native-python/bin/python','-Bu','confirm-speed.py','qwen4','RF_DENSE4','0','1'],dict(
            RF_PRELIM='1',RF_SAVED_KERNEL=args[0],STQ_RESERVE='1536',STQ_CTX='32768',WIDTH='8',
            STQ_EVERY='1',STQ_DECAY='0.85',RF_HOT=str(folder/'logs/hot-1798023568420009953/expert.bin'))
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
    p.add_argument('--profile',choices=['A','B'],default='B');p.add_argument('--run',action='store_true');p.add_argument('--reverse',action='store_true')
    p.add_argument('mode',choices=['context','qwen4','cost','kernel','cache','auto']);p.add_argument('tasks',nargs='*');a=p.parse_args()
    if a.mode=='auto':
        if a.profile!='B' or a.reverse or len(a.tasks)>1:p.error('Use auto [adventure|sqlite|pooled] in B')
        from auto115 import launch
        launch(a.tasks[0] if a.tasks else 'pooled',a.run)
        return
    base=PROFILES/a.profile;settings=json.loads((base/'settings.json').read_text())
    cwd,cmd,opts=plan(a.profile,a.mode,a.tasks,settings)
    keys=tuple(cmd[-2:])
    if a.reverse:
        if a.mode not in ('kernel','cache'):p.error('--reverse requires a kernel or cache pair')
        cmd[-2:]=reversed(keys)
    dest=base/'runs'/f'{time.time_ns()}-{a.mode}'
    meta=dict(profile=a.profile,settings=settings,command=cmd,options=opts,output=str(dest))
    if a.mode in ('kernel','cache'):
        names=keys if cmd[-3]=='RF_SAVED_KERNEL' else [opts['RF_SAVED_KERNEL']]
        meta['binaries']={}
        for name in names:
            path=base/'kernels'/name/'basalt'
            if a.run and not os.access(path,os.X_OK):raise SystemExit(f'Saved kernel unavailable: {name}')
            if path.is_file():meta['binaries'][name]=hashlib.sha256(path.read_bytes()).hexdigest()
        if a.run and a.tasks==['ram'] and int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0]) < 24*1024**2:
            raise SystemExit('Host RAM guard: need 24 GiB available')
    print(json.dumps(meta,indent=2),flush=True)
    if not a.run:return
    os.umask(0o077);dest.mkdir(parents=True)
    (dest/'plan.json').write_text(json.dumps(meta,indent=2))
    env={k:os.environ[k] for k in ('HOME','PATH','LANG','USER','XDG_RUNTIME_DIR') if k in os.environ}
    env.update(opts,RF_DEV_OUTPUT=str(dest),RF_DEV_PROFILE=a.profile)
    with (BUILD/'rf-gpu.lock').open('a') as lock,(dest/'run.log').open('x') as log:
        if a.mode!='context':fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        result=subprocess.run(cmd,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
    if a.mode in ('kernel','cache') and result.returncode==0:
        (dest/'exit-code').write_text('1\n')
        from dense_report import report
        summary=json.dumps(report(dest/'run.log',keys),indent=2)
        (dest/'summary.json').write_text(summary+'\n')
        print(summary)
    (dest/'exit-code').write_text(str(result.returncode)+'\n')
    raise SystemExit(result.returncode)

if __name__=='__main__':main()
