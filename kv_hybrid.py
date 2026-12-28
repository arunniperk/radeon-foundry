"""Isolated GGUF admission and attention-cache path checks on the reference PC."""
import fcntl,json,os,re,subprocess,sys,time
from pathlib import Path
from kvmem_probe import ROOT,LAB,primary,hip_id,metrics,check
from runtime115 import Guard,read_sample

MODELS={'bolt':('Nemotron-3.5-Bolt/*REAP50*.gguf',40),
        'qwen38':('Qwen3.8-Flash-Next-122B/IQ2_XS/*00001*.gguf',8),
        'inkling':('Inkling-2-Mini/*IQ3_XXS.gguf',20)}

def trial(name,rows,budget,ctx=32768):
    pattern,layers=MODELS[name]
    model,=(Path.home()/'Models').glob(pattern)
    if ctx not in (32768,65536,131072,262144) or not 2<=rows<=ctx//6 or budget not in (0,2048,4096,8192,16384):raise ValueError('Unsafe configuration')
    gpu=primary();hw=next(gpu.glob('hwmon/hwmon*'))
    deadline=time.monotonic()+590
    until=time.monotonic()+35
    while int((gpu/'mem_info_vram_used').read_text())>1900*1048576 and time.monotonic()<until:time.sleep(.25)
    check(gpu,hw,1900)
    if budget and (name!='bolt' or os.getenv('RF_BOLT_FILTER')!='1'):raise ValueError('Unverified hybrid path')
    sensor=Guard();sensor.sample(*read_sample(gpu,hw))
    out=LAB/'hybrid'/f'{name}-{time.time_ns()}';out.mkdir(mode=0o700,parents=True)
    text='Storage room clear.\n'*(rows//2)
    suffix='<think></think>' if name=='bolt' else '<think>\n\n</think>\n\n'
    (out/'prompt').write_text('<|im_start|>user\nRead this ledger.\n'+text+'The unique checkword for crate ALPHA is LARCH.\n'+text+'What is the checkword for crate ALPHA? Reply only with the word.<|im_end|>\n<|im_start|>assistant\n'+suffix)
    args=[LAB/'hip/bin/llama-kvmem-cli','-m',model,'--device','ROCm0','-ngl',str(layers),'-c',str(ctx),'-b','512','-ub','128','-n','16','--no-prompt','--kv-dtype','q8_0','-f',out/'prompt']
    if budget:args+=['--kvmem','--kvmem-budget',str(budget),'--kvmem-gen-reserve','512','--kvmem-host-mib','4096','--kvmem-disk-mib','0','--kvmem-method','retrieval']
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),ROCR_VISIBLE_DEVICES=hip_id(),KVMEM_PERF='1')
    if name=='bolt' and budget and os.getenv('RF_BOLT_FILTER')=='1':
        if not (LAB/'bolt/libllama.so.1').is_file():raise RuntimeError('Missing Bolt overlay')
        env['LD_LIBRARY_PATH']=str(LAB/'bolt')
    start=time.monotonic();print(out,flush=True)
    with (out/'engine.log').open('w') as log,(out/'answer').open('w') as reply:
        p=subprocess.Popen(args,stdout=reply,stderr=log,env=env)
        try:
            while p.poll() is None:
                sensor.sample(*read_sample(gpu,hw))
                if time.monotonic()>deadline:raise TimeoutError('launch limit')
                time.sleep(.08)
        finally:
            if p.poll() is None:p.kill();p.wait()
    log=(out/'engine.log').read_text(errors='replace');answer=(out/'answer').read_text(errors='replace').strip()
    data=metrics(log);hybrid='KVMem hybrid (attn=slot-pool recr=stock)' in log
    ok=p.returncode==0 and 'ROCm0 (AMD Radeon RX 9070 XT) (0000:0d:00.0)' in log and bool(re.search(r'n_ctx_seq\s+=\s+'+str(ctx)+r'\b',log)) and data.get('STAGE_prefill_n',0)>0
    if budget:ok=ok and hybrid and data.get('STORAGE_host_bytes',0)>0 and data.get('STORAGE_errors')==data.get('STORAGE_disk_bytes')==0
    else:ok=ok and not hybrid and 'STORAGE_host_bytes' not in data
    row=dict(model=name,ctx=ctx,budget=budget,rows=rows,elapsed=round(time.monotonic()-start,2),status=p.returncode,exact=answer=='LARCH',verified=ok,**sensor.summary(),**data)
    (out/'result.json').write_text(json.dumps(row));print(name,budget,p.returncode,ok,repr(answer[:60]),data.get('STAGE_prefill_n'),row['elapsed'],round(row['peak_used_mib']),flush=True)
    return row

if __name__=='__main__':
    with (ROOT/'build/rf-gpu.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for arg in sys.argv[1:]:
            name,*numbers=arg.split(':');r=trial(name,*map(int,numbers))
            if not r['verified']:raise SystemExit(1)
