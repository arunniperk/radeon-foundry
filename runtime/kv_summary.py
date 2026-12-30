"""Check both orders, separating configured capacity, retrieval and generation."""
import json,statistics
from pathlib import Path
from kvmem_probe import LAB

def load(name):
    path=Path((LAB.parent/f'kv-{name}.log').read_text().splitlines()[0])
    return [json.loads(line) for line in path.read_text().splitlines()]

def validate(row,decode=False):
    if (not row['verified'] or not 0<row['hot']<100 or not 0<row['peak']<=15850
        or row['context'] not in (32768,65536,131072,262144) or row['budget'] not in (0,4096)
        or not 0<row['gpu_kv_mib']<15850 or not 0<row['elapsed']<600):
        raise ValueError('Invalid telemetry')
    if row['budget'] and (row['STORAGE_errors'] or row['TRACE_n_prompt']!=row['STAGE_prefill_n']):
        raise ValueError('Unverified storage')
    if decode:
        if not row['full_decode'] or row['GEN_WALL_n']!=384 or not 0<row['GEN_WALL_ms']<600000:
            raise ValueError('Incomplete decode')
    elif not row['exact'] or row['STAGE_prefill_n']!=24052:
        raise ValueError('Wrong answer or prompt')

def mode(r):
    return 'kvmem' if r['budget'] else 'window' if r.get('window') else 'full'

def summarize(forward,reverse,window,ssd,decode):
    def keys(rows):return [(mode(r),r['context']//1024) for r in rows]
    ks=[32,64,128,256]
    expected=[('full',32)]+[('kvmem',k) for k in ks]
    if keys(forward)!=expected or keys(reverse)!=expected[::-1] or keys(window)!=[('window',k) for k in ks+ks[::-1]]:
        raise ValueError('Missing or mismatched recall order')
    rows=forward+reverse+window
    for row in rows:
        validate(row)
        if row.get('STORAGE_disk_budget',0):raise ValueError('Disk enabled on host test')
    validate(ssd)
    if keys([ssd])!=[('kvmem',32)] or min(ssd['STORAGE_written_bytes'],ssd['STORAGE_read_bytes'])<=0:
        raise ValueError('No SSD round trip')
    if keys(decode)!=[('window',32),('kvmem',32),('kvmem',32),('window',32)] or len({r['STAGE_prefill_n'] for r in decode})!=1:
        raise ValueError('Missing matched generation')
    for r in decode:validate(r,True)
    table={}
    for method,k in sorted(set(keys(rows))):
        arms=[r for r in rows if mode(r)==method and r['context']==k*1024]
        table[f'{method}-{k}']=dict(kv_mib=round(max(r['gpu_kv_mib'] for r in arms),2),peak=max(r['peak'] for r in arms),seconds=round(statistics.mean(r['elapsed'] for r in arms),3))
    rates={m:round(768000/sum(r['GEN_WALL_ms'] for r in decode if mode(r)==m),3) for m in ('window','kvmem')}
    gains=[100*(decode[i]['GEN_WALL_ms']/decode[j]['GEN_WALL_ms']-1) for i,j in ((0,1),(3,2))]
    return dict(recall=table,ssd_mib=[round(ssd['STORAGE_'+key+'_bytes']/1048576,3) for key in ('written','read')],decode=rates,gains=gains,repeat_gain=min(gains)>2,peak_c=max(r['hot'] for r in rows+[ssd]+decode))

if __name__=='__main__':
    spill,=load('spill')
    output=summarize(load('safe'),load('reverse'),load('window'),spill,load('decode'))
    text=json.dumps(output,indent=2,allow_nan=False)
    (LAB.parent/'kv-summary.json').write_text(text+'\n');print(text)
