"""Isolated synthetic recall. SSD spill requires a private temporary directory."""
import argparse, fcntl, json, os, re, subprocess, time
from pathlib import Path
from gpu_devices import hip_id, primary
from qwen4_local import check

ROOT=Path(__file__).resolve().parents[2]
LAB=ROOT/'Profiles/B/kvmem'
MODEL=Path.home()/'Models/Gemma-4-26B/gemma-4-26B_q4_0-it.gguf'

def prompt(rows):
    return ('<|turn>user\nRead the ledger and answer the question at the end.\n'+
        'Storage room clear.\n'*(rows//2)+'The unique checkword for crate ALPHA is LARCH.\n'+
        'Storage room clear.\n'*(rows//2)+'What is the checkword for crate ALPHA? Reply only with the word.<turn|>\n<|turn>model\n<|channel>thought\n<channel|>')

def metrics(log):
    data={}
    for k,line in re.findall(r'^KVMEM_(TRACE|STAGE|STORAGE|GEN_WALL) (.*)$',log,re.M):
        for name,n in re.findall(r'\b(\w+)=([0-9]+(?:\.[0-9]+)?)\b',line):
            if k!='TRACE' or name=='n_prompt':data[k+'_'+name]=float(n)
    return data

def verified(log, data, budget):
    return (budget > 0 and 'ROCm0 (AMD Radeon RX 9070 XT) (0000:0d:00.0)' in log
            and 'KVMem iSWA (base=slot-pool offload, swa=native window)' in log
            and f' budget={budget} gen_reserve=512 ' in log
            and data.get('STORAGE_errors') == data.get('STORAGE_disk_bytes') == 0
            and data.get('STORAGE_disk_budget') == 0
            and 0 < data.get('STORAGE_host_bytes', 0) <= 4096 * 1048576
            and data.get('TRACE_n_prompt', 0) > 0)

def run(budget,rows,context=32768,spill=None,window=False,decode=False):
    if context not in (32768,65536,131072,262144) or rows*5+128>context:raise ValueError('Invalid capacity')
    gpu=primary()
    if gpu.name!='0000:0d:00.0': raise RuntimeError('Unexpected PCI device')
    hw=next(gpu.glob('hwmon/hwmon*'));check(gpu,hw,1900)
    if not budget and not window and context>32768:raise ValueError('Full SWA exceeds the tested VRAM budget')
    if window and budget:raise ValueError('Native rolling window requires KVMem off')
    exe=LAB/'hip/bin'/('native-window' if window else 'llama-kvmem-cli')
    out=LAB/'runs'/str(time.time_ns());out.mkdir(mode=0o700,parents=True)
    text=prompt(rows)
    if decode:
        text=text.replace('What is the checkword for crate ALPHA? Reply only with the word.', 'Write a complete Python inventory system to track these crates, including SQLite migrations, a CLI, CSV exports and comprehensive tests. Include all source code.')
    (out/'prompt').write_text(text)
    args=[exe,'-m',MODEL,'--device','ROCm0','-ngl','24','-c',str(context),'-b','512','-ub','128','-n','16','--no-prompt','--kv-dtype','q8_0','-f',out/'prompt']
    if decode:args[args.index('-n')+1]='384'
    if budget:args+=['--kvmem','--kvmem-budget',str(budget),'--kvmem-gen-reserve','512','--kvmem-host-mib','4096','--kvmem-disk-mib','0','--kvmem-method','retrieval']
    if spill:
        if not budget:raise ValueError('SSD requires KVMem')
        args[args.index('--kvmem-host-mib')+1]='64'
        args[args.index('--kvmem-disk-mib')+1]='1024'
        args+=['--kvmem-disk-path',str(spill)]
    peak=hot=0;start=time.monotonic();print(out,flush=True)
    with (out/'engine.log').open('w') as log,(out/'answer').open('w') as answer:
        env={k:v for k,v in os.environ.items() if not k.startswith(('KVMEM_','HIP_VISIBLE','CUDA_VISIBLE'))}
        p=subprocess.Popen(args,stdout=answer,stderr=log,env=dict(env,ROCR_VISIBLE_DEVICES=hip_id(),KVMEM_PERF='1'))
        try:
            while p.poll() is None:
                check(gpu,hw,15850)
                peak=max(peak,int((gpu/'mem_info_vram_used').read_text())/1048576)
                hot=max(hot,*(int((hw/f'temp{i}_input').read_text())/1000 for i in (2,3)))
                if time.monotonic()-start>575:raise TimeoutError('Test cap')
                time.sleep(.08)
        finally:
            if p.poll() is None:p.kill();p.wait()
    log=(out/'engine.log').read_text(errors='replace');data=metrics(log)
    if p.returncode:raise RuntimeError('KVMem launch failed. See '+str(out/'engine.log'))
    answer=(out/'answer').read_text(errors='replace').strip().split('<turn|>')[0].strip()
    result=dict(budget=budget,rows=rows,context=context,peak=round(peak,2),hot=hot,exact=answer=='LARCH',elapsed=round(time.monotonic()-start,2),**data)
    result['gpu_kv_mib']=sum(map(float,re.findall(r'ROCm0 KV buffer size =\s+([\d.]+) MiB',log)))
    result['window']=window
    if decode:
        result.pop('exact');result['full_decode']=data.get('GEN_WALL_n')==384
    path_ok='ROCm0 (AMD Radeon RX 9070 XT) (0000:0d:00.0)' in log and re.search(r'n_ctx_seq\s+=\s+'+str(context)+r'\b',log) is not None
    if spill:
        ok=('KVMem iSWA (base=slot-pool offload, swa=native window)' in log and f' budget={budget} gen_reserve=512 ' in log and data.get('STORAGE_errors')==0 and data.get('STORAGE_disk_bytes',0)>0 and data.get('STORAGE_written_bytes',0)>0 and data.get('STORAGE_read_bytes',0)>0)
    elif budget:ok=verified(log,data,budget)
    else:ok='KVMem slot-pool' not in log and 'STORAGE_host_bytes' not in data and ('using full-size SWA cache' in log)!=window
    result['verified']=path_ok and ok and result['gpu_kv_mib']>0 and data.get('STAGE_prefill_n',0)>0
    (out/'result.json').write_text(json.dumps(result));print(json.dumps(result),flush=True)
    if not result['verified']:raise RuntimeError('Unverified cache path')
    if decode:
        if not result['full_decode']:raise RuntimeError('Short decode')
        return result
    if not result['exact']:raise RuntimeError('Exact recall failed')
    if budget and not spill and context==32768:
        dest=LAB/'latest.tmp';dest.write_text(json.dumps(result));dest.replace(LAB/'latest.json')
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--budget',type=int,choices=[0,2048,4096,8192,16384],default=4096);parser.add_argument('--rows',type=int,choices=[16,1200,2400,4800],default=1200)
    a=parser.parse_args()
    with (ROOT/'build/rf-gpu.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);run(a.budget,a.rows)
