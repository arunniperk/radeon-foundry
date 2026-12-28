"""Standalone EXL3 sweep: python3 glimmer-bench.py 64:0 64:7 64:15 64:15:1024:stock"""
import base64, json, os, re, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from gpu_devices import primary, hip_id

root = Path(__file__).resolve().parent
profile = os.getenv('RF_EXL_PROFILE', 'glimmer')
recipe_name = {'glimmer':'glimmer', 'compact':'nemochonk', 'qwen4':'qwen4'}[profile]
recipe = next(root.glob(f'src/exl3-rdna4-recipes-*/serve/config.{recipe_name}.yml'))
tabby = next(root.glob('src/tabbyAPI-*'))
exl = next(root.glob('src/exllamav3-*'))
models = root/'models/glimmer-exl3'
if profile != 'glimmer':
    mount=Path(os.environ['RF_EXL_MOUNT']).resolve()
    if not mount.is_mount() or mount==Path('/'):
        raise SystemExit('EXL3 mount unavailable')
    models=mount/'radeon-foundry/exl3'
directory = root/'logs'/f'{recipe_name}-{time.time_ns()}'
directory.mkdir()
print(directory, flush=True)
gpu = primary()
VRAM_LIMIT_MIB = 15850
def vram(): return int((gpu/'mem_info_vram_used').read_text())//1048576
url = 'http://127.0.0.1:8096/v1/'
def api(path, data=None, timeout=300):
    req = urllib.request.Request(url+path, None if data is None else json.dumps(data).encode(), {'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as response: return json.load(response)

def trial(spec, folder):
    ctx, depth, *opts = spec.split(':')
    if profile == 'glimmer' and not 0 <= int(depth) <= 15:
        raise ValueError('The installed Glimmer DFlash2 assistant supports at most 15 draft tokens')
    chunk = opts[0] if opts else '1024'
    tuning = opts[1] if len(opts)>1 else 'tuned'
    if tuning not in ('stock','tuned','dynamic','adaptive','q6','q8','packed','group0','xhigh'): raise ValueError(tuning)
    size = int(ctx)*1024
    if size == 32768 and os.getenv('RF_EXL_FULL32') == '1':
        size += 256
    slots=int(os.getenv('RF_EXL_SLOTS','1'))
    if slots not in (1,2): raise ValueError('Expected one or two slots')
    changes = dict(model_dir=json.dumps(str(models/'models')), draft_model_dir=json.dumps(str(models/'drafts')), max_seq_len=size-256,
                   cache_size=size, max_batch_size=slots, chunk_size=int(chunk), disable_auth='true',
                   draft_mode='model' if int(depth) else 'disabled', draft_num_tokens=int(depth) or 15,
                   draft_max_rows=int(depth)+1 if int(depth) else 16)
    config = recipe.read_text().replace('network:\n','network:\n  allowed_origins: []\n')
    expected = re.search(r'^  model_name: (.+)$',config,re.M).group(1).strip()
    if profile!='glimmer':
        split=int(os.getenv('RF_EXL_SPLIT','400' if profile=='compact' else '160'))
        if not 0<split<(512 if profile=='compact' else 256): raise ValueError('Invalid expert split')
        changes.update(cpu_moe_split_experts=split,draft_max_rows=16)
        template=re.search(r'^  prompt_template: (\S+)',config,re.M).group(1)+'.jinja'
        source=recipe.parent/'templates'/template
        dest=tabby/'templates'/template
        if not dest.exists(): dest.write_bytes(source.read_bytes())
        if dest.read_bytes()!=source.read_bytes(): raise ValueError('Template differs from pinned recipe')
        if profile=='compact':
            changes.update(draft_mode='mtp' if int(depth) else 'disabled',
                           dynamic_draft='false' if tuning=='stock' else 'true',
                           draft_confidence=float(os.getenv('RF_EXL_CONFIDENCE','0.55')))
    if serve: changes['disable_auth']='false'
    if tuning in ('dynamic','adaptive') and profile!='compact':
        confidence=.25 if tuning=='adaptive' else .4
        config=config.replace('draft_model:\n',f'draft_model:\n  dynamic_draft: true\n  draft_confidence: {confidence}\n')
    if tuning in ('q6','q8'): changes['cache_mode']=tuning.upper()
    if len(opts)>2:
        if len(opts)!=3 or opts[2] not in ('q4','q6','q8') or tuning in ('q6','q8'):
            raise ValueError('Use context:depth:chunk:tuning:q4|q6|q8 for an explicit target KV override')
        changes['cache_mode']=opts[2].upper()
    for key,value in changes.items():
        config,n = re.subn(f'^  {key}:.*$',f'  {key}: {value}',config,flags=re.M)
        assert n==1,key
    path = folder/'config.yml'
    path.write_text(config)
    env = dict(os.environ, ROCR_VISIBLE_DEVICES=hip_id(), HIP_VISIBLE_DEVICES='0', PYTHONPATH=str(exl),
               EXL3_DFLASH2_HOST_CB='1', EXL3_GRAPHS='0', PYTORCH_ROCM_ARCH='gfx1201',
               EXL3_GEMV_WMMA='1', EXL3_DEC_GROUP='1', EXL3_DEC_WARPS='4', EXL3_DEC_BLOCK_N='16',
               EXL3_DEC_Q4W='1', EXL3_DEC_STAGES='2', HF_HUB_OFFLINE='1')
    if tuning=='packed': env['EXL3_DEC_Q4W']='0'
    if tuning=='group0': env['EXL3_DEC_GROUP']='0'
    if profile!='glimmer':
        env.update(EXL3_DEC_Q4W='0',EXL3_MOE_CPU_SWAP=os.getenv('RF_EXL_SWAP','0'),
                   EXL3_MOE_SPLIT_BALANCE=os.getenv('RF_EXL_BALANCE','1'),XDG_CACHE_HOME=str(models/'cache'))
    elif tuning=='stock':
        for key in ['EXL3_DEC_WARPS','EXL3_DEC_BLOCK_N','EXL3_DEC_STAGES']: env.pop(key)
        env.update(EXL3_GEMV_WMMA='0',EXL3_GEMV_MAX_M='8',EXL3_BC_MLP_MAX_ROWS='8',EXL3_DEC_GROUP='0',EXL3_DEC_Q4W='0')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',8096))
    if serve:
        os.chdir(tabby)
        python=str(root/'tools/glimmer/bin/python')
        os.execve(python,[python,'-u','main.py','--config',str(path)],env)
    samples=[vram()]
    watts=[]
    sensor=next((gpu/'hwmon').glob('hwmon*/power1_average'),None)
    stop=threading.Event()
    def sample():
        while not stop.wait(.15):
            samples.append(vram())
            if samples[-1]>VRAM_LIMIT_MIB:
                print(spec,'desktop VRAM reserve reached',flush=True)
                proc.terminate()
                return
            if sensor: watts.append(int(sensor.read_text())/1e6)
    with (folder/'server.log').open('w') as log:
        proc=subprocess.Popen([root/'tools/glimmer/bin/python','-u','main.py','--config',path],env=env,cwd=tabby,stdout=log,stderr=subprocess.STDOUT)
    monitor=threading.Thread(target=sample,daemon=True)
    monitor.start()
    try:
        deadline=time.monotonic()+480
        model=None
        while time.monotonic()<deadline and proc.poll() is None:
            try:
                # /models may list every installed pack, in directory order.
                model=api('model')['id']
                if expected.casefold()==model.casefold(): break
            except (OSError,IndexError): pass
            time.sleep(1)
        else: raise RuntimeError(f'Expected active model {expected!r}, got {model!r}; exit={proc.poll()}\n'+(folder/'server.log').read_text()[-1100:])
        def ask(name,text,limit,answer=None):
            start=time.monotonic()
            index=len(watts)
            effort='xhigh' if tuning=='xhigh' and name=='code' else 'low'
            r=api('chat/completions',dict(model=model,messages=[dict(role='user',content=text)],max_tokens=limit,temperature=0,reasoning_effort=effort),
                  timeout=1200 if name=='window' and profile!='glimmer' else 300)
            r['seconds']=time.monotonic()-start
            power=watts[index:]
            if power: r['board_w']=round(sum(power)/len(power),2)
            u=r['usage']; content=r['choices'][0]['message']['content'] or ''
            r['ok']=None if name=='warmup' else (content.strip()==answer if answer else u['completion_tokens']>=limit)
            if name=='vision': r['ok']='chrome' in content.lower()
            r['peak_mib']=max(samples)
            (folder/(name+'.json')).write_text(json.dumps(r,indent=2))
            print(spec,name,r['ok'],u['completion_tokens'],u.get('completion_tokens_per_sec'),round(u['completion_tokens']/r['seconds'],2),max(samples),flush=True)
            if r['ok'] is False: raise RuntimeError('Failed check: '+name)
            return u['completion_tokens']
        ask('warmup','Say hello',96)
        ask('math','Compute 19 times 6 minus 2. Reply with only the integer.',512,'112')
        ask('count','Count from 1 to 20. Output only comma-separated integers without spaces.',512,','.join(map(str,range(1,21))))
        ask('code','Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.',1024)
        ask('recall','The reference code is XR-59271.\n'+'This line contains no code.\n'*960+'Reply with only the reference code.',512,'XR-59271')
        if os.getenv('RF_EXL_PAIR')=='1':
            prompts=['Implement a complete chess engine in Python with tests.',
                     'Implement a Python ray tracer with reflections, shadows, and tests.']
            results=[]
            def worker(i):
                results.append(ask(f'pair{i}',prompts[i],512))
            threads=[threading.Thread(target=worker,args=(i,)) for i in range(2)]
            start=time.monotonic()
            for thread in threads: thread.start()
            for thread in threads: thread.join()
            elapsed=time.monotonic()-start
            if results!=[512,512]: raise RuntimeError('Incomplete simultaneous responses')
            (folder/'pair.json').write_text(json.dumps(dict(seconds=elapsed,slots=slots,aggregate_tps=sum(results)/elapsed)))
            print(spec,'paired wall tok/s',sum(results)/elapsed,flush=True)
        if os.getenv('GLIMMER_VERIFY')=='1':
            ask('second','Write the complete Python source for a small SQLite library management application with a command line interface, book checkout and return, and extensive unit tests.',1024)
            ask('fixed','Count from 1 to 150 inclusive. Output only the comma-separated integers on one line, without spaces or commentary.',2048,','.join(map(str,range(1,151))))
            ask('deep','The project label is HAZEL-731.\n'+'No information is recorded on this line.\n'*3000+'Reply with only the project label.',512,'HAZEL-731')
        if os.getenv('GLIMMER_VISION')=='1':
            icon=Path('/usr/share/icons/hicolor/128x128/apps/google-chrome.png')
            uri='data:image/png;base64,'+base64.b64encode(icon.read_bytes()).decode()
            ask('vision',[dict(type='image_url',image_url=dict(url=uri)),dict(type='text',text='Which web browser does this icon represent? Answer only with its name.')],512,'Chrome')
        if os.getenv('GLIMMER_WINDOW')=='1':
            # This line costs nine tokens on Qwen4 and eight on the other packs.
            repeats=int(ctx)*(105 if profile=='qwen4' else 118)
            ask('window','The shipment code is MAPLE-614.\n'+'No information is recorded on this line.\n'*repeats+'Reply with only the shipment code.',512,'MAPLE-614')
    finally:
        stop.set()
        monitor.join()
        proc.terminate()
        try: proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill();proc.wait()
        # A server can finish an in-flight request while handling SIGTERM.
        if max(samples)>VRAM_LIMIT_MIB:
            (folder/'guard.json').write_text(json.dumps(dict(peak_mib=max(samples), limit_mib=VRAM_LIMIT_MIB)))
    if (folder/'guard.json').exists():
        raise RuntimeError(f'Desktop VRAM limit exceeded: {max(samples)} MiB')

serve=sys.argv[1:2]==['--serve']
args=sys.argv[2:] if serve else sys.argv[1:]
if serve and len(args)>1: raise SystemExit('Pass only one configuration to --serve')
failed=[]
for i,spec in enumerate(args or ['64:15:512:q6']):
    folder=directory/f'{i}-{spec.replace(":","-")}'
    folder.mkdir()
    try: trial(spec,folder)
    except (OSError,RuntimeError) as exc:
        if serve: raise
        failed.append(spec)
        message=str(exc)
        guard=folder/'guard.json'
        if guard.exists():
            peak=json.loads(guard.read_text())['peak_mib']
            message=f'Desktop VRAM guard stopped the server ({peak} MiB > {VRAM_LIMIT_MIB} MiB). {message}'
        (folder/'error.txt').write_text(message)
        print(spec,message,flush=True)
        if guard.exists() or vram()>VRAM_LIMIT_MIB: break
    if i+1<len(args):
        deadline=time.monotonic()+20
        while vram()>4096 and time.monotonic()<deadline: time.sleep(.25)
        if vram()>4096: raise RuntimeError('GPU memory still occupied')
if failed: raise SystemExit('Failed trials: '+', '.join(failed))
