"""Private workstation replay. Requires the existing Foundry desktop service files."""
import sys,os,time,threading,signal,json,statistics
from runtime115 import Guard,read_sample
from pathlib import Path
from dev_profiles import plan as preset,PROFILES
sys.path.insert(0,str(Path.home()/'.local/share/rf-launcher'))
os.environ.pop('RF_AUTO_RESOURCES',None)
import foundry as f
if os.environ.get('RF_STAGED_TABLE'):f.TABLE=json.loads(Path(os.environ['RF_STAGED_TABLE']).read_text())
prompt='Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.'
root=Path(os.getenv('RF_DEV_OUTPUT',Path(__file__).resolve().parent))/('ctx-'+str(time.time_ns()))
root.mkdir(mode=0o700);print(root,flush=True)
base=f.baseline
def plan(key,used):
    cwd,args,env,port=base(key,used)
    if variant:
        assert k==32
        if variant.startswith('kv-') and variant not in ('kv-312host','kv-312full'):
            mode=variant[3:]
            if model in ('qwen4','qwen38') and mode in ('full','host'):
                if model=='qwen4':env.update(STQ_KV='int8',STQ_RESERVE='3072')
                if mode=='host':
                    script=cwd/('run.sh' if model=='qwen4' else 'qwen38.py')
                    if model=='qwen4':
                        src=script.read_text().replace('stq_opts=()', 'stq_opts=(--kv-resident 20480)')
                        args=['bash','-c',src,str(script),'qwen4']
                    else:
                        src=script.read_text().replace("args=['--pack'", "args=['--kv-resident','20480','--pack'")
                        args=[args[0],'-c',f'__file__={str(script)!r}'+chr(10)+src,*args[2:]]
                    assert src!=script.read_text()
            elif model=='glimmer' and mode in ('q4','q6'):
                env['GLIMMER_SPEC']=f'32:15:1024:tuned:{mode}'
            elif model=='compact' and mode in ('full','host'):
                env.update(RF_EXL_SPLIT='352',EXL3_SPARSE_KV_SYSMEM_LAYERS='-1' if mode=='host' else '0')
            else:raise ValueError(variant)
        elif variant=='desktop':pass
        elif model=='qwen38' and variant in ('4-2304-0.4','4-2304-0.5','3-2304-0.5','4-1536-0.5','4-1536-0.4','3-1536-0.5','4-1536-0.45'):
            args[-1],env['QWEN38_RESERVE'],env['QWEN38_PMIN']=variant.split('-')
        elif model=='bolt' and variant in ('8-4','8-4-p15','8-4-t6','8-3','8-3-ub64'):
            args[args.index('--n-cpu-moe')+1]='8'
            args[args.index('--spec-draft-n-max')+1]=variant.split('-')[1]
            if variant.endswith('p15'):args[args.index('--spec-draft-p-min')+1]='0.15'
            if variant.endswith('t6'):args[args.index('-t')+1]='6'
            if variant.endswith('ub64'):args[args.index('-ub')+1]='64'
        elif model=='glimmer' and variant in ('15-tuned','13-tuned','14-tuned','15-packed'):
            depth,mode=variant.split('-');env['GLIMMER_SPEC']=f'32:{depth}:1024:{mode}:q4'
        elif model=='inkling' and variant in ('greedy','r17','depth7','p65'):
            args[-1]='32:7:p0.7' if variant=='depth7' else '32:6:p0.7'
            if variant=='p65':args[-1]='32:6:p0.65'
            if variant=='r17':env['IE_INK_R17_Q4_VER']='1'
        elif variant=='selected':
            cwd,args,env,port=production(key,used)
            row['selected']=f.profile(key,used)
        elif variant in f.desktop_policy.VARIANTS.get(model,()):
            if used>f.desktop_policy.IDLE[model]:raise RuntimeError('Desktop too busy for this profile')
            f.desktop_policy.apply(variant,model,args,env,f.inkling_local.PROFILES['greedy'])
        elif model=='qwen4' and variant in ('fixed115','packed115','tile32'):
            if used>1100:raise RuntimeError('Qwen4 idle guard')
            kernel,digest=('draft115-tile4-groups32','5e2a678c4e607c2c4f08766a4612f240f0fedc5774dd9cd4f435a94784d74fb8') if variant=='tile32' else ('draft115','2b234323d2bc7c985ac4a26321f8a63e9e533e5ba9c7ac6de3260f39d2871afb')
            cwd,_,env=preset('B','kernel',[kernel],json.loads((PROFILES/'B/settings.json').read_text()))
            f.qwen4_local.verify(PROFILES/'B/kernels'/kernel/'basalt',digest)
            env.update(RF_DEV_OUTPUT=str(root),RF_DEV_PROFILE='B')
            if variant!='fixed115':env.update(STQ_KV='nvfp4',STQ_PLE='direct')
        elif model=='qwen4':
            if used>1536:raise RuntimeError('Qwen4 idle guard')
            env=f.qwen4_local.settings(False,{})
            if variant in ('packed','balanced','wave','accept'):
                env.update(STQ_KV='nvfp4',STQ_PLE='direct')
                if variant in ('wave','accept'):env['RF_'+variant.upper()]='1'
                if variant=='balanced':env['STQ_RESERVE']='1792'
            elif variant=='fast':env.update(STQ_DECAY='0.7')
            elif variant!='hot':raise ValueError(variant)
        elif model=='inkling':
            args[-1]=f.inkling_local.PROFILES[variant]
        elif model=='gemma':
            env.update(GEMMA_ENGINE='boosts-adaptive',GEMMA_MTP='4',GEMMA_RESERVE=variant,UBATCH='256')
        elif model=='bolt':
            layers,depth=variant.split('-')
            args[args.index('--n-cpu-moe')+1]=layers
            args[args.index('--spec-draft-n-max')+1]=depth
        elif model=='compact' and variant in ('312-mtp1','312-mtp2','312-mtp3','312-base','312-vision','312-direct','312-ledger','kv-312host','kv-312full'):
            cwd=PROFILES/'B/strata-exl3'
            tools=PROFILES.parent/'build/rf-release-test/tools'
            weights=Path.home()/'Models/Mistral-5-Nano-95B/Strata-EXL3'
            if not (weights/'SHA256SUMS').is_file():raise ValueError('Unverified 3.12 pack')
            port=18085
            small=variant in ('312-direct','312-ledger','kv-312host','kv-312full')
            args=[str(tools/'glimmer/bin/python'),str(cwd/'src/tools/run_exl3.py'),'--family','mistral5',
                  '--engine-bin',str(cwd/'hip/strata'),'--model-dir',str(weights/'NemoChonk-Nano-95B-A7B-Preview-sc_3.12bpw'),
                  '--gpu','0','--reserve','3072' if small else '2304','--cpu','auto','--max-context','32768','--prefill','512' if small else '2048',
                  '--kv','q8_0','--draft','mtp','--spec',variant[-1] if variant.startswith('312-mtp') else '0' if variant=='312-base' else '2','--port',str(port)]
            args+=['--engine-log',str(f.HERE/'native.log')]
            if small:args+=['--prompt-cache','0']
            if variant.startswith('kv-312'):args+=['--kv-resident','16384' if variant=='kv-312host' else '0']
            if variant in ('312-vision','312-direct'):
                args+=['--vision','cpu','--vision-exe',str(cwd/'vision/bin/strata-vision'),'--mmproj',str(next((weights/'vision').glob('mmproj-*.gguf')))]
            env=dict(PYTHONPATH=str(tools/'native-python/lib/python3.12/site-packages'),STRATA_EXL3_CPU_MAX_ISA='avx2')
        elif model=='compact':
            depth,split,mode=variant.split('-')
            env.update(RF_EXL_SPLIT=split,COMPACT_EXL_SPEC=f'32:{depth}:1024:{mode}:q4')
        else:raise ValueError(model)
        if os.getenv('RF_RECHECK')=='1':
            reserve={'qwen38':'QWEN38_RESERVE','qwen4':'STQ_RESERVE','gemma':'GEMMA_RESERVE'}.get(model)
            if reserve:env[reserve]='1536'
            if model=='bolt':args[args.index('--fit-target')+1]='1536'
            row['reserve_mib']=1536 if reserve or model=='bolt' else None
        row.update(variant=variant,options=env,command=args[:2] if args[1:2]==['-c'] else args,idle=used)
    if port==8096:
        flag='COMPACT_EXL_SPEC' if model=='compact' else 'GLIMMER_SPEC'
        env[flag]=str(k)+':'+env[flag].split(':',1)[1]
    row['profile']=env.get('STQ_RESERVE') or env.get('GEMMA_RESERVE') or env.get('GLIMMER_SPEC') or env.get('COMPACT_EXL_SPEC') or args[-1]
    return cwd,args,env,port
