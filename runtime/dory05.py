"""Isolated Dory Q8_0 validation. Runs only as a child of the shared board guard."""
import argparse
import http.client
import json
import hashlib
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import time

from bench_guard05 import run

ROOT = Path(__file__).resolve().parents[3] / 'Profiles/C/dory'
MODEL = Path.home() / 'Models/Nemotron-Dory-2.0-4B/Nemotron-Labs-Dory2.0-4B-Q8_0.gguf'
PROMPT = 'Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.'


def request(port, path, body=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=240)
    try:
        conn.request('GET' if body is None else 'POST', path, None if body is None else json.dumps(body),
                     {'Content-Type':'application/json'})
        response = conn.getresponse()
        if response.status == 503 and path == '/health':
            return None
        if response.status != 200:
            raise RuntimeError(response.read(400))
        return json.load(response)
    finally:
        conn.close()


def generate(port, text, cap):
    start = time.monotonic()
    raw = request(port, '/v1/chat/completions', dict(model='dory', temperature=0, seed=42,
                  messages=[dict(role='user', content=text)], max_tokens=cap, cache_prompt=False))
    msg = raw['choices'][0]
    usage = raw['usage']
    output=json.dumps([msg['message'].get(k) for k in ('reasoning_content','content')],ensure_ascii=False)
    return dict(seconds=time.monotonic()-start, prompt=usage['prompt_tokens'], tokens=usage['completion_tokens'],
                output_hash=hashlib.sha256(output.encode()).hexdigest(),
                decode=raw['timings']['predicted_per_second'], finish=msg['finish_reason'],
                answer=(msg['message'].get('content') or '').strip())


