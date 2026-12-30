"""Replay the two 32K Profile A workloads with the staged service planner."""
import json, os, secrets, signal, subprocess, sys, tempfile, time
from prompts import tasks
from pathlib import Path

PROMPT='Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.'

def run(f,key):
    f.change(key,32)
    p=f.Pool()
    def ask(text,n):
        body=dict(model=p.alias,temperature=0,seed=42,max_tokens=n,messages=[dict(role='user',content=text)])
        with f.connect(p.port,'POST','/v1/chat/completions',json.dumps(body),p.headers,145) as resp:
            if resp.status!=200:raise RuntimeError(resp.status)
            return json.load(resp)
    signal.alarm(575)
    try:
        deadline=time.monotonic()+40
        while p.used()>(652 if key=='qwen38-122b' else 800) and time.monotonic()<deadline:time.sleep(.25)
        p.start(key)
        if not p.selected.startswith('Profile A'):raise RuntimeError('Profile A was not admitted')
        docs=short=0
        if key=='qwen38-122b':
            output=subprocess.check_output([sys.executable,'-B',str(Path(__file__).with_name('prefix_bench.py')),'--half','2048'],timeout=220)
            docs=sum(json.loads(line)['ok'] for line in output.splitlines())
            if docs!=4:raise ValueError('Document check failed')
            for _,text,expected in tasks:
                choice=ask(text,1024)['choices'][0]
                if choice['finish_reason']!='stop' or expected not in ''.join((choice['message']['content'] or '').split()):raise ValueError('Short check failed')
                short+=1
        else:ask('Say hello.',96)
        rates=[]
        for _ in range(1 if docs else 2):
            obj=ask(PROMPT,1024)
            u=obj['usage']
            rate=(obj.get('timings') or {}).get('predicted_per_second') or u.get('completion_tokens_per_sec') or u.get('response_token/s')
            if u['completion_tokens']!=1024 or not 0<float(rate)<10000:raise ValueError('Incomplete generation')
            rates.append(float(rate))
        check=ask('What is 14 times 8? Reply with just the number.',768)['choices'][0]
        if check['finish_reason']!='stop' or check['message']['content'].strip().rstrip('.')!='112':raise ValueError('Arithmetic failure')
        if p.reason or p.samples.stop_reason:raise RuntimeError(p.reason or p.samples.stop_reason)
        return dict(model=key,profile=p.selected,context=32768,rates=rates,exact=True,documents=docs,short=short,
                    peak=p.samples.peak_used_mib,hot=max(p.samples.peak_junction_c,p.samples.peak_memory_c))
    finally:
        signal.alarm(0)
        if p.reason:print(p.reason,file=sys.stderr)
        p.stop()

def expired(*args):raise TimeoutError('Launch timeout')

if __name__=='__main__':
    signal.signal(signal.SIGALRM,expired)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(RF_STATE_DIR=tmp,RF_AUTO_RESOURCES='1',RF_CORE_POLICY='safe')
        (Path(tmp)/'key').write_text(secrets.token_hex(32))
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'rf-core/desktop/service'))
        import foundry as f
        for key in sys.argv[1:] or ['qwen4-35b','qwen38-122b']*3:
            print(json.dumps(run(f,key)),flush=True)
