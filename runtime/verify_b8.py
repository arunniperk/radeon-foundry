"""Audit the evidence behind the private B6–B8 calibration without starting a GPU."""
import hashlib
import json
from pathlib import Path

from auto115 import PROFILE, checked, choose
from calibrate115 import WORKLOADS
from kv_summary import load, summarize


def audit():
    base = PROFILE.parent
    digest, data = checked(PROFILE, parse=True)
    header, folder, result = (base/'auto115-live.log').read_text().splitlines()
    plan = json.loads(header)
    dest = Path(folder)
    if dest.resolve().parent != (base/'runs').resolve():
        raise ValueError('Unexpected evidence folder')
    recorded = json.loads((dest/'plan.json').read_text())
    sample = recorded['initial_sample']
    choices = {task: choose(data, sample[1], sample[0], task) for task in WORKLOADS}
    expected = choices['pooled']
    kernel = base/'kernels'/expected['settings']['RF_SAVED_KERNEL']/'basalt'
    if (plan.get('evidence_sha256') != digest or checked(kernel) != plan['kernel_sha256'] or
            recorded != {**plan, 'gains_pct':expected['gains_pct']} or
            any(recorded[k] != v for k,v in expected.items())):
        raise ValueError('Selection mismatch')
    summary = json.loads(result)
    telemetry, = dest.glob('*/*.runtime.json')
    guard = json.loads(telemetry.read_text())
    if (summary != json.loads((dest/'summary.json').read_text()) or guard != summary['guard']
            or guard['stop_reason'] or guard['samples'] < 1 or not 0 < guard['peak_used_mib'] <= 15850
            or not 0 < max(guard['peak_junction_c'],guard['peak_memory_c']) < 100
            or guard['min_available_ram_mib'] < 2048):
        raise ValueError('Guard mismatch')
    bench, = dest.glob('bench-*.json')
    rows = json.loads(bench.read_text())['results']
    if len(rows)!=9 or not all(r['check'] is True for r in rows[:-1]):
        raise ValueError('Failed answers')
    for row,task in [(rows[5],'sqlite'),(rows[8],'adventure')]:
        if row['task']!=task or row['tokens']!=1024 or round(row['decode_tok_s'],1)!=summary[task]:
            raise ValueError('Replay throughput mismatch')
    spill, = load('spill')
    kv = summarize(load('safe'), load('reverse'), load('window'), spill, load('decode'))
    if kv != json.loads((base/'kv-summary.json').read_text()):
        raise ValueError('KV summary mismatch')
    files = [PROFILE,kernel,telemetry,bench,dest/'plan.json',dest/'summary.json',base/'auto115-live.log',base/'kv-summary.json']
    for name in ('safe','reverse','window','spill','decode'):
        record = base/f'kv-{name}.log'
        lines = record.read_text().splitlines()
        files.extend([record,Path(lines[0])])
        records = load(name)
        if len(lines)!=1+2*len(records):raise ValueError('Missing log rows')
        for run, saved, entry in zip(lines[1::2],lines[2::2],records):
            location=Path(run)
            if location.resolve().parent != (base/'kvmem/runs').resolve():raise ValueError('Unexpected KV path')
            if json.loads(saved)!=entry or json.loads((location/'result.json').read_text())!=entry:
                raise ValueError('Inconsistent KV record')
            if name!='decode' and (location/'answer').read_text().strip().split('<turn|>')[0].strip()!='LARCH':
                raise ValueError('Ledger answer mismatch')
            files.extend(location/item for item in ('answer','engine.log','result.json','prompt'))
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(base)) for p in files]
    (base/'verification-b8.sha256').write_text('\n'.join(hashes)+'\n')
    print(len(files),'records;', {task: v['selected'] for task,v in choices.items()})


if __name__=='__main__':
    audit()