def tuning(options):
    base=ROOT/'hip/bin' if options.waves==8 else ROOT/f'w{options.waves}'
    if options.rows==2:
        if options.waves==8:raise ValueError('Two-row kernels require 1, 2 or 4 waves')
        base=ROOT/f'w{options.waves}r2'
    library=(base/'libggml-hip.so.1').resolve(strict=True)
    env={k:v for k,v in os.environ.items() if k not in ('GGML_CUDA_DISABLE_GRAPHS','GGML_CUDA_GRAPH_OPT','GGML_CUDA_GRAPH_CHUNK_SIZE')}
    env['LD_LIBRARY_PATH']=str(base)+(':'+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
    if options.projections:
        env['LD_LIBRARY_PATH']=str(ROOT/'projection')+':'+env['LD_LIBRARY_PATH']
    if options.gdn:
        env['LD_LIBRARY_PATH']=str(ROOT/'gdn')+':'+env['LD_LIBRARY_PATH']
    if options.graph=='whole':env['GGML_CUDA_GRAPH_CHUNK_SIZE']='0'
    if options.graph=='opt':env['GGML_CUDA_GRAPH_OPT']='1'
    if options.graph=='off':env['GGML_CUDA_DISABLE_GRAPHS']='1'
    extra=['-ctk',options.kv,'-ctv',options.kv,'-fa',options.fa]
    return library,env,extra


def measure(options, folder):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    ctx = options.k * 1024
    overrides = f'dory2.num_loops=int:{options.loops},dory2.recurrent_kv_cache_mode=str:{options.cache}'
    cmd = [ROOT/'hip/bin/llama-server','-m',MODEL,'--alias','dory','--host','127.0.0.1','--port',str(port),
           '-ngl','all','-np','1','-t','7','-c',str(ctx),'-b','512','-ub','128','--jinja','--reasoning','on',
           '--fit-target','1536','--override-kv',overrides,'-lv','5' if os.getenv('GGML_SCHED_DEBUG') else '4']
    library,env,extra=tuning(options)
    with (folder/'engine.log').open('w') as log:
        server = subprocess.Popen(cmd+extra, stdout=log, stderr=log,env=env)
        try:
            until=time.monotonic()+100
            while time.monotonic()<until and server.poll() is None:
                try:
                    if request(port,'/health'):break
                except (ConnectionRefusedError,ConnectionResetError):pass
                time.sleep(.25)
            else:raise RuntimeError('Startup failed; inspect '+str(folder/'engine.log'))
            if request(port,'/props')['default_generation_settings']['n_ctx'] != ctx:
                raise ValueError('Server changed the requested context')
            mapped=Path(f'/proc/{server.pid}/maps').read_text()
            if str(library) not in mapped:
                raise ValueError('Requested kernel library not loaded')
            if options.projections and str(ROOT/'projection/libllama.so.1') not in mapped:
                raise ValueError('Missing projection overlay')
            if options.gdn != (str(ROOT/'gdn/libggml-base.so.1') in mapped):
                raise ValueError('Unexpected recurrent dispatch library')
            result=dict(context=ctx,loops=options.loops,cache=options.cache,waves=options.waves,
                        graph=options.graph,kv=options.kv,fa=options.fa,projections=options.projections,rows=options.rows,gdn=options.gdn)
            def record(name, text, n, expected=None):
                r=generate(port,text,n)
                answer=r.pop('answer')
                (folder/(name+'.txt')).write_text(answer)
                if expected is not None:
                    from q4_quality import score
                    r['exact']=score(name,answer,expected) and r['finish']=='stop' and (name!='ledger' or r['prompt']>=28000)
                result[name]=r
                print(name,r,flush=True)
                (folder/'report.json').write_text(json.dumps(result,indent=2)+'\n')
            record('math','What is 14 times 8? Reply with just the number.',768,'112')
            if not result['math']['exact']:raise ValueError('Arithmetic check failed')
            if options.quality:
                from q4_quality import cases
                for name,text,expected in cases():
                    if name=='ledger':break
                    record(name,text,2048,expected)
            if options.sustain:
                record('warm',PROMPT,1024)
                rates=[]
                start=time.monotonic()
                while len(rates)<16 or time.monotonic()-start<90:
                    i=len(rates)
                    name=f'world{i}'
                    record(name,PROMPT+f' Name the world Ember{i}.',1024)
                    if result[name]['tokens']!=1024 or len(rates)>=35:raise ValueError('Incomplete comparison')
                    rates.append(result[name]['decode'])
                n=len(rates)//3
                result['sustain']=dict(seconds=time.monotonic()-start,replies=len(rates),
                    pooled_tps=statistics.harmonic_mean(rates),
                    change_pct=100*(statistics.harmonic_mean(rates[-n:])/statistics.harmonic_mean(rates[:n])-1))
                print('sustain',result['sustain'],flush=True)
                record('end_math','What is 14 times 8? Reply with just the number.',768,'112')
                if not result['end_math']['exact']:raise ValueError('Final arithmetic failed')
            else:
                for index in range(options.replies):record('adventure'+str(index),PROMPT,1024)
            if options.recall:
                record('ledger','Memorize the inventory.'+' ordinary'*14000+' Shelf 823 code: LARCH.'+
                       ' ordinary'*14000+' What is the code on shelf 823? Reply only with the code.',1024,'LARCH')
        finally:
            if server.poll() is None:server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()


def options():
    p=argparse.ArgumentParser()
    p.add_argument('loops',type=int,choices=range(1,5))
    p.add_argument('k',type=int,choices=(32,64,128,256))
    p.add_argument('cache',choices=('per_loop','last_loop'))
    p.add_argument('--replies',type=int,choices=range(4),default=2)
    p.add_argument('--recall',action='store_true')
    p.add_argument('--quality',action='store_true')
    p.add_argument('--projections',action='store_true')
    p.add_argument('--gdn',action='store_true')
    p.add_argument('--sustain',action='store_true')
    p.add_argument('--waves',type=int,choices=(1,2,4,8),default=8)
    p.add_argument('--rows',type=int,choices=(1,2),default=1)
    p.add_argument('--kv',choices=('f16','q8_0','q4_0'),default='f16')
    p.add_argument('--fa',choices=('auto','on','off'),default='auto')
    p.add_argument('--graph',choices=('default','whole','opt','off'),default='default')
    return p.parse_args()


if __name__=='__main__':
    args=options()
    digest=hashlib.sha256()
    with MODEL.open('rb') as f:
        for block in iter(lambda:f.read(8388608),b''):digest.update(block)
    if digest.hexdigest()!='27207b8598d9b311b95752bb4bb34ffcb656c15519e45992a5add27ff79dd238':
        raise ValueError('Wrong Q8_0 model')
    folder=ROOT/f'{time.time_ns()}-{args.k}-{args.loops}-{args.cache}'
    folder.mkdir(mode=0o700)
    print(folder,flush=True)
    child='import sys;sys.path.insert(0,sys.argv.pop(1));import dory05 as d;folder=d.Path(sys.argv.pop(1));d.measure(d.options(),folder)'
    sys.exit(run([sys.executable,'-Bu','-c',child,str(Path(__file__).resolve().parent),str(folder),*sys.argv[1:]]))
