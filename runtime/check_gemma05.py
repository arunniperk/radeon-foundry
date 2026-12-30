"""Private-loopback 32K regression; no prompts or replies in exported evidence."""
import json, os, secrets, signal, statistics, sys, tempfile, threading, time
from pathlib import Path
from check_core05 import SOURCE, timeout
from gemma_bridge05 import KEY, ROUTE

TASK='Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.'

def check(f,port,seconds):
    headers={'Authorization':'Bearer '+f.KEY,'Content-Type':'application/json'}
    def call(path,obj=None):
        return f.connect(port,'GET' if obj is None else 'POST',path,json.dumps(obj) if obj else None,headers,timeout=250)
    def chat(turns,stream=True):
        req=dict(model=KEY,temperature=0,messages=turns,stream=stream,max_tokens=1024)
        with call('/v1/chat/completions',req) as r:
            assert r.status==200,r.status
            if not stream:
                body=json.load(r);return body['choices'][0]['message']['content'].strip(),body
            text=''; chunks=0
            for line in r:
                if line.strip()==b'data: [DONE]':break
                if not line.startswith(b'data: '):continue
                body=json.loads(line[6:]);chunks+=1
                text+=body['choices'][0]['delta'].get('content','')
            else:raise RuntimeError('Incomplete stream')
            assert chunks>1 and 'usage' in body
            return text.strip(),body
    with call('/load',dict(model=KEY,window=32,idle_only=True)) as r:assert r.status==200
    with call('/core/v1/status') as r:assert json.load(r)['route']==ROUTE
    worker=f.pool.proc
    turns=[dict(role='user',content='What is 14 times 8? Reply with just the number.')]
    assert chat(turns)[0].rstrip('.')=='112'
    turns+=[dict(role='assistant',content='112'),dict(role='user',content='Add 7 to your last answer. Reply only with the resulting integer.')]
    assert chat(turns,False)[0].rstrip('.')=='119'
    rates=[]; start=time.monotonic()
    while len(rates)<3 or time.monotonic()-start<seconds:
        _,body=chat([dict(role='user',content=TASK)])
        assert body['usage']['completion_tokens']==1024 and body['choices'][0]['finish_reason']=='length'
        rates.append(body['timings']['predicted_per_second'])
    elapsed=time.monotonic()-start
    assert f.pool.proc is worker and worker.poll() is None and not f.pool.reason
    with call('/monitor') as r:assert json.load(r)['rows'][0]['output']==1024
    guard=f.pool.samples.summary()
    with call('/stop',dict(model=KEY)) as r:assert r.status==200
    assert worker.poll() is not None
    n=max(1,len(rates)//3)
    return dict(model=KEY,ctx=32768,stream=True,multi_turn=True,same_worker=True,unloaded=True,
                seconds=elapsed,decode=rates,pooled=statistics.harmonic_mean(rates),
                change_pct=100*(statistics.harmonic_mean(rates[-n:])/statistics.harmonic_mean(rates[:n])-1),
                peak=guard['peak_used_mib'],hot=max(guard['peak_memory_c'],guard['peak_junction_c']))

if __name__=='__main__':
    signal.signal(signal.SIGALRM,timeout)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(RF_STATE_DIR=tmp,RF_AUTO_RESOURCES='1',RF_GEMMA_FAST='1')
        (Path(tmp)/'key').write_text(secrets.token_hex(32))
        sys.path.insert(0,str(SOURCE/'rf-core/desktop/service'))
        import foundry as f
        f.pool=f.Pool()
        with f.ThreadingHTTPServer(('127.0.0.1',0),f.Handler) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            signal.alarm(575)
            try:print(json.dumps(check(f,server.server_port,120)))
            finally:
                signal.alarm(0);f.pool.stop();server.shutdown()