production=f.plan
f.plan=plan
def abort(*a):raise TimeoutError('Trial timeout')
signal.signal(signal.SIGALRM,abort)
def ask(text,n,quality=False):
    body=dict(model=p.alias,temperature=0,messages=[dict(role='user',content=text)],max_tokens=n)
    if p.port in (8096,18085):body['reasoning_effort']='none' if variant=='312-direct' else 'low'
    else:body['seed']=42
    start=time.monotonic()
    with f.connect(p.port,'POST','/v1/chat/completions',json.dumps(body),p.headers,360 if quality else 145) as r:
        if r.status!=200:raise RuntimeError('HTTP '+str(r.status)+' '+r.read(200).decode(errors='replace'))
        obj=json.load(r)
    dt=time.monotonic()-start;u=obj['usage'];tokens=u['completion_tokens']
    rate=(obj.get('timings') or {}).get('predicted_per_second') or u.get('completion_tokens_per_sec') or u.get('response_token/s')
    result=dict(tokens=tokens,prompt=u.get('prompt_tokens'),decode=float(rate) if rate else None,wall=tokens/dt,finish=obj['choices'][0]['finish_reason'])
    if n==768 or quality:result['answer']=(obj['choices'][0]['message'].get('content') or '').strip()[-(4096 if quality else 100):]
    return result
