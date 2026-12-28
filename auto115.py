"""Revalidate one calibrated 32K Qwen4 preset, with a dedicated GPU lease."""
import fcntl,hashlib,json,os,subprocess,time
from pathlib import Path
from calibrate115 import choose,PROFILE,TRIALS
from dev_profiles import ROOT,BUILD
from gpu_devices import primary
from runtime115 import Guard,read_sample

def checked(path,parse=False):
    expected={name:digest for digest,name in (line.split('  ',1) for line in (PROFILE.parent/'verification115.sha256').read_text().splitlines())}
    payload=path.read_bytes()
    digest=hashlib.sha256(payload).hexdigest()
    if expected.get(str(path.relative_to(ROOT)))!=digest:raise ValueError('Evidence or kernel changed: '+path.name)
    return (digest,json.loads(payload)) if parse else digest

def launch(workload,execute):
    base=PROFILE.parent
    with (BUILD/'rf-gpu.lock').open('a') as lease:
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        board=primary();hw=next(board.glob('hwmon/hwmon*'))
        snapshot=read_sample(board,hw);Guard().sample(*snapshot)
        digest,data=checked(PROFILE,parse=True)
        if set(data)!=set(TRIALS):raise ValueError('Incomplete calibration series')
        decision=choose(data,snapshot[1],snapshot[0],workload)
        opts=decision['settings'].copy()
        if opts['STQ_SWAPS']=='auto':opts.pop('STQ_SWAPS')
        kernel=base/'kernels'/opts['RF_SAVED_KERNEL']/'basalt'
        if not Path(opts['RF_HOT']).is_file():raise ValueError('Missing expert profile')
        decision.update(evidence_sha256=digest,kernel_sha256=checked(kernel),initial_sample=snapshot)
        print(json.dumps({k:v for k,v in decision.items() if k!='gains_pct'}),flush=True)
        if not execute:return
        dest=base/'runs'/f'{time.time_ns()}-auto'
        os.umask(0o077);dest.mkdir(parents=True)
        (dest/'plan.json').write_text(json.dumps(decision,indent=2));print(dest,flush=True)
        env={k:os.environ[k] for k in ('HOME','PATH','LANG','USER','XDG_RUNTIME_DIR') if k in os.environ}
        env.update(opts,RF_DEV_OUTPUT=str(dest),RF_DEV_PROFILE='B')
        with (dest/'run.log').open('x') as log:
            run=subprocess.run(['tools/native-python/bin/python','-Bu','confirm-speed.py','qwen4','RF_CALIBRATED','control',decision['selected']],cwd=BUILD/'rf-final-validation',env=env,stdout=log,stderr=subprocess.STDOUT)
        if run.returncode:raise RuntimeError('Replay failed: '+str(dest/'run.log'))
        runtime,=dest.glob('*/*.runtime.json');telemetry=json.loads(runtime.read_text())
        if telemetry['stop_reason'] or not telemetry['samples']:raise ValueError('Incomplete guard record')
        server=runtime.with_suffix('').with_suffix('.log').read_text(errors='replace')
        if not any(all(x in line.split() for x in ['ctx=32768','drafter=dflash2','spec=8','reserve=1536MiB']) for line in server.splitlines() if line.startswith('[server] ')) or 'scale=115' not in server:raise ValueError('Wrong engine flags')
        _,a,b,_,_,path=(dest/'run.log').read_text().splitlines()[-1].split()
        rows=json.loads(Path(path).read_text())['results']
        if len(rows)!=9 or not all(r['check'] is True for r in rows[:-1]) or any(rows[i]['tokens']!=1024 for i in (5,8)):raise ValueError('Incomplete replay')
        record=dict(adventure=float(a),sqlite=float(b),pooled=2/(1/float(a)+1/float(b)),guard=telemetry,selected=decision['selected'])
        (dest/'summary.json').write_text(json.dumps(record,indent=2));print(json.dumps(record))
