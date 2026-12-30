"""Qwen3.8-Flash-Next IQ2_XS, using the installed HIP binaries with private data."""
import os,sys,json
from pathlib import Path
from gpu_devices import hip_id

root=Path(__file__).resolve().parent
data=root/'models/qwen38'
terminal=root/'src/strata-current/terminal'
engine=root/'build/qwen38-engine'

def config(ctx,depth):
    if ctx not in (8192,16384,32768,65536,131072,262144) or depth not in (0,2,3,4): raise ValueError('Native IQ accepts plain mode or spec widths 2–4')
    shard=data/'IQ2_XS/Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00001-of-00002.gguf'
    pack=data/'pack'
    args=['--pack',str(pack),'--native',str(shard),'--ple-gguf',str(shard).replace('00001-of','00002-of'),
          '--mmap-experts','--expert-profile',str(terminal/'data/expert-profile.bin'),'--expert-cache','auto',
          '--prefill','auto','--max-context',str(ctx),'--kv','int8' if ctx>8192 else 'fp16','--pool-workers','7','--vram-reserve-mib','1536','--vision']
    if depth:
        pmin=os.getenv('QWEN38_PMIN','0.5')
        if not 0 <= float(pmin) <= 1: raise ValueError('QWEN38_PMIN must be in [0, 1]')
        args+=['--spec',str(depth),'--spec-min-p',pmin,'--mtp',str(data/'mtp/rt')]
    else: args+=['--spec','2','--suffix-draft','0']
    interval=os.getenv('QWEN38_CHECKPOINT')
    chunk=os.getenv('QWEN38_CHUNK','auto')
    if chunk not in ('auto','2048','4096','6400','8192'): raise ValueError('Unsupported prefill chunk')
    args[args.index('--prefill')+1]=chunk
    if interval:
        if interval not in ('2048','4096','8192','16384'): raise ValueError('Unsupported checkpoint interval')
        args.extend(['--prompt-cache-every',interval])
        if os.getenv('QWEN38_TAIL')=='1': args.append('--prompt-cache-tail')
    return dict(exe=str(engine/'strata'),cwd=str(terminal),tokenizer=str(pack/'tokenizer'),args=args,args_written=args.copy(),
        backend='hip',model_name='qwen3.8-flash-next-iq2_xs',log=str(root/'logs/qwen38-engine.log'),parallel=1,
        host='127.0.0.1',port=8081,open_browser=False,drafting='mtp' if depth else 'off',
        vision=dict(exe=str(engine/'strata-vision'),mmproj=str(data/'mmproj-Qwen3.8-Flash-Next-BF16.gguf'),model=str(shard),gpu=False,threads=8,max_tokens=300))

if __name__=='__main__':
    depth=int(sys.argv[2]); cfg=config(int(sys.argv[1])*1024,depth)
    reserve=os.environ.get('QWEN38_RESERVE','1536')
    if reserve not in ('1024','1280','1536','2048','2304'): sys.exit('Unsupported Qwen3.8 VRAM reserve')
    cfg['args'][cfg['args'].index('--vram-reserve-mib')+1]=reserve
    cfg['args_written']=cfg['args'].copy()
    if not (data/'.model-ready').exists() or depth and not (data/'.mtp-ready').exists(): sys.exit('Qwen3.8 preparation incomplete')
    home=root/'build/qwen38-home'; home.mkdir(exist_ok=True)
    path=home/'profile.json'; path.write_text(json.dumps(cfg,indent=2))
    os.environ.update(HOME=str(home),XDG_DATA_HOME=str(home/'data'),XDG_CACHE_HOME=str(home/'cache'),XDG_CONFIG_HOME=str(home/'config'),PYTHONPATH=str(terminal),PYTHONDONTWRITEBYTECODE='1')
    os.environ['ROCR_VISIBLE_DEVICES']=hip_id()
    os.execv(sys.executable,[sys.executable,str(terminal/'serve/server.py'),'--engine','strata','--config',str(path),'--host','127.0.0.1','--port','8081'])
