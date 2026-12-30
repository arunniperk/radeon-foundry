"""Validate completed Dory runs, exporting no prompts, answers, or paths."""
import json
import re
import statistics
import sys
from pathlib import Path


def placement05(parity, diagnostic):
    cases = re.findall(r'^tokens=(\d+) values=(\d+) max_abs=(\S+)$', parity, re.M)
    if [int(n) for n,_,_ in cases] != [1,3,17,128] or any(
            int(size) != (64+int(n))*32*96 or not 0<=float(error)<=1e-5
            for n,size,error in cases):
        raise ValueError('Incomplete or inaccurate state readback')
    graph=diagnostic.split('## SPLIT #0:')[-1]
    nodes=re.findall(r'node # *\d+ \(GATED_DELT\): [^\n]*?\[ *(\w+) +\] use=',graph)
    if len(nodes)!=23 or set(nodes)!={'ROCm0'}:
        raise ValueError('Expected all 23 one-loop recurrent nodes on GPU')
    return dict(gpu_nodes=len(nodes),elements=sum(int(s) for _,s,_ in cases),
                max_abs=max(float(e) for _,_,e in cases))


def summarize(data, text, board):
    loops, cache = data['loops'], data['cache']
    if loops not in (1,2,3,4) or cache not in ('per_loop','last_loop'):
        raise ValueError('Unsupported configuration')
    # The server can prefix the override value with a second timestamp and level.
    if not all(re.search(rf"'dory2\.{field}' = (?:\d+\.\d+\.\d+\.\d+ I )?{value}\s*$",text,re.M) for field,value in
               [('num_loops',loops),('recurrent_kv_cache_mode',cache)]):
        raise ValueError('Unconfirmed loop or cache mode')
    layers = 28 + 24 * loops
    if not re.search(rf'\bn_layer\s*=\s*{layers}\b',text):
        raise ValueError('Unexpected virtual depth')
    placement = re.findall(r'offloaded (\d+)/(\d+) layers to GPU',text)
    if not placement or '9070 XT' not in text:
        raise ValueError('Unconfirmed placement')
    peak = board['peak_used_mib']
    hot = max(board['peak_junction_c'],board['peak_memory_c'])
    if board['stop_reason'] or not 0 < peak <= 15850 or not 0 < hot < 100:
        raise ValueError('Guard violation')
    result = dict(loops=loops, cache=cache, context=data['context'], virtual_layers=layers,
                  offloaded=int(placement[-1][0]), total=int(placement[-1][1]),
                  peak_mib=peak, hot_c=hot, checks={})
    for k in ('waves','graph','kv','fa','rows','gdn'):
        if k in data:result[k]=data[k]
    if data.get('projections'):
        events=re.findall(r'RF_DORY_CACHE05 layers=(\d+)',text)
        if not events or set(map(int,events))!={layers-14}:
            raise ValueError('Conditioning overlay not confirmed')
        result.update(projections=True,projection_builds=len(events))
    if 'start_used_mib' in board:result['idle']=board['start_used_mib']
    result['whole_launch_growth_flag']=board.get('sustained_growth')
    for name in ('math','trace','code','order','number','ledger','end_math'):
        if name in data:
            r = data[name]
            if name=='ledger' and r['prompt']<28000:raise ValueError('Short recall prompt')
            result['checks'][name]={k:r[k] for k in ('prompt','tokens','seconds','exact','finish')}
    sustain = 'sustain' in data
    runs = [r for k,r in data.items() if k.startswith('world' if sustain else 'adventure')]
    if runs:
        if any(r['tokens']!=1024 or not 0<r['decode']<10000 for r in runs):
            raise ValueError('Short generation')
        rates=[r['decode'] for r in runs]
        result.update(rates=rates,pooled_tps=statistics.harmonic_mean(rates),
                      wall_tps=1024*len(rates)/sum(r['seconds'] for r in runs))
        if sustain:
            n=len(rates)//3
            if len(rates)<16 or not 90<=data['sustain']['seconds']<585 or not data['end_math']['exact']:
                raise ValueError('Incomplete sustained run')
            result.update(seconds=data['sustain']['seconds'],
                          change_pct=100*(statistics.harmonic_mean(rates[-n:])/statistics.harmonic_mean(rates[:n])-1))
    return result


def read(log):
    folder=None
    for line in Path(log).read_text().splitlines():
        if line.startswith('/'):
            if folder:raise ValueError('Missing telemetry')
            folder=Path(line)
        if line.startswith('{"samples":') and folder:
            yield summarize(json.loads((folder/'report.json').read_text()),
                            (folder/'engine.log').read_text(errors='replace'),json.loads(line))
            folder=None
    if folder:raise ValueError('Incomplete log')


if __name__=='__main__':
    print(json.dumps([row for arg in sys.argv[1:] for row in read(arg)],indent=2,allow_nan=False))
