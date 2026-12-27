"""Summarize rocprofv3 stream IDs over a kernel dispatch window [first, stop)."""
import csv
import json
from pathlib import Path
import sys


def audit(kernels, copies, first, stop, apis=None):
    if not 0 < first < stop:
        raise ValueError('Invalid dispatch window')
    lo = hi = None
    streams = {}
    for row in kernels:
        if first <= int(row['Dispatch_Id']) < stop:
            start, end = int(row['Start_Timestamp']), int(row['End_Timestamp'])
            lo = start if lo is None else min(lo,start)
            hi = end if hi is None else max(hi,end)
            key = row['Stream_Id']
            streams[key] = streams.get(key,0)+1
    if lo is None or hi <= lo:
        raise ValueError('Empty trace window')
    groups = {}
    null_ids = set()
    for row in copies:
        start, end = int(row['Start_Timestamp']), int(row['End_Timestamp'])
        ns = min(end, hi)-max(start, lo)
        if ns <= 0:
            continue
        if row['Stream_Id']=='0' and 'Correlation_Id' in row:
            null_ids.add(row['Correlation_Id'])
        key = row['Stream_Id']+':'+row['Direction'].removeprefix('MEMORY_COPY_')
        g = groups.setdefault(key,{'count':0,'sum_ns':0,'max_ns':0})
        g['count'] += 1
        g['sum_ns'] += ns
        g['max_ns'] = max(g['max_ns'],ns)
    result=dict(first=first,stop=stop,span_ns=hi-lo,kernels=streams,copies=groups)
    if apis is not None:
        calls, origins = {}, {}
        for row in apis:
            name=row['Function']
            if row['Correlation_Id'] in null_ids:
                origins[name]=origins.get(name,0)+1
                null_ids.remove(row['Correlation_Id'])
            ns=min(hi,int(row['End_Timestamp']))-max(lo,int(row['Start_Timestamp']))
            if ns>0:
                g=calls.setdefault(name,dict(count=0,sum_ns=0))
                g['count']+=1
                g['sum_ns']+=ns
        result.update(api=calls,stream_zero_origins=origins,unmatched_ids=len(null_ids))
    return result


if __name__ == '__main__':
    path = Path(sys.argv[1])
    other = path.with_name(path.name.replace('_kernel_trace.csv','_memory_copy_trace.csv'))
    with path.open() as k, other.open() as c:
        api=path.with_name(path.name.replace('_kernel_trace.csv','_hip_api_trace.csv'))
        with (api if api.exists() else Path('/dev/null')).open() as f:
            print(json.dumps(audit(csv.DictReader(k),csv.DictReader(c),*map(int,sys.argv[2:]),apis=csv.DictReader(f) if api.exists() else None),indent=2))
