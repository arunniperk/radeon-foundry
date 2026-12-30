"""Private single-GPU pack experiments. No persistent conversation cache."""
from pathlib import Path

MUSE='Muse-Glimmer-1.5-30B-STQ-3.00bpw-Attn3.50.basalt'
QWEN='Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt'
TUNING={'interval2':('--adapt-every','2'),'swaps16':('--adapt-swaps','16'),
        'swaps8':('--adapt-swaps','8'),'suffix0':('--suffix-draft','0'),
        'suffix8':('--suffix-draft','8'),'decay70':('--adapt-decay','0.70')}


def launch(profiles,folder,model,k,variant,hot):
    if model not in ('glimmer','qwen4') or k not in (32,64,128,256,512):
        raise ValueError('Unsupported test')
    mode,depth,kv,*extra=variant.split('-')
    disk=extra in (['disk1'],['disk2'],['disk4'])
    scale=model=='qwen4' and len(extra)==1 and extra[0] in ('t85','t100','t115','t130')
    eager=model=='glimmer' and extra in (['eager'],['eager','vision'])
    tuning=TUNING.get(extra[0]) if len(extra)==1 and model=='qwen4' else None
    if mode!='tempest' or not 0<=int(depth)<=32 or kv not in ('nvfp4','q4_0','k8v5','int8') or (not tuning and not scale and not disk and not eager and extra not in ([],['vision'])):
        raise ValueError('Unsupported options')
    if disk and (model!='qwen4' or kv=='nvfp4' or int(depth)>8):raise ValueError('Invalid disk layout')
    if model=='glimmer' and kv not in ('nvfp4','int8'):raise ValueError('Unknown Muse cache format')
    if model=='glimmer' and not eager:
        raise ValueError('Muse lazy KV quarantined after HIP memory fault; explicit eager allocation required')
    src=profiles/'C/tempest/src'
    base=profiles.parent/'build/rf-final-validation'
    path=(base/'models'/QWEN if model=='qwen4' else Path.home()/'Models/Muse-Glimmer-1.5-30B/Tempest'/MUSE)
    args=[str(base/'tools/native-python/bin/python'),'-m','serve.server','--engine-bin',str(src/'bin/tempest'),
          '--model',str(path.resolve(strict=True)),'--host','127.0.0.1','--port','8081','--max-context',str(k*1024),
          '--max-running','1','--spec',depth,'--vram-reserve-mib','1536','--kv',kv,'--vision','dynamic' if variant.endswith('-vision') else 'off']
    if model=='qwen4':
        args+=['--drafter','dflash2','--ple-io','direct','--expert-profile',str(hot),'--adapt-every','1','--adapt-decay','0.85']
        if tuning:
            flag,value=tuning
            if flag in args:args[args.index(flag)+1]=value
            else:args.extend(tuning)
    if disk:
        cache=folder/'kv-scratch'
        cache.mkdir(mode=0o700)
        args+=['--kv-disk',str(cache),'--kv-resident','20480','--kv-disk-stride',extra[0][-1]]
    env={'PYTHONPATH':str(src),'BASALT_KV_COW':'0'}
    if scale:
        args[args.index('--engine-bin')+1]=str(src.parent/'selection/tempest')
        env['RF_THRESHOLD05']=extra[0][1:]
    if eager:
        env['BASALT_KV_LAZY_VMM']='0'
        args[args.index('--engine-bin')+1]=str(src.parent/'flat/tempest')
    return ['/usr/bin/env','HOME='+str(folder),*args],env


def verified(model,variant,row):
    args=row['command']
    try:
        depth,kv=variant.split('-')[1:3]
        expected={'--max-context':str(row.get('ctx',32768)),'--max-running':'1','--kv':kv,'--spec':depth,
                  '--vram-reserve-mib':'1536','--vision':'dynamic' if variant.endswith('-vision') else 'off'}
        if model=='qwen4':
            expected.update({'--ple-io':'direct','--drafter':'dflash2','--adapt-every':'1','--adapt-decay':'0.85'})
            if '--expert-profile' not in args:return False
        elif model!='glimmer':return False
        if '-disk' in variant:
            expected.update({'--kv-disk-stride':variant[-1],'--kv-resident':'20480'})
        scale=variant.split('-')[-1]
        if scale in TUNING:expected.update([TUNING[scale]])
        scaled=scale in ('t85','t100','t115','t130')
        eager='eager' in variant.split('-')[3:]
        return (row.get('reserve_mib')==1536 and row['options'].get('BASALT_KV_COW',None if eager else '0')=='0'
                and Path(args[args.index('--model')+1]).name==(QWEN if model=='qwen4' else MUSE)
                and args[args.index('--engine-bin')+1].endswith('/tempest/flat/tempest' if eager else '/tempest/graph/tempest' if scale=='graph' else '/tempest/selection/tempest' if scaled else '/tempest/src/bin/tempest')
                and row['options'].get('RF_THRESHOLD05')==(scale[1:] if scaled else None)
                and all(args.count(flag)==1 and args[args.index(flag)+1]==value for flag,value in expected.items())
                and ('--kv-disk' in args)==('-disk' in variant)
                and row['options'].get('BASALT_KV_LAZY_VMM')==('0' if eager else None))
    except (ValueError,IndexError):return False


