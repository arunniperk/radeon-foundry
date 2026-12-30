"""Run the upstream text server with isolated storage and the local HIP build."""
import json, os, sys
from pathlib import Path
from gpu_devices import hip_id
os.environ['ROCR_VISIBLE_DEVICES']=hip_id()

root = Path(__file__).resolve().parent
if len(sys.argv)!=2 or sys.argv[1] not in ('compact','compact-dmtp'):
    sys.exit('Usage: ./run.sh compact')
os.environ['PYTHONPATH'] = str(root/'src/strata-current/terminal')
home = root/'build/native-home'
home.mkdir(parents=True, exist_ok=True)
os.environ.update(HOME=str(home), XDG_DATA_HOME=str(home/'data'), XDG_CONFIG_HOME=str(home/'config'), XDG_CACHE_HOME=str(home/'cache'))
pack = root/'models/compact/NemoChonk-Nano-95B-A7B'
reserve = os.getenv('RF_COMPACT_RESERVE', '1536')
if reserve not in ('1536', '2048', '2304', '3072'):
    sys.exit('RF_COMPACT_RESERVE must be 1536, 2048, 2304 or 3072 MiB')
config = dict(exe=str(root/'build/ncx/strata-nemochonk'), arch='nemochonk', backend='hip',
              model_name='nemochonk-compact', tokenizer=str(root/'build/tekken'),
              args=['--model',str(pack)+'-Compact.strata','--ctx',str(int(os.getenv('CONTEXT','8192'))),'--vram-reserve-mib',reserve],
              log=str(root/'logs'/('engine-'+sys.argv[1]+'.log')),host='127.0.0.1',port=8081,open_browser=False)
if budget := os.getenv('NCX_PIN_GIB'):
    if budget not in ('16','24','28'):
        sys.exit('NCX_PIN_GIB must be 16, 24 or 28; unset for automatic sizing')
    config['user_args'] = ['--ram-gib', budget]
if mount := os.getenv('NCX_OFFLOAD'):
    from offload import select
    config['args'][1] = str(select(Path(mount), model='compact', fallback=os.getenv('NCX_FALLBACK')=='1'))
if sys.argv[1]=='compact-dmtp':
    if os.getenv('RF_MTP_POOL') == '1':
        binary = root/'build/ncx-pool/strata-nemochonk'
        if not binary.is_file():
            sys.exit('Run python3 build-compact-pool.py first')
        config['exe'] = str(binary)
        os.environ.update(NCX_PP_CHUNK='2048', NCX_PP_FRAC='0.5')
    if os.getenv('STRATA_COMPACT_GREEDY')=='1': config['sampling']={'temperature':0}
    config['nemochonk_dmtp5'] = str(pack)+'-DMTP5.strata'
    config['args'] += ['--spec','1']
    os.environ['NCX_SPEC_MTP']='1'
else:
    config['args'] += ['--spec','1' if os.getenv('NCX_LOOKUP_ONLY')=='1' else '0']
path = home/(sys.argv[1]+'.json')
path.write_text(json.dumps(config,indent=2))
server = root/'src/strata-current/terminal/serve/server.py'
os.execv(sys.executable,[sys.executable,str(server),'--engine','strata','--config',str(path),'--host','127.0.0.1','--port','8081'])
