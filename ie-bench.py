"""Isolated RX 9070 XT evaluation. Examples: 32:0:original 32:5 96:5 128:7:verify"""
import ast, json, os, re, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from prompts import tasks
from ie_python_check import check_python
from gpu_devices import primary, hip_id

root = Path(__file__).resolve().parent
serving = sys.argv[1:2] == ['--serve']
engine = root/'build/rdna4-amd-infer-48cd5b2c4e0cc53e7346201190dbc90d6caebe8d/engine'
gpu = primary()
os.umask(0o077)
out = root/'logs'/f'ie-{time.time_ns()}'
out.mkdir(parents=True)
print(out, flush=True)
url = 'http://127.0.0.1:8097/v1/'
def api(path, payload=None):
    req = urllib.request.Request(url+path, None if payload is None else json.dumps(payload).encode(), {'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=400) as f: return json.load(f)

def latency(prompt):
    body = dict(model='inkling', messages=[dict(role='user',content=prompt)],
                temperature=0, max_tokens=16, stream=True)
    req = urllib.request.Request(url+'chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
    first = None
    start = time.monotonic()
    with urllib.request.urlopen(req,timeout=180) as response:
        for line in response:
            if not line.startswith(b'data:'): continue
            data = line[5:].strip()
            if data == b'[DONE]': break
            for choice in json.loads(data)['choices']:
                delta = choice.get('delta',{})
                if first is None and any(delta.get(k) for k in ('content','reasoning_content','reasoning')):
                    first = time.monotonic()-start
    if first is None: raise RuntimeError('No streamed text')
    return round(first*1000,2)

def trial(spec):
    ctx, depth, *flags = spec.split(':')
    k = int(ctx)
    chunk = next((s[1:] for s in flags if re.fullmatch(r'c[0-9]+',s)), '1024')
    pmin = next((s[1:] for s in flags if s.startswith('p')), '0.6')
    temp = float(next((s[1:] for s in flags if s.startswith('t') and s != 'trace'), '0'))
    effort = next((s for s in flags if s in ('low','minimal','none')),None)
    seed = next((int(s[1:]) for s in flags if re.fullmatch(r's[0-9]+',s)),42)
    model = 'models/Inkling-2-Mini-AD-IQ3_XXS.gguf' if 'original' in flags else 'build/ie-fast.gguf'
    env = dict(os.environ, HIP_VISIBLE_DEVICES='0', ROCR_VISIBLE_DEVICES=hip_id(),
               LD_LIBRARY_PATH=str(next(root.glob('tools/hip/lib/python*/site-packages/_rocm_sdk_devel/lib'))),
               IE_DS_SPLIT='0' if 'serial' in flags else '1', IE_DS_SHORTLIST='0' if 'full' in flags else '1')
    from ink_cache import check_restore
    check_restore(env)
    if k >= 128 or 'cache' in flags:
        env.update(IE_INK_GLOB_KV='q4rot',IE_DS_GLOB_WIN='8192',IE_DS_ROPE_OTF='1',IE_MOE_CACHE_SLOTS='auto')
        for option in flags:
            if re.fullmatch('slots[0-9]+',option):
                slots=int(option[5:])
                if not 32 <= slots <= 120: raise ValueError('Expected 32–120 slots')
                env['IE_MOE_CACHE_SLOTS']=str(slots)
    if 'rot' in flags:
        env.update(IE_INK_GLOB_KV='q4rot',IE_DS_GLOB_WIN='8192',IE_DS_ROPE_OTF='1')
        env.pop('IE_MOE_CACHE_SLOTS',None)
    if 'lean' in flags: env['IE_INKLING_Q8_REPACK']='0'
    args = ['build/ie-serve',str(root/model),'--backend','gpu','--hsaco','build/ie_kernels.hsaco','--host','127.0.0.1','--port','8097','--name','inkling','--ctx',str(k*1024),'--chunk',chunk,'--effort','high']
    if env.get('INK_THREADED')=='1':
        args[0]='build/ie-serve-threaded'
        env['IE_DISK_AHEAD']='3'
    if 'vision' in flags:
        projector = root/'models/mmproj-Inkling-2-Mini-Q8_0.gguf'
        if not projector.is_file(): raise FileNotFoundError(projector)
        if env.get('INK_CACHE_MOUNT') or env.get('IE_DISK_CACHE'):
            raise ValueError('Disable disk checkpoints for image sessions')
        args += ['--mmproj',str(projector)]
    if int(depth): args += ['--dspark',str(root/'build/ie-dspark.gguf'),'--draft',depth,'--draft-pmin',pmin]
    if temp: args += ['--think-temp',str(temp),'--top-k','20','--dry-multiplier','0.8']
    if effort: args[args.index('--effort')+1]=effort
    if temp: args+=['--temp',str(temp)]
    name = out/f'{len(list(out.glob("*.json"))):02}-{spec}'
    if 'trace' in flags and not serving:
        env.update(IE_TRACE=str(name)+'.csv',IE_TRACE_GPU='1',IE_TRACE_GPU_STRIDE='31')
    row = dict(spec=spec,answers=[],peak=0,args=args)
    def save(): Path(str(name)+'.json').write_text(json.dumps(row,indent=2))
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        deadline = time.monotonic()+15
        while True:
            try:
                sock.bind(('127.0.0.1',8097))
                break
            except OSError as exc:
                if exc.errno != 98 or time.monotonic() >= deadline: raise
                time.sleep(.25)
    with Path(str(name)+'.log').open('w') as log:
        locks = ()
        if mount := env.get('INK_CACHE_MOUNT'):
            from ink_cache import acquire
            fd, settings = acquire(mount, spec, env.get('INK_CACHE_GB','64'))
            locks = (fd,)
            env.update(settings)
        try:
            launched = time.monotonic()
            proc = subprocess.Popen(args,cwd=engine,env=env,stdout=log,stderr=subprocess.STDOUT,pass_fds=locks)
        finally:
            for fd in locks: os.close(fd)
        stop = threading.Event()
        def monitor():
            while not stop.wait(.1):
                used = int((gpu/'mem_info_vram_used').read_text())//1048576
                row['peak'] = max(row['peak'],used)
                if used > 15850:
                    row['guard'] = True
                    print('Stopping ie-serve: desktop VRAM reserve reached',flush=True)
                    proc.kill()
                    return
        thread = threading.Thread(target=monitor)
        thread.start()
        try:
            for _ in range(240):
                if proc.poll() is not None: raise RuntimeError('startup failed')
                try: api('models'); break
                except OSError: time.sleep(.5)
            else: raise RuntimeError('startup timeout')
            row['ready_s'] = time.monotonic()-launched
            if serving:
                print('Ready:',url,'model inkling. Ctrl-C stops the local server.',flush=True)
                if proc.wait(): raise RuntimeError('server exited unexpectedly')
                return
            todo = tasks + [('code','Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.','')]
            if 'latency' in flags:
                short = 'Count to twenty.'
                long = 'Blue sky over the river. '*2000 + short
                row['first_ms'] = [latency(p) for p in (short,short,long,long,long)]
                print(spec,'first_ms',row['first_ms'],flush=True)
            if 'trace' in flags: todo = todo[:1]
            if 'vision' in flags:
                import base64
                image = Path(os.environ['INK_TEST_IMAGE']).read_bytes()
                content = [{'type':'text','text':'Identify this application icon by name.'},
                           {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(image).decode()}}]
                todo.append(('vision',content,os.environ['INK_EXPECT']))
            if 'direct' in flags:
                todo += [('visible',todo[-1][1],''),('function','Write only Python code, no markdown. Define a function named squares with no arguments that returns a list literal containing the first 20 positive perfect squares in ascending order. No loops or comprehensions.','')]
            if 'verify' in flags:
                todo += [('exact','Count from 1 to 150, comma separated, numbers only.',','.join(map(str,range(1,151)))),('context','The violet ticket is QZ-57192.\n'+' ordinary'*(k*940)+'\nWhat is the violet ticket code? Reply only with its code.','QZ-57192')]
            for task,prompt,expected in todo:
                start = time.monotonic()
                opts = dict(reasoning_effort=effort or 'none') if task in ('visible','function') else {}
                limit = (16384 if 'extended' in flags else 8192) if task=='visible' else 1024
                r = api('chat/completions',dict(model='inkling',messages=[dict(role='user',content=prompt)],temperature=temp,seed=seed,max_tokens=limit,**opts))
                elapsed = time.monotonic()-start
                c = r['choices'][0]; text = c['message'].get('content') or ''; u = r['usage']
                clean = ''.join(text.split())
                ok = (clean==expected if task=='exact' else expected in clean) and c['finish_reason']=='stop'
                if task=='visible':
                    expected = 'def '
                    row['visible_chars']=len(text)
                    row['parsed']=check_python(text)
                    ok = c['finish_reason']=='stop' and row['parsed']
                if task=='function':
                    expected = 'squares'
                    try:
                        fn, = ast.parse(text.strip().removeprefix('```python').removesuffix('```').strip()).body
                        ret, = fn.body
                        ok = isinstance(fn,ast.FunctionDef) and fn.name=='squares' and not fn.args.args and isinstance(ret,ast.Return) and ast.literal_eval(ret.value)==[n*n for n in range(1,21)]
                    except (AttributeError,ValueError,SyntaxError,TypeError): ok=False
                row['answers'].append(dict(task=task,ok=ok if expected else None,seconds=elapsed,reply=c,usage=u))
                save()
                print(spec,task,u['completion_tokens'],u.get('response_token/s'),round(u['completion_tokens']/elapsed,1),row['peak'],ok if expected else '-',text[:36].replace('\n',' '),flush=True)
            if row.get('guard') or any(a['ok'] is False for a in row['answers']):
                raise RuntimeError('Answer check or desktop memory guard failed')
        finally:
            stop.set(); thread.join(); proc.terminate()
            try: proc.wait(5)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            save()

specs = sys.argv[2:] if serving else sys.argv[1:]
if serving and len(specs)!=1: raise SystemExit('Usage: python3 ie-bench.py --serve 32:5')
failed=[]
for spec in specs:
    if not re.fullmatch(r'[0-9a-z:.]+',spec): raise ValueError(spec)
    try: trial(spec)
    except KeyboardInterrupt: raise SystemExit(130)
    except (OSError,RuntimeError) as error:
        print(spec,error,flush=True)
        if serving: raise
        failed.append(spec)
if failed: raise SystemExit('Failed trials: '+', '.join(failed))