def paired(log,model,soak=False):
    from muse100 import load,qualify
    rows=load(log,16 if soak else 3,90 if soak else 1,model)
    if len(rows)!=4:raise ValueError('Need four launches')
    if rows[0]['variant'].startswith('tempest-'):
        rows=[rows[1],rows[0],rows[3],rows[2]]
    if not rows[1]['variant'].startswith('tempest-'):raise ValueError('Missing candidate')
    result=qualify(rows,model)
    if model=='qwen4':
        result['both_over_200']=all(x['pooled_tps']>200 for x in rows[1:3])
    return result


def direct_evidence(log,soak=False):
    import json
    root=Path(Path(log).read_text().splitlines()[0])
    result=paired(log,'qwen4',soak)
    counts=[]
    for path in sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1])):
        row=json.loads(path.read_text())
        if any(x.get('effort')!='none' for x in [row['check'],row['warm_coding'],*row['runs']]):
            raise ValueError('Mixed reasoning settings')
        counts.append(draft_counts(row['runs']))
    if len(counts)!=4:raise ValueError('Missing trial')
    result['drafts_in_launch_order']=counts
    result['workload']='direct coding, thinking off'
    result['eligible']=False  # Different task from the frozen v0.3 comparison.
    return result


def draft_counts(runs):
    drafts=[r['draft'] for r in runs]
    if not drafts or not all('draft_n' in d and 'draft_n_accepted' in d for d in drafts):return None
    if any(not 0<=d['draft_n_accepted']<=d['draft_n'] for d in drafts):raise ValueError('Invalid draft totals')
    return dict(offered=sum(d['draft_n'] for d in drafts),accepted=sum(d['draft_n_accepted'] for d in drafts))


def native_log(folder):
    paths=list(folder.glob('.cache/basalt/*/engine.log'))
    if len(paths)!=1:raise ValueError('Expected one isolated worker log')
    return paths[0].read_text(errors='replace')


def screen(log):
    import json,re
    from muse100 import load
    rows=load(log,5,1,'qwen4')
    root=Path(Path(log).read_text().splitlines()[0])
    files=sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1]))
    for p,row in zip(files,rows,strict=True):
        v=row['variant']
        if not verified('qwen4',v,json.loads(p.read_text())):raise ValueError('Wrong setup')
        if '-t' in v:
            matches=re.findall(r'RF_THRESHOLD05 (\d+) (\d+) (\d+)',native_log(p.parent))
            if not matches or any('t'+m[0]!=v.split('-')[-1] for m in matches):raise ValueError('Missing selector evidence')
            row['decisions'],row['changed']=map(int,matches[-1][1:])
            if row['changed']>row['decisions']:raise ValueError('Bad counter')
    return rows


def checks(log):
    import json
    from q4_quality import cases,score
    root=Path(Path(log).read_text().splitlines()[0])
    data=[]
    for path in sorted(root.glob('*/report.json')):
        r=json.loads(path.read_text())
        v=r['variant']
        if (r.get('error') or not verified(r['model'],v,r) or r['runtime']['stop_reason']
                or r['peak']>15850 or r['hot']>=100 or r['ctx']!=32768):
            raise ValueError('Incomplete or unsafe run')
        metrics={}
        for name,_,expected in cases():
            if name not in r['quality']:continue
            q=r['quality'][name]
            passed=score(name,q['answer'],expected) and q['finish']=='stop' and (name!='ledger' or q['prompt']>=28000)
            if passed!=q['exact']:raise ValueError('Incorrect scoring')
            metrics[name]={k:q[k] for k in ('prompt','tokens','exact','seconds','prefill','decode') if k in q}
        if 'ledger' not in metrics or (v.endswith('-vision') and len(metrics)!=6):raise ValueError('Missing checks')
        data.append(dict(model=r['model'],variant=v,peak_mib=r['peak'],hot_c=r['hot'],checks=metrics))
    if not data:raise ValueError('Missing reports')
    return data


def validate_sweep(log,model,variants,minimum=5,seconds=1):
    from muse100 import load
    rows=load(log,minimum,seconds,model)
    if [r['variant'] for r in rows]!=variants:raise ValueError('Incomplete sweep')
    return rows


def kv_comparison(log):
    a='tempest-16-nvfp4';b='tempest-16-int8'
    rows=validate_sweep(log,'glimmer',[a,b,b,a])
    return dict(launches=rows,gains=[100*(rows[i]['pooled_tps']/rows[j]['pooled_tps']-1)
                                     for i,j in ((1,0),(2,3))])


def graph_evidence(log):
    import json
    from muse100 import load
    rows=load(log,24,90,'glimmer')
    root=Path(Path(log).read_text().splitlines()[0])
    files=sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1]))
    for p,row in zip(files,rows,strict=True):
        r=json.loads(p.read_text())
        row['extra_warmups']=len(r.get('graph_warmups',[]))
        row['process_mib']=[x['client_vram_mib'] for x in r['runs']]
        if not row['variant'].endswith('-graph'):continue
        counts=[x['graphs'] for x in r['runs']]
        if min(counts)<1 or sorted(counts)!=counts:raise ValueError('No usable graph trace')
        row['capture_count']=counts
    return rows
