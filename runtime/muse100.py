"""Measure 32K decode on changing requests and export anonymous test results."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

from desktop_policy import EXPERIMENTAL
from stability05 import summarize

def gemv_options(mode):
    if mode in ('0','1','2'):return {'EXL3_GEMV':mode}
    if mode in ('u1','u2','u4'):return {'EXL3_GEMV_WMMA_U':mode[1:]}
    if mode=='split0':return {'EXL3_GEMV_SPLITK':'0'}
    if mode=='lds':return {'EXL3_GEMV_LDS':'1'}
    if mode=='had0':return {'EXL3_GEMV_FUSED_HAD':'0'}
    raise ValueError('Invalid GEMV mode')

def iq_options(variant):
    switches={'iq-control':{},'iq-single':{'STRATA_IQ_MT_MIN':'1'},
              'iq-near':{'STRATA_IQ_PREFETCH':'1024'},'iq-far':{'STRATA_IQ_PREFETCH':'4096'},
              'iq-equal':{'STRATA_MTP_HIP_PRIO':'0'},'iq-grid':{'STRATA_IQ_STAGE_GRID_MMVQ':'1'}}
    if variant not in switches:raise ValueError('Unsupported IQ variant')
    return dict(QWEN38_RESERVE='1536',QWEN38_PMIN='0.4',**switches[variant])


def load(log, minimum, seconds,model='glimmer',excluded=None):
    root=Path(Path(log).read_text().splitlines()[0])
    rows=[]
    for p in sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1])):
        data=json.loads(p.read_text())
        if (excluded is not None and data.get('error')=='Idle VRAM admission timeout'
                and data.get('model')==model and data.get('peak')==0 and data.get('runs')==[]):
            excluded.append(dict(variant=data['variant'],reason=data['error']))
            continue
        result=summarize(data,model,data['variant'],seconds)
        if data['variant'].startswith('transition-'):
            from transition05 import counters
            result.update(counters(p.with_name('engine.log').read_text(),data['variant'].partition('-')[2],result['replies']))
        if data['variant'].startswith('fast-traffic-'):
            counters=data['traffic']
            result['miss_pct']=100*sum(r['misses'] for r in counters)/sum(r['lookups'] for r in counters)
            result['logical_mb_per_token']=sum(r['expert_read_mb'] for r in counters)/(1024*len(counters))
        if data['variant'].startswith('cpu-'):
            if '28 layers, avx2, 7 threads' not in p.with_name('engine.log').read_text():raise ValueError('Wrong worker tier')
            if data['variant'].startswith('cpu-h'):
                import re
                width=int(data['variant'][5:])
                text=p.with_name('engine.log').read_text()
                if width and f'Using hybrid drafting: {width} tokens' not in text:raise ValueError('No hybrid configuration')
                result['suffix_rounds_min']=max([int(n) for n in re.findall(r'RF_SUFFIX05 \d+ (\d+)',text)] or [0])
        if data['variant'].startswith('fuse-'):
            count=p.with_name('engine.log').read_text().count('RF_MUSE_FUSE05 configured')
            if bool(count)!=(data['variant']=='fuse-interior'):raise ValueError('Missing verification kernel')
            result['configured']=count
        if data['variant'].startswith('cb-'):
            marker='RF_CB05 host='+str(int(data['variant']=='cb-host'))
            if marker not in p.with_name('engine.log').read_text().splitlines():raise ValueError('Missing codebook setup')
        if data['variant'].startswith('fast-'):
            usage=[r.get('client_vram_mib') for r in data['runs']]
            if all(isinstance(v,(int,float)) and v>0 for v in usage):
                result['client_vram_mib']=usage
        if data['variant'].startswith('place-'):
            import re
            moves=re.findall(r'RF_FAST05 moves=(\d+)',p.with_name('engine.log').read_text())
            if (data['variant']=='place-balanced' and (len(moves)!=1 or int(moves[0])<=0)) or (data['variant']=='place-control' and moves):
                raise ValueError('Unverified expert placement')
            result['moves']=int(moves[0]) if moves else 0
        if data['variant'].startswith('block-'):
            result['verified_windows']=verified_blocks(p.with_name('engine.log').read_text())
        if data['variant']=='wait-2':
            import re
            samples=re.findall(r'RF_WAIT05 (\d+) prep_us ([\d.]+) wait_us ([\d.]+)',p.with_name('engine.log').read_text())
            if not samples or int(samples[-1][0])<1024:raise ValueError('No readback evidence')
            n,prep,wait=samples[-1]
            result.update(windows=int(n),cpu_prep_us=float(prep),wait_us=float(wait),checked=32)
        if data['variant'].startswith(('phase-','fold-')):
            logtext=p.with_name('engine.log').read_text()
            result['geometry']=geometry(logtext,data['variant'].partition('-')[2])
        if result['replies']<minimum or data['warm_coding']['tokens']!=1024:
            raise ValueError('Incomplete run')
        result['idle']=data['idle']
        result['trend']=result.pop('memory_trend')['status']
        result['rates']=[r['decode'] for r in data['runs']]
        result['wall_tps']=statistics.harmonic_mean(r['wall'] for r in data['runs'])
        rows.append(result)
    return rows


def paired_screen(log,model,minimum=5,seconds=1):
    """Include only counts of equal response hashes; keep generated text private."""
    rows=load(log,minimum,seconds,model)
    summary=qualify(rows,model)
    root=Path(Path(log).read_text().splitlines()[0])
    reports=[json.loads(p.read_text()) for p in sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1]))]
    if len({(r.get('order','forward'),r.get('world_offset',0)) for r in reports})!=1:
        raise ValueError('Different prompt order or offset')
    summary['matching_responses']=matching_responses([r['runs'] for r in reports])
    return summary


def matching_responses(batches):
    if len(batches)!=4 or not batches[0] or len({len(batch) for batch in batches})!=1:
        raise ValueError('Need equal ABBA batches')
    if any(len(row.get('text_digest',''))!=64 for batch in batches for row in batch):
        raise ValueError('Missing response digest')
    return [sum(x['text_digest']==y['text_digest'] for x,y in zip(batches[i],batches[j]))
            for i,j in [(0,1),(3,2),(0,3),(1,2)]]


def verified_blocks(text):
    marker='RF_BLOCK05 checked=32 blocks= '
    if 'RF_BLOCK05 greedy token mismatch' in text or marker+'32\n' not in text or marker+'1024\n' not in text:
        raise ValueError('No validated greedy block execution')
    return 32


def geometry(text,mode):
    import re
    result={}
    # This HIP runtime reports 32 multiprocessors (paired compute units).
    for phase,heads,layers,groups,factor in zip(('draft','verify'),(8,2),(5,52),(8,4),map(int,mode.split('-'))):
        prefix=f'RF_PHASE05 {phase} {mode} kvh {heads} programs '
        matches=re.findall(re.escape(prefix)+r'(\d+) splits (\d+)',text)
        if len(matches)!=layers:raise ValueError('Wrong layer count: '+phase)
        for programs,splits in matches:
            if int(programs)!=groups or int(splits)!=max(1,min(32*factor//groups,128)):
                raise ValueError('Unexpected RX 9070 XT split count')
        result[phase]=sorted(set((int(n),int(s)) for n,s in matches))
    return result


CONTROLS={'glimmer':'head0','compact':'0-352-stock','qwen38':'4-1536-0.5'}

def acceptance(log):
    import re
    root=Path(Path(log).read_text().splitlines()[0])
    results=[]
    for p in sorted(root.glob('*/report.json'),key=lambda p:int(p.parent.name.split('-')[-1])):
        data=json.loads(p.read_text())
        if data['variant']!='split-2-q4-15':continue
        summary=summarize(data,'glimmer',data['variant'],90)
        rates=[x['decode'] for x in data['runs']]
        rounds=[(int(a),int(b)) for a,b in re.findall(r'draft (\d+)/(\d+)',p.with_name('engine.log').read_text()) if int(b)>1000]
        if len(rounds)!=len(rates)+1 or len(rates)!=16:raise ValueError('Expected one warmup and 16 replies')
        counts=rounds[1:]
        if any(b%15 or not 0<=a<=b for a,b in counts):raise ValueError('Invalid fixed-width counts')
        offered=sum(b for a,b in counts)
        results.append(dict(order=data.get('order','forward'),tps=summary['pooled_tps'],stable=summary['stable'],
                            acceptance=sum(a for a,b in counts)/offered,peak_mib=summary['peak_mib'],
                            estimated_ms_per_round=sum(1024/t for t in rates)*15000/offered,
                            correlation=statistics.correlation(rates,[a/b for a,b in counts]),rates=rates,counts=counts))
    return results


def qualify(rows,model='glimmer'):
    a,b,c,d=rows
    control=({'glimmer':'split-2-q4-15','qwen4':'packed'}[model]
             if b['variant'].startswith('tempest-') else CONTROLS[model])
    if model=='qwen38' and b['variant'].startswith('fast-'):control='fast-control'
    if model=='qwen38' and b['variant'].startswith('fast-traffic-'):control='fast-traffic-control'
    if model=='compact' and b['variant'] in ('cpu-prefetch','cpu-packed','cpu-both'):control='cpu-control'
    if model=='compact' and b['variant'] in ('cpu-p360','cpu-p352'):control='cpu-packed'
    if model=='compact' and b['variant'] in ('cpu-h4','cpu-h8'):control='cpu-h0'
    if model=='glimmer' and b['variant']=='fuse-interior':control='fuse-control'
    if model=='glimmer' and b['variant'].startswith('transition-'):control='transition-100'
    if model=='compact' and b['variant']=='place-balanced':control='place-control'
    if model=='glimmer' and b['variant']=='wait-2':control='split-2-q4-15'
    if model=='glimmer' and b['variant']=='cb-device':control='cb-host'
    if model=='glimmer' and b['variant'].startswith('block-'):
        control='mix-fixed' if b['variant']=='block-2-wide' else 'split-2-q4-15'
    if model=='glimmer' and b['variant'].startswith(('phase-','fold-')):
        control='phase-2-2'
    if [a['variant'],d['variant']]!=[control,control] or b['variant']!=c['variant'] or b['variant']==control:
        raise ValueError('Expected the registered control and a reversed pair')
    if len({r['replies'] for r in rows})!=1:
        raise ValueError('Unequal prompt counts')
    gains=[100*(x['pooled_tps']/y['pooled_tps']-1) for x,y in ((b,a),(c,d))]
    candidate=[b,c]
    speed=all(r['pooled_tps']>max(100,EXPERIMENTAL[model]) for r in candidate)
    sustained=speed and all(r['stable'] and r['seconds']>=90 and r['replies']>=16 for r in candidate)
    matched=max(abs(x['idle']-y['idle']) for x,y in ((b,a),(c,d)))<=128
    drift=100*abs(a['pooled_tps']/d['pooled_tps']-1)
    return dict(v03=EXPERIMENTAL[model],gains=gains,over100=speed,sustained=sustained,
                idle_matched=matched,control_drift=drift,eligible=sustained and matched and drift<=5 and min(gains)>2,
                launches=rows)


def confirm(path,model):
    rows=load(path,5,1,model)
    if len(rows)<4:raise ValueError('Incomplete screen')
    control=CONTROLS[model]
    if model=='glimmer' and all(r['variant'].startswith('transition-') for r in rows):control='transition-100'
    if model=='qwen38' and all(r['variant'].startswith('fast-') for r in rows):control='fast-control'
    if model=='compact' and all(r['variant'].startswith('place-') for r in rows):control='place-control'
    if model=='glimmer' and any(r['variant']=='wait-2' for r in rows):control='split-2-q4-15'
    if model=='glimmer' and any(r['variant']=='cb-device' for r in rows):control='cb-host'
    if model=='glimmer' and all(r['variant'].startswith(('phase-','fold-')) for r in rows):
        control='phase-2-2'
    if model=='glimmer' and any(r['variant'].startswith('block-') for r in rows):
        control='split-2-q4-15'
        if not all(r['variant']==control or r['variant'].startswith('block-') for r in rows):
            raise ValueError('Mixed block sampler screen')
    best=max((r for r in rows if r['variant']!=control),key=lambda r:r['pooled_tps'])
    print('Fastest screen',best['variant'],best['pooled_tps'],flush=True)
    if best['pooled_tps']<=100:return
    if best['variant']=='block-2-wide':control='mix-fixed'
    env=dict(os.environ,RF_DEV_OUTPUT=str(path.parent.resolve()),RF_WARM_CODING='1',RF_MIN_REPLIES='16',RF_SOAK='90',RF_MATCH_IDLE05='1')
    for name in ('RF_HELDOUT05','RF_SECOND_WARMUP','RF_RESTORED05'):env.pop(name,None)
    arms=[control,best['variant'],best['variant'],control]
    out=path.with_name(path.stem+'-confirm.log')
    with out.open('x') as log:
        subprocess.run([sys.executable,'-Bu',str(Path(__file__).with_name('final_workstation.py')),
                        *[model+':32@'+s for s in arms]],env=env,stdout=log,check=True)
    result=qualify(load(out,16,90,model),model)
    print({k:v for k,v in result.items() if k!='launches'})


def export(folder, names):
    models={'mistral':'compact','workers':'compact','muse':'glimmer','q4split':'glimmer','qwen38':'qwen38','draft':'qwen38',
             'window':'glimmer','sweep':'compact','tile':'glimmer','dma':'compact','iq':'qwen38','select':'glimmer',
             'mix':'glimmer','rank':'compact','short':'glimmer','gemv':'glimmer','split-depth':'glimmer','wmma':'glimmer','block':'glimmer','phase':'glimmer'}
    models.update(handshake='qwen38',transition='glimmer')
    result={}
    for name in names:
        model=models[name]
        excluded=[]
        rows=load(folder/(name+'.log'),5,1,model,excluded)
        for retry in sorted(folder.glob(name+'-retry*.log')):
            if retry.stem.endswith('-confirm'):continue
            rows.extend(load(retry,5,1,model,excluded))
        if (not rows and not excluded) or len({x['variant'] for x in rows})!=len(rows):
            raise ValueError('Missing or duplicate variant')
        trial=dict(model=model,v03=EXPERIMENTAL[model],screen=rows,excluded=excluded)
        pairs=sorted(folder.glob(name+'*-confirm.log'))
        pairs=[p for p in pairs if p.name==name+'-confirm.log' or p.name.startswith(name+'-retry')]
        if len(pairs)>1:raise ValueError('Ambiguous confirmation')
        if pairs:
            confirmation=qualify(load(pairs[0],16,90,model),model)
            if confirmation['launches'][1]['variant'] not in {x['variant'] for x in rows}:
                raise ValueError('Unscreened variant')
            trial['confirmation']=confirmation
        result[name]=trial
    return result


if __name__=='__main__':
    if sys.argv[1]=='--export':
        print(json.dumps(export(Path(sys.argv[2]),sys.argv[3:]),indent=2,allow_nan=False))
    else:
        confirm(Path(sys.argv[1]),sys.argv[2])
