"""Guarded local inference sessions. Never write generated text to the report."""
from contextlib import contextmanager
import json
import math
import re
import socket
import statistics
import subprocess
import time
from urllib.error import URLError
import urllib.request

from adaptive import launch, verify
from benchmark import request
from board_watch import Watch, summarize
from reference_bench import PROMPT
from reference_check import check


class AllocationFailure(RuntimeError):
    pass


@contextmanager
def session(card, board, server, config, log):
    board.sample()
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',8081)) == 0:
            raise SystemExit('Stop the existing server on port 8081.')
    with log.open('w') as out:
        proc = subprocess.Popen(launch(server,config),stdout=out,stderr=subprocess.STDOUT)
        try:
            with Watch(board,proc) as watch:
                deadline = time.monotonic()+90
                while True:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        text = log.read_text(errors='replace')
                        if re.search('out of memory|failed to allocate|VK_ERROR_OUT_OF', text, re.I):
                            raise AllocationFailure('Model allocation failed')
                        raise RuntimeError('Server failed to start')
                    try:
                        if request('health',timeout=2).get('status') == 'ok':
                            break
                    except (URLError, TimeoutError):
                        pass
                    time.sleep(.2)
                verify(log.read_text(errors='replace'), card, config)
                if proc.poll() is not None:
                    raise RuntimeError('Server exited before verification')
                yield watch
                if proc.poll() is not None:
                    raise RuntimeError('Server exited during trial')
        finally:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def probe(key, ctx):
    msg = ('Remember approval number 73921.\n' + 'A normal parcel arrived today.\n'*(ctx//9) +
           'What was the approval number? Reply with the number alone.')
    answer = request('chat/completions', dict(model=key, seed=42, temperature=0, max_tokens=32,
                     cache_prompt=False, messages=[dict(role='user',content=msg)]), timeout=90)
    text = answer['choices'][0]['message'].get('content') or ''
    tokens=answer['usage']['prompt_tokens']
    return dict(recall=text.strip()=='73921' and ctx//2 <= tokens <= ctx-32, prompt_tokens=tokens)


def generate(key):
    data = dict(model=key, temperature=0, seed=42, max_tokens=512, ignore_eos=True,
                stream=True, cache_prompt=False, messages=[dict(role='user',content=PROMPT)])
    req = urllib.request.Request('http://127.0.0.1:8081/v1/chat/completions', json.dumps(data).encode(),
                                 {'Content-Type':'application/json'})
    start = time.monotonic()
    text = []
    timings = None
    first = None
    with urllib.request.urlopen(req, timeout=90) as response:
        for line in response:
            if time.monotonic()-start > 120:
                raise TimeoutError('Generation deadline exceeded')
            if not line.startswith(b'data:'):
                continue
            if line[5:].strip()==b'[DONE]':
                break
            event = json.loads(line[5:])
            timings = event.get('timings') or timings
            for item in event.get('choices',[]):
                chunk = (item.get('delta') or {}).get('content')
                if chunk:
                    if first is None:
                        first = time.monotonic()-start
                    text.append(chunk)
    if not timings or timings['predicted_n']!=512 or not ''.join(text).strip():
        raise RuntimeError('Incomplete generation or timing record')
    values = [timings[k] for k in ('prompt_n','prompt_ms','predicted_ms')]
    if not all(math.isfinite(v) and v>0 for v in values):
        raise RuntimeError('Invalid timing counters')
    return ''.join(text), dict(first_text_ms=round(first*1000,2),
        prompt_tps=round(values[0]*1000/values[1],2), decode_tps=round(512000/values[2],3))


def trends(rows):
    if len(rows)<6:
        return {}
    n = max(3,len(rows)//4)
    def drift(key):
        return statistics.median(r[key] for r in rows[-n:])-statistics.median(r[key] for r in rows[:n])
    loss = -100*drift('decode_tps')/statistics.median(r['decode_tps'] for r in rows[:n])
    growth = drift('vram_mib')
    hot = any(r.get('junction_c',0)>=90 or r.get('edge_c',0)>=80 for r in rows)
    clock_drop = all('clock_mhz' in r for r in rows) and drift('clock_mhz') < -100
    return dict(speed_loss_pct=round(loss,2), slowdown=loss>10, vram_growth_mib=round(growth,1),
                possible_leak=growth>128, possible_throttling=bool(hot and clock_drop and loss>10))


def measure(card, board, server, config, log, seconds=0, count=3):
    key = config['model']
    rows = []
    with session(card,board,server,config,log) as watch:
        arithmetic = check(key)['exact_answer']
        recall = probe(key,config['context'])
        pos = len(watch.samples)
        samples = [board.sample()]
        start = time.monotonic()
        while len(rows)<count or time.monotonic()-start<seconds:
            text, row = generate(key)
            if not rows:
                original = text
            row.update(consistent=text==original, **{k:v for k,v in board.sample().items() if k!='time'})
            rows.append(row)
        duration = time.monotonic()-start
        samples.extend(s for s in watch.samples[pos:] if s['time']>samples[0]['time'])
        samples.append(board.sample())
        repeat = probe(key,config['context']) if seconds else recall
    return dict(config=config, exact_number=arithmetic, recall=recall, recall_final=repeat,
                duration_s=round(duration,2), completions=len(rows), consistent=sum(r['consistent'] for r in rows),
                median_decode_tps=statistics.median(r['decode_tps'] for r in rows), trends=trends(rows),
                telemetry=summarize(samples,len(rows)*512), runs=rows)