def watch(self,proc):
    guard=Guard()
    while proc.poll() is None:
        try:
            guard.sample(*read_sample(self.gpu,self.hw))
        except Exception as exc:
            self.reason='Board guard: '+str(exc)
            with f.contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)
            break
        row['peak']=round(guard.peak_used_mib,3)
        row['hot']=max(guard.peak_memory_c,guard.peak_junction_c)
        row['runtime']=guard.summary()
        time.sleep(.1)
f.Pool.watch=watch
for task in sys.argv[1:]:
    task,_,variant=task.partition('@')
    model,*sizes=task.split(':');key=next(key for key,v in f.MODELS.items() if v[1]==model)
    for k in map(int,sizes or [64,128,256]):
        f.change(key,k);ctx=f.MODELS[key][2]
        name,_,_,desc=f.MODELS[key];f.MODELS[key]=(name,model,ctx,desc)
        f.HERE=root/(f'{model}-{k}'+(f'-{variant}-{len(list(root.iterdir()))}' if variant else ''));f.HERE.mkdir();p=f.Pool();done=threading.Event()
        row=dict(model=model,k=k,ctx=ctx,peak=0,runs=[],variant=variant)
        if k!=32 or not variant:raise ValueError('Use model:32@variant')
        try:
            signal.alarm(585)
            deadline=time.monotonic()+40
            while p.used()>f.desktop_policy.IDLE[model]:
                if time.monotonic()>deadline:raise RuntimeError('Idle VRAM admission timeout')
                time.sleep(.25)
            p.start(key);row['warm']=ask('Say hello.',96)
            if os.getenv('RF_WARM_CODING')=='1':
                row['warm_coding']=ask(prompt,1024)
                if row['warm_coding']['tokens']!=1024:raise ValueError('Incomplete coding warm-up')
            if variant.startswith('kv-'):
                from q4_quality import cases,score
                name,text,expected=list(cases())[-2]
                t=time.monotonic();answer=ask(text,1024,True)
                answer.update(seconds=round(time.monotonic()-t,3),exact=score(name,answer['answer'],expected) and answer['prompt']>=28000 and answer['finish']=='stop')
                row['quality']={name:answer};print(name,answer,flush=True)
                continue
            if variant in ('312-vision','312-direct','312-ledger'):
                from q4_quality import cases,score
                tests=list(cases());row['quality']={}
                for name,text,expected in (tests[-2:-1] if variant=='312-ledger' else [tests[-1],*tests[:-1]]):
                    result=ask(text,768,True)
                    result['exact']=score(name,result['answer'],expected)
                    row['quality'][name]=result
                    print(name,result['prompt'],result['exact'],flush=True)
                if not all(x['exact'] for x in row['quality'].values()):raise ValueError('Check non-exact replies')
                continue
            start=time.monotonic()
            duration=int(os.environ.get('RF_SOAK','0'))
            if not 0<=duration<=360:raise ValueError('Invalid sustained duration')
            while len(row['runs'])<(3 if os.getenv('RF_RECHECK')=='1' else 2) or time.monotonic()-start<duration:
                row['runs'].append(ask(prompt if not duration else prompt+f' Name the world Ember{len(row["runs"])}.',1024))
            row['duration']=time.monotonic()-start
            if variant:row['check']=ask('What is 14 times 8? Reply with just the number.',768)
            for m in ['decode','wall']:
                if all(r[m] for r in row['runs']):row[m]=round(statistics.harmonic_mean(r[m] for r in row['runs']),2)
        except Exception as e:row['error']=p.reason or str(e)
        finally:
            signal.alarm(0);done.set();p.stop()
            (f.HERE/'report.json').write_text(json.dumps(row,indent=2))
            print(model,k,variant,row.get('decode'),row.get('wall'),row['peak'],[(r['prompt'],r['tokens']) for r in row['runs']],row.get('error',''),row.get('check',{}).get('answer',''),flush=True)
        if p.reason or row['peak']>15850 or 'Board guard' in row.get('error',''):
            sys.exit('Board guard stopped the batch')
        if row.get('error'):sys.exit(row['error'])
