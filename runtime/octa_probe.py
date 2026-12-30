"""Private 32K OctaQuanta comparison. Run under the workstation GPU lock."""
import json,os,signal,subprocess,sys,time,threading
from pathlib import Path
from jinja2.sandbox import SandboxedEnvironment
from tokenizers import Tokenizer
from gpu_devices import primary,hip_id
from qwen4_local import check
from q4_quality import cases,score

root=Path(__file__).resolve().parents[3]
base=root/'Profiles/B/octa';models=Path.home()/'Models/Qwen4-35B';weights=models/'OctaQuanta'
variant=sys.argv[1];assert variant in ('e8p12','fast_mix')
depth=int(sys.argv[2]);assert depth in (1,2,3,4)
out=root/'Profiles/B/runs'/f'{time.time_ns()}-{variant}-{depth}';out.mkdir(mode=0o700);print(out,flush=True)
model=weights/f'qwen4_v5_{variant}.strata'
assert model.is_file()
token_dir=next((models/'EXL3/models').glob('*/tokenizer.json')).parent
tok=Tokenizer.from_file(str(token_dir/'tokenizer.json'))
# Transformers uses these markers for training masks. Preserve whitespace stripping.
source=(token_dir/'chat_template.jinja').read_text()
for tag in ('generation','endgeneration'):
    source=source.replace('{%- '+tag+' -%}', '{#- mask -#}')
template=SandboxedEnvironment().from_string(source)
gpu=primary();assert gpu.name=='0000:0d:00.0';hw=next(gpu.glob('hwmon/hwmon*'));check(gpu,hw,1500)
args=[base/'hip/strata-q4-lite','--model',model,'--ple-gguf',weights/'Qwen4-35B-A3B-PLE-Q4_0.gguf','--mtp',weights/'Qwen4-35B-A3B-MTP.strata','--spec',str(depth),'--ple-io','mmap','--max-ctx','32768','--kv','int8','--vram-reserve-mib',os.environ.get('OCTA_RESERVE','2304'),'--vision',weights/'Qwen4-35B-A3B-Vision.strata','--vision-device','cpu','--serve']
mode=sys.argv[3] if len(sys.argv)>3 else 'full'
flags={'full':[], 'plain':[], 'lookup':['--lookup','4','--lookup-max-t','8'],
       'confidence':['--mtp-conf','0.5'], 'both':['--lookup','4','--lookup-max-t','8','--mtp-conf','0.5']}
args.extend(flags[mode])
(out/'setup.json').write_text(json.dumps(dict(mode=mode,depth=depth,variant=variant,reserve=args[args.index('--vram-reserve-mib')+1],switches=flags[mode])))
def abort(*args):raise TimeoutError('launch time limit')
signal.signal(signal.SIGALRM,abort);signal.alarm(570)
p=subprocess.Popen(args,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=(out/'engine.log').open('w'),env=dict(os.environ,ROCR_VISIBLE_DEVICES=hip_id()))
def guard():
    peak=0;hot=0
    try:
        while p.poll() is None:
            check(gpu,hw,15850);peak=max(peak,int((gpu/'mem_info_vram_used').read_text())/1048576)
            hot=max(hot,*(int((hw/f'temp{i}_input').read_text())/1000 for i in (2,3)));time.sleep(.08)
    except Exception as exc:
        p.kill();(out/'cutoff').write_text(str(exc))
    finally:(out/'board.json').write_text(json.dumps(dict(peak=peak,hot=hot)))
watch=threading.Thread(target=guard);watch.start()
def ask(name,prompt,expected,limit):
    image=''
    if name=='vision':
        image='image=/usr/share/icons/hicolor/128x128/apps/google-chrome.png '
        prompt=[dict(type='image'),prompt[1]]
    raw=template.render(messages=[dict(role='user',content=prompt)],add_generation_prompt=True)
    ids=tok.encode(raw,add_special_tokens=False).ids
    print(f'GEN {limit} temperature=0 seed=42 {image}'+','.join(map(str,ids)),file=p.stdin,flush=True)
    tokens=[];stats={};start=time.monotonic()
    for line in p.stdout:
        if line.startswith('T '):tokens.append(int(line.split()[1]))
        elif line.startswith('STAT '):stats=dict(t.split('=',1) for t in line.split()[1:] if '=' in t)
        elif line.startswith('ERR'):raise RuntimeError(line)
        elif line.startswith('DONE '):
            _,n,count,ms,decode,finish,*detail=line.split();answer=tok.decode(tokens,skip_special_tokens=False).split('</think>')[-1].split('<|im_end|>')[0].strip()
            valid=int(n)==limit if expected is None else finish=='stop' and score(name,answer,expected) and (name!='ledger' or int(count)>=28000)
            result=dict(name=name,prompt=int(count),tokens=int(n),finish=finish,valid=valid,stats=stats,detail=detail,answer=answer,seconds=time.monotonic()-start,decode_ms=float(decode))
            (out/(name+'.json')).write_text(json.dumps(result));print(name,count,n,finish,stats.get('decode_tps'),valid,flush=True);return
    raise RuntimeError('Engine exited during '+name)
try:
    for line in p.stdout:
        print(line.strip(),flush=True)
        if line.startswith('READY 32768'):break
    else:raise RuntimeError('No 32K engine')
    ask('warm','Reply only with the result of 14 times 8.','112',512)
    ask('adventure','Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.',None,1024)
    ask('sqlite','Write a complete Python SQLite inventory management application with migrations, transaction handling, a command line interface, CSV export, audit history and unit tests. Include all code and a detailed explanation.',None,1024)
    if depth==2 and mode=='full':
        for name,prompt,expected in cases():ask(name,prompt,expected,1024 if name=='ledger' else 2048)
finally:
    signal.alarm(0)
    if p.poll() is None:
        try:print('QUIT',file=p.stdin,flush=True);p.wait(6)
        except (BrokenPipeError,subprocess.TimeoutExpired):p.kill();p.wait()
    watch.join();print((out/'board.json').read_text());assert not (out/'cutoff').exists()
