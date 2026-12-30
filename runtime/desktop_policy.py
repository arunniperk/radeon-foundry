"""Local RX 9070 XT policy. Consider only explicitly tested launcher variants."""
import json
import math
import statistics
import os
from pathlib import Path

LIMIT=15850
# Frozen pre-round measurements, separate from a rolling desktop calibration.
EXPERIMENTAL={'compact':82.10,'qwen38':82.77,'bolt':83.13,'glimmer':95.34,
              'inkling':168.84,'qwen4':174.07,'gemma':223.67}

def compare(model,rate,control):
    baseline=EXPERIMENTAL[model]
    return {'vs_experimental':100*(rate/baseline-1),'vs_control':100*(rate/control-1),
            'threshold':1.05*max(control,baseline),'speed_pass':rate>=1.05*max(control,baseline)}
SSD=Path('/run/media') / Path.home().name / 'strata-offload'

def cache_args(model,enabled,root=SSD):
    """Experimental Bolt only. Never silently write to the system disk."""
    if model!='bolt' or not enabled or not root.is_mount():return []
    target=root/'rf-private-bolt-kv'
    try:
        target.mkdir(mode=0o700,exist_ok=True)
        info=target.lstat()
        if target.is_symlink() or not target.is_dir() or info.st_uid!=os.getuid() or info.st_mode&0o077:return []
    except OSError:return []
    return ['--cache-ram','512','--cache-disk',str(target),'--cache-disk-max-size','4096','--cache-disk-min-tokens','1024']
WINDOWS=(32,64,128,256)
VARIANTS={'qwen4':('packed','balanced','hot'), 'inkling':('greedy',),
          'bolt':('8-4','8-3','8-5','12-4','6-3','8-2'), 'compact':('0-368-stock','0-352-stock','0-344-stock')}
VARIANTS.update(qwen38=('3-2304-0.4','4-2304-0.5'),
                glimmer=('12-tuned','15-adaptive','15-dynamic'),gemma=('2048',))
IDLE={'qwen4':1536,'inkling':850,'bolt':1350,'compact':1550,'qwen38':1400,'glimmer':1200,'gemma':1100}

def capacity(model,k):
    if type(k)!=int or k not in WINDOWS: raise ValueError('Select 32, 64, 128 or 256K')
    return k*1024-(256 if k>32 and model in ('glimmer','compact') else 0)

def calibrate(rows):
    groups={}; reject=set()
    for row in rows:
        m=row.get('model');v=row.get('variant');pair=m,v
        if m not in VARIANTS or v not in (*VARIANTS[m],'desktop') or row.get('ctx')!=32768: continue
        runs=row.get('runs',[])
        if (row.get('error') or not 0<row.get('idle',0)<row.get('peak',0)<=LIMIT or
            row.get('check',{}).get('answer','').strip().rstrip('.')!='112' or len(runs)!=2 or
            any(t.get('tokens')!=1024 or not 0<(t.get('decode') or 0)<math.inf for t in runs)):
            reject.add(pair);continue
        groups.setdefault(pair,[]).append(row)
    result={}
    for (m,v),samples in groups.items():
        if len(samples)<2 or (m,v) in reject or v=='desktop':continue
        controls=groups.get((m,'desktop'),[])
        if len(controls)<2 or (m,'desktop') in reject:continue
        reference=[statistics.harmonic_mean(t['decode'] for t in s['runs']) for s in controls]
        if min(reference)<.90*max(reference):continue
        rates=[statistics.harmonic_mean(t['decode'] for t in s['runs']) for s in samples]
        if min(rates)<.90*max(rates) or not compare(m,min(rates),statistics.median(reference))['speed_pass']:continue
        if max(s['peak'] for s in samples)>LIMIT-128:continue
        extra=math.ceil(max(s['peak']-s['idle'] for s in samples))
        result.setdefault(m,[]).append(dict(variant=v,rate=round(statistics.median(rates),2),
            experimental=EXPERIMENTAL[m],threshold=compare(m,min(rates),statistics.median(reference))['threshold'],
            launches=len(samples),extra=extra,limit=min(IDLE[m],LIMIT-extra-128)))
    return {m:sorted(v,key=lambda x:-x['rate']) for m,v in result.items()}

def select(table,m,ctx,used):
    if ctx<32768:raise ValueError('Below the 32K minimum')
    if ctx==32768:
        for profile in table.get(m,[]):
            if (profile.get('experimental')==EXPERIMENTAL.get(m) and profile.get('launches',0)>=2
                and profile['rate']>=profile.get('threshold',math.inf)>=EXPERIMENTAL[m]*1.05
                and profile['variant'] in VARIANTS.get(m,()) and 0<used<=min(profile['limit'],IDLE[m])):
                return profile['variant']
    return 'desktop'

def confirmed(profile,row):
    """Require an independent launcher replay at full capacity and unrounded speed."""
    runs=row.get('runs',[])
    if (row.get('ctx')!=32768 or row.get('error') or row.get('variant')!='selected'
        or row.get('selected')!=profile['variant'] or not 0<row.get('idle',0)<=profile['limit']
        or not row['idle']<row.get('peak',0)<=LIMIT-128
        or row.get('check',{}).get('answer','').strip().rstrip('.')!='112'
        or len(runs)!=2 or any(t.get('tokens')!=1024 or not 0<(t.get('decode') or 0)<math.inf for t in runs)):
        return False
    rate=statistics.harmonic_mean(t['decode'] for t in runs)
    return rate>=max(profile['threshold'],.95*profile['rate'],1.05*EXPERIMENTAL[row['model']])

def apply(v,m,args,env,greedy):
    if v=='desktop':return
    if v not in VARIANTS.get(m,()):raise ValueError('Uncalibrated variant')
    if m=='inkling':args[-1]=greedy
    elif m=='qwen4':
        env.update(STQ_RESERVE='1792' if v=='balanced' else '1536',WIDTH='8')
        if v=='hot':
            for field in ('STQ_KV','STQ_PLE'):env.pop(field,None)
    elif m=='bolt':
        layers,depth=v.split('-')
        args[args.index('--n-cpu-moe')+1]=layers
        args[args.index('--spec-draft-n-max')+1]=depth
    elif m=='compact':env['RF_EXL_SPLIT']=v.split('-')[1]
    elif m=='qwen38':
        depth,reserve,threshold=v.split('-')
        args[-1]=depth;env.update(QWEN38_PMIN=threshold,QWEN38_RESERVE=reserve)
    elif m=='glimmer':
        depth,mode=v.split('-');env['GLIMMER_SPEC']=f'32:{depth}:1024:{mode}:q4'
    elif m=='gemma':env.update(GEMMA_ENGINE='boosts-adaptive',GEMMA_MTP='4',GEMMA_RESERVE=v,UBATCH='256')

def records(logs):
    seen=set()
    for log in logs:
        root=Path(log).read_text().splitlines()[0]
        for path in Path(root).glob('*/report.json'):
            if path.resolve() not in seen:
                seen.add(path.resolve());yield json.loads(path.read_text())

if __name__=='__main__':
    import sys
    print(json.dumps(calibrate(records(sys.argv[1:])),indent=2,sort_keys=True))
