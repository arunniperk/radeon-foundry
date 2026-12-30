"""Workstation-only PolyStrata synthetic recall probe. No history or disk KV."""
import fcntl,json,os,re,subprocess,sys,time
from pathlib import Path
from kv_hybrid import MODELS,ROOT,LAB,primary,hip_id,check,Guard,read_sample

def trial(name,rows,budget,generate=False):
    if name not in ('inkling','qwen38') or rows not in (16,1200,4800) or budget not in (0,4096):raise ValueError(name)
    model,=(Path.home()/'Models').glob(MODELS[name][0]);gpu=primary();hw=next(gpu.glob('hwmon/hwmon*'))
    start=time.monotonic()
    while int((gpu/'mem_info_vram_used').read_text())>1900*1048576 and time.monotonic()-start<35:time.sleep(.25)
    check(gpu,hw,1900);guard=Guard();guard.sample(*read_sample(gpu,hw))
    out=LAB/'hybrid'/f'poly-{name}-{time.time_ns()}';out.mkdir(mode=0o700,parents=True);print(out,flush=True)
    def vocab(op,data):
        with (out/'vocab.log').open('a') as log:
            return subprocess.check_output([LAB/'kv_vocab',model,op],text=True,input=data,stderr=log,timeout=15)
    text='Storage room clear.\n'*(rows//2)
    prompt='Read this ledger.\n'+text+'The unique checkword for crate ALPHA is LARCH.\n'+text+'What is the checkword for crate ALPHA? Reply only with the word.'
    if generate:prompt=prompt.split('What is the checkword')[0]+'Write a self-contained Python text adventure game with 12 rooms, puzzles, save/load and tests. Include complete runnable code.'
    if name=='inkling':prompt='<|message_system|><|content_text|>Thinking effort level: 0<|end_message|><|message_user|><|content_text|>'+prompt+'<|end_message|><|message_model|><|content_text|>'
    else:prompt='<|im_start|>user\n'+prompt+'<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
    ids=vocab('encode',prompt).split()
    args=[LAB/'poly-hip/strata-poly','--model',model,'--batch','0','--max-context','32768','--prompt-batch','256','--kv','q8_0','--window','1','--no-draft','--lookup','0','--threads','7','--vram-reserve-mib','3072','--ram-experts-mib','-1','--serve','--cpu-share','0']
    if name=='qwen38':args+=['--ple-gguf',str(model).replace('00001-of','00002-of')]
    if budget:args+=['--kvmem-budget',str(budget),'--kvmem-gen-reserve','1024','--kvmem-host-mib','4096']
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),ROCR_VISIBLE_DEVICES=hip_id(),KVMEM_POLY_STORAGE_METRICS='1',KVMEM_POLY_DECODE_METRICS='1')
    limit=192 if generate else 16
    cmd=f'GEN {limit} temperature=0 seed=17 '+('query_begin=0 query_end=0 ' if budget else '')+','.join(ids)+'\n'
    with (out/'engine.log').open('w') as log,(out/'reply').open('w') as reply:
        p=subprocess.Popen(args,stdout=reply,stdin=subprocess.PIPE,stderr=log,env=env,text=True)
        try:
            while True:
                guard.sample(*read_sample(gpu,hw))
                if time.monotonic()-start>560:raise TimeoutError('launch limit')
                try:p.communicate(cmd,timeout=.1);break
                except subprocess.TimeoutExpired:cmd=None
        finally:
            if p.poll() is None:p.kill();p.wait()
    log=(out/'engine.log').read_text(errors='replace');reply=(out/'reply').read_text()
    tokens=re.findall(r'^T (\d+)',reply,re.M);answer=vocab('decode',' '.join(tokens)).split('<|end_message|>')[0].strip() if tokens else ''
    done=re.search(r'^DONE (\d+) (\d+) (\S+) (\S+)',reply,re.M)
    result=dict(model=name,budget=budget,rows=rows,prompt=len(ids),status=p.returncode,answer=answer,exact=answer=='LARCH',completed=bool(done and int(done[2])==len(ids) and p.returncode==0),timing=done.groups() if done else None,metrics=[l[:300] for l in log.splitlines() if 'KVMEM_' in l],**guard.summary())
    result['managed_verified']=bool(re.search(r'KVMEM_STORAGE host_bytes=[1-9]\d* .*disk_bytes=0 .*errors=0',log) and 'kv_rows=4096 kv_capacity=5120' in log and 'KVMEM_QUERY source=' in log)
    if generate:
        result.pop('answer');result['exact']=None
        result['completed'] &= len(tokens)==limit and int(done[1])==limit and float(done[4])>0 if done else False
        if result['completed']:result['decode_tps']=(limit-1)*1000/float(done[4])
    (out/'result.json').write_text(json.dumps(result));print({k:v for k,v in result.items() if k not in ('metrics',)},flush=True)
    return result['completed'] and (generate or result['exact']) and (not budget or rows==16 or result['managed_verified'])

if __name__=='__main__':
    with (ROOT/'build/rf-gpu.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for arg in sys.argv[1:]:
            name,rows,budget=arg.split(':')
            if not trial(name,int(rows),int(budget),os.getenv('RF_KV_GENERATE')=='1'):sys.exit(1)
