"""Private workstation replay. Requires the existing Foundry desktop service files."""
import sys,os,time,threading,signal,json,statistics
from runtime115 import Guard,ReplyMemory,read_sample
from pathlib import Path
from dev_profiles import plan as preset,PROFILES
staged=os.getenv('RF_RESTORED05')=='1'
if staged:
    import secrets,tempfile
    state=tempfile.TemporaryDirectory()
    (Path(state.name)/'key').write_text(secrets.token_hex(32))
    os.environ.update(RF_STATE_DIR=state.name,RF_AUTO_RESOURCES='1',RF_CORE_POLICY='safe')
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'rf-core/desktop/service'))
else:
    sys.path.insert(0,str(Path.home()/'.local/share/rf-launcher'))
    os.environ.pop('RF_AUTO_RESOURCES',None)
import foundry as f
if os.environ.get('RF_STAGED_TABLE'):f.TABLE=json.loads(Path(os.environ['RF_STAGED_TABLE']).read_text())
prompt='Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.'
root=Path(os.getenv('RF_DEV_OUTPUT',Path(__file__).resolve().parent))/('ctx-'+str(time.time_ns()))
root.mkdir(mode=0o700);print(root,flush=True)
base=f.baseline
def valinor(key,used):
    home=Path.home()/'Models'
    sources={'cascade':'Nemotron-Cascade-3-30B-A3B/*IQ4_XS.gguf',
             'inkling':'Inkling-2-Mini/*IQ3_XXS.gguf',
             'gemma':'Gemma-4-26B/gemma-4-26B_q4_0-it.gguf',
             'qwen38':'Qwen3.8-Flash-Next-122B/IQ2_XS/*00001-of-00002.gguf'}
    path,=home.glob(sources[model])
    cwd=PROFILES/'B/valinor'
    env=dict(LLAMA_TP='0',GGML_CUDA_MOE_CACHE_RESERVE_MB='1536',LLAMA_PLE_RAM='0')
    args=['hip/bin/llama-server','-m',str(path),'--alias',key,'--host','127.0.0.1','--port','8081','-np','1','-t','8','-c','32768','--fit-target','1536','--jinja','-b','512','-ub','256','--moe-tail-skip','0','--cache-ram','0']
    if variant in ('val-dflash','val-small','val-capped') and model=='cascade':
        if variant!='val-dflash':env.update(LLAMA_DFLASH_WEIGHT_Q4='1',LLAMA_DFLASH_HEAD_Q4='1')
        if variant=='val-capped':
            if used>1100:raise ValueError('Insufficient idle VRAM for capped Valinor')
            env.update(GGML_CUDA_MOE_CACHE_BUDGET_MB='9728')
        args+=['-md',str(path.parent/'DFlash2/draft.gguf'),'--spec-type','draft-dflash','--spec-draft-n-max','7']
    elif variant=='val-mtp' and model in ('gemma','qwen38'):
        if model=='gemma':
            draft,=path.parent.glob('*assistant*gguf')
            args+=['--valinor-auto','off','-fa','on','-ctk','q8_0','-ctv','q8_0']
        else:
            draft=path.parents[1]/'mtp/mtp-q2_0.gguf'
        args+=['-md',str(draft),'--spec-type','draft-mtp','--spec-draft-n-max','4','--spec-draft-ngl','all','--spec-draft-p-min','0.5' if model=='qwen38' else '0']
    elif variant=='val-stock':
        args+=['--valinor-auto','off','-fa','on','-ctk','q8_0','-ctv','q8_0']
        if model=='cascade':args+=['--n-cpu-moe','16']
    elif variant!='val-auto':raise ValueError(variant)
    row.update(options=env,command=args,idle=used,reserve_mib=1536)
    return cwd,args,env,8081
def plan(key,used):
    if variant.startswith('tempest-'):
        from tempest05 import launch
        args,env=launch(PROFILES,folder,model,k,variant,f.qwen4_local.PROFILE)
        row.update(command=args,options=env,idle=used,reserve_mib=1536)
        return PROFILES/'C/tempest/src',args,env,8081
    if variant.startswith('r691-'):
        from diet05 import flash_command
        if model!='qwen38' or k!=32:raise ValueError('Expected 32K Flash Next')
        args=flash_command(key,variant)
        env={'MOE_EXPERT_CACHE_RESERVE_MIB':'1536'}
        row.update(options=env,command=args,idle=used,reserve_mib=1536)
        return folder,args,env,8081
    if variant.startswith('k384-'):
        from diet05 import command
        if model!='compact' or k!=32:raise ValueError('Expected 32K Mistral')
        args=command(key,variant)
        env={'MOE_EXPERT_CACHE_RESERVE_MIB':'1536','MOE_EXPERT_CACHE_MIB':'0'} if '-r691' in variant else {}
        if '-r691first-' in variant:env['LLAMA_HOST_EXPERTS_FROM_END']='0'
        row.update(options=env,command=args,idle=used,reserve_mib=1536)
        return folder,args,env,8081
    if variant.startswith('val-'):return valinor(key,used)
    cwd,args,env,port=base(key,used)
    if variant:
        assert k==32
        if variant.startswith('kv-') and variant not in ('kv-312host','kv-312full'):
            mode=variant[3:]
            if model in ('qwen4','qwen38') and mode in ('full','host'):
                if model=='qwen4':env.update(STQ_KV='int8',STQ_RESERVE='3072')
                if mode=='host':
                    script=cwd/('run.sh' if model=='qwen4' else 'qwen38.py')
                    if model=='qwen4':
                        src=script.read_text().replace('stq_opts=()', 'stq_opts=(--kv-resident 20480)')
                        args=['bash','-c',src,str(script),'qwen4']
                    else:
                        src=script.read_text().replace("args=['--pack'", "args=['--kv-resident','20480','--pack'")
                        args=[args[0],'-c',f'__file__={str(script)!r}'+chr(10)+src,*args[2:]]
                    assert src!=script.read_text()
            elif model=='glimmer' and mode in ('q4','q6'):
                env['GLIMMER_SPEC']=f'32:15:1024:tuned:{mode}'
            elif model=='compact' and mode in ('full','host'):
                env.update(RF_EXL_SPLIT='352',EXL3_SPARSE_KV_SYSMEM_LAYERS='-1' if mode=='host' else '0')
            else:raise ValueError(variant)
        elif variant=='desktop':pass
        elif model=='cascade' and variant=='native':row['reserve_mib']=int(args[args.index('--fit-target')+1])
        elif model=='qwen38' and variant=='4-chunk2048':
            args[-1]='4'
            env.update(QWEN38_RESERVE='1536',QWEN38_PMIN='0.4',QWEN38_CHUNK='2048')
        elif model=='qwen38' and variant in ('4-2304-0.4','4-2304-0.5','3-2304-0.5','4-1536-0.5','4-1536-0.4','3-1536-0.5','4-1536-0.45','4-1536-0.35','4-1536-0.30','4-1536-0.25','3-1536-0.35'):
            args[-1],env['QWEN38_RESERVE'],env['QWEN38_PMIN']=variant.split('-')
        elif model=='qwen38' and variant.startswith('fast-'):
            from q38_fast05 import options
            os.environ.pop('STRATA_URL',None)  # Local benchmark has its own endpoint.
            if any(k.startswith('STRATA_') for k in os.environ):raise ValueError('Use a clean experiment environment')
            args[-1]='4'
            if variant.startswith('fast-traffic-'):
                from q38_traffic05 import launch
                args,overlay=launch(cwd,args,variant)
                env.update(overlay)
                row['reserve_mib']=1536
            else:env.update(options(variant))
        elif model=='qwen38' and variant.startswith('iq-'):
            from muse100 import iq_options
            args[-1]='4'
            env.update(iq_options(variant))
        elif model=='qwen38' and variant.startswith('draft-'):
            arm={'draft-fuse':'STRATA_MTP_FUSE_HEAD_GR','draft-stream':'STRATA_MTP_SIDE_STREAM',
                 'draft-cost':'STRATA_SPEC_COST','draft-tier':'STRATA_MTP_2TIER_VOCAB'}[variant]
            args[-1]='4'
            env.update(QWEN38_RESERVE='1536',QWEN38_PMIN='0.4')
            env[arm]='1'
        elif model=='bolt' and variant in ('8-4','8-4-p15','8-4-t6','8-3','8-3-ub64'):
            args[args.index('--n-cpu-moe')+1]='8'
            args[args.index('--spec-draft-n-max')+1]=variant.split('-')[1]
            if variant.endswith('p15'):args[args.index('--spec-draft-p-min')+1]='0.15'
            if variant.endswith('t6'):args[args.index('-t')+1]='6'
            if variant.endswith('ub64'):args[args.index('-ub')+1]='64'
        elif model=='glimmer' and variant in ('window-0.5','window-1.0','window-1.5'):
            env.update(RF_WINDOW05=variant.split('-')[1],RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',
                       GLIMMER_SPEC='32:15:1024:dynamic:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith(('phase-','fold-')):
            from phase_split05 import MODES
            mode=variant.partition('-')[2]
            if mode not in MODES:raise ValueError(variant)
            if variant.startswith('fold-'):env['RF_REDUCE05']='1'
            env.update(RF_PHASE05=mode,RF_HEAD05='0',RF_EXL_FULL32='1',RF_TILE05='4-32-1',
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant=='wait-2':
            env.update(RF_WAIT05='1',RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant in ('block-2','block-4','block-2-wide'):
            env.update(RF_BLOCK05='1',RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT=variant.split('-')[1],
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            if variant.endswith('-wide'):env['RF_TILE05']='4-32-1'
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant in ('fuse-control','fuse-interior'):
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',RF_TILE05='4-32-1',
                       RF_MUSE_FUSE05=str(int(variant=='fuse-interior')),
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant in ('cb-host','cb-device'):
            env.update(RF_CB05=variant[3:],RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('gemv-'):
            mode=variant[5:]
            from muse100 import gemv_options
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            env.update(gemv_options(mode))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('mix-'):
            mode=variant[4:]
            if mode not in ('8','32','adaptive','fixed'):raise ValueError('Invalid combination')
            if mode in ('8','32'):env['RF_SELECTOR05']=mode
            if mode=='adaptive':env['RF_WINDOW05']='1.0'
            tune='dynamic' if mode=='adaptive' else 'tuned'
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',RF_TILE05='4-32-1',
                       GLIMMER_SPEC=f'32:15:1024:{tune}:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('transition-'):
            from transition05 import STRENGTHS
            value=variant.partition('-')[2]
            if value not in STRENGTHS:raise ValueError('Invalid strength')
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',RF_SELECTOR05='16',RF_TRANSITION05=value,
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('select-'):
            _,width,mult=variant.split('-')
            if mult not in ('2','4'):raise ValueError('Invalid split')
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT=mult,RF_SELECTOR05=width,
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('tile-'):
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',RF_TILE05=variant[5:],
                       GLIMMER_SPEC='32:15:1024:tuned:q4',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant.startswith('split-'):
            _,mult,kv,depth=variant.split('-')
            if mult not in ('1','2','3','4','6') or kv not in ('q4','q6','q8') or depth not in ('8','10','11','12','13','14','15'):
                raise ValueError('Unexpected Muse schedule')
            env.update(RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT=mult,
                       GLIMMER_SPEC=f'32:{depth}:1024:tuned:{kv}',XDG_CACHE_HOME=str(folder/'cache'))
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant in ('head0','head8192','head16384'):
            env.update(RF_HEAD05=variant[4:],RF_EXL_FULL32='1',XDG_CACHE_HOME=str(folder/'cache'),GLIMMER_SPEC='32:15:1024:tuned:q4')
            if os.getenv('RF_HELDOUT05')=='1':
                row['heldout']='sqlite'
                if variant!='head0':
                    import hashlib
                    seed=Path(os.environ['RF_SYNTHETIC05'])
                    data=seed.read_bytes()
                    row['seed_sha256']=hashlib.sha256(data).hexdigest()
                    if row['seed_sha256']!=os.environ['RF_DIGEST05']:raise ValueError('Unexpected frequency profile')
                    dest=folder/'cache/exllamav3/token_stats'/seed.name
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(data)
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['GLIMMER_SPEC']]
        elif model=='glimmer' and variant in ('15-tuned','13-tuned','14-tuned','15-packed'):
            depth,mode=variant.split('-');env['GLIMMER_SPEC']=f'32:{depth}:1024:{mode}:q4'
        elif model=='inkling' and variant in ('greedy','r17','depth7','p65'):
            args[-1]='32:7:p0.7' if variant=='depth7' else '32:6:p0.7'
            if variant=='p65':args[-1]='32:6:p0.65'
            if variant=='r17':env['IE_INK_R17_Q4_VER']='1'
        elif variant=='selected':
            cwd,args,env,port=production(key,used)
            row['selected']=f.profile(key,used)
        elif variant in f.desktop_policy.VARIANTS.get(model,()):
            if used>f.desktop_policy.IDLE[model]:raise RuntimeError('Desktop too busy for this profile')
            f.desktop_policy.apply(variant,model,args,env,f.inkling_local.PROFILES['greedy'])
        elif model=='qwen4' and variant in ('rd-base','rd-stride','rd-group','rd-pipeline','rd-kv'):
            from rdna05 import BASE,OUT,once
            cwd=BASE
            env=f.qwen4_local.settings(False,{})
            env.update(STQ_KV='nvfp4',STQ_PLE='direct')
            dest=OUT/variant[3:]
            digest=(dest/'digest').read_text().strip()
            f.qwen4_local.verify(dest/'basalt',digest)
            row['kernel_sha256']=digest
            env['RF_KERNEL05']=str(dest/'basalt')
            script=cwd/'run.sh'
            body=once(script.read_text(),'--engine-bin "$engine"','--engine-bin "$RF_KERNEL05"')
            if os.getenv('RF_SHORT_LEDGER')=='1':
                body=once(body,'"${stq_opts[@]}"','"${stq_opts[@]}" --expert-cache 8000')
                row['expert_cap']=8000
            args=['bash','-c',body,str(script),'qwen4']
        elif model=='qwen4' and variant in ('fixed115','packed115','tile32','width7'):
            if used>1100:raise RuntimeError('Qwen4 idle guard')
            kernel,digest=('draft115-tile4-groups32','5e2a678c4e607c2c4f08766a4612f240f0fedc5774dd9cd4f435a94784d74fb8') if variant=='tile32' else ('draft115','2b234323d2bc7c985ac4a26321f8a63e9e533e5ba9c7ac6de3260f39d2871afb')
            cwd,_,env=preset('B','kernel',[kernel],json.loads((PROFILES/'B/settings.json').read_text()))
            f.qwen4_local.verify(PROFILES/'B/kernels'/kernel/'basalt',digest)
            env.update(RF_DEV_OUTPUT=str(root),RF_DEV_PROFILE='B')
            if variant=='width7':env['WIDTH']='7'
            if variant!='fixed115':env.update(STQ_KV='nvfp4',STQ_PLE='direct')
        elif model=='qwen4':
            if used>1536:raise RuntimeError('Qwen4 idle guard')
            env=f.qwen4_local.settings(False,{})
            if variant in ('packed','balanced','wave','accept'):
                env.update(STQ_KV='nvfp4',STQ_PLE='direct')
                if variant in ('wave','accept'):env['RF_'+variant.upper()]='1'
                if variant=='balanced':env['STQ_RESERVE']='1792'
            elif variant=='fast':env.update(STQ_DECAY='0.7')
            elif variant!='hot':raise ValueError(variant)
        elif model=='inkling':
            args[-1]=f.inkling_local.PROFILES[variant]
        elif model=='gemma':
            env.update(GEMMA_ENGINE='boosts-adaptive',GEMMA_MTP='4',GEMMA_RESERVE=variant,UBATCH='256')
        elif model=='bolt':
            layers,depth=variant.split('-')
            args[args.index('--n-cpu-moe')+1]=layers
            args[args.index('--spec-draft-n-max')+1]=depth
        elif model=='compact' and variant in ('312-mtp1','312-mtp2','312-mtp3','312-base','312-vision','312-direct','312-ledger','kv-312host','kv-312full'):
            cwd=PROFILES/'B/strata-exl3'
            tools=PROFILES.parent/'build/rf-release-test/tools'
            weights=Path.home()/'Models/Mistral-5-Nano-95B/Strata-EXL3'
            if not (weights/'SHA256SUMS').is_file():raise ValueError('Unverified 3.12 pack')
            port=18085
            small=variant in ('312-direct','312-ledger','kv-312host','kv-312full')
            args=[str(tools/'glimmer/bin/python'),str(cwd/'src/tools/run_exl3.py'),'--family','mistral5',
                  '--engine-bin',str(cwd/'hip/strata'),'--model-dir',str(weights/'NemoChonk-Nano-95B-A7B-Preview-sc_3.12bpw'),
                  '--gpu','0','--reserve','3072' if small else '2304','--cpu','auto','--max-context','32768','--prefill','512' if small else '2048',
                  '--kv','q8_0','--draft','mtp','--spec',variant[-1] if variant.startswith('312-mtp') else '0' if variant=='312-base' else '2','--port',str(port)]
            args+=['--engine-log',str(f.HERE/'native.log')]
            if small:args+=['--prompt-cache','0']
            if variant.startswith('kv-312'):args+=['--kv-resident','16384' if variant=='kv-312host' else '0']
            if variant in ('312-vision','312-direct'):
                args+=['--vision','cpu','--vision-exe',str(cwd/'vision/bin/strata-vision'),'--mmproj',str(next((weights/'vision').glob('mmproj-*.gguf')))]
            env=dict(PYTHONPATH=str(tools/'native-python/lib/python3.12/site-packages'),STRATA_EXL3_CPU_MAX_ISA='avx2')
        elif model=='compact' and variant in ('cpu-control','cpu-prefetch','cpu-packed','cpu-both','cpu-h0','cpu-h4','cpu-h8'):
            env['EXL3_MOE_CPU_FRACTIONAL_SWIZZLE']=str(int(variant in ('cpu-packed','cpu-both')))
            env.update(RF_CPU_EXPERT05=variant[4:],EXL3_MOE_CPU_TIER='avx2',EXL3_MOE_CPU_THREADS='7',
                       RF_EXL_PROFILE='compact',RF_EXL_SPLIT='368',RF_EXL_SWAP='0',RF_EXL_BALANCE='1',
                       RF_EXL_FULL32='1',RF_EXL_SLOTS='1',COMPACT_EXL_SPEC='32:1:1024:stock:q4')
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['COMPACT_EXL_SPEC']]
            if variant.startswith('cpu-h'):env.update(RF_CPU_EXPERT05='control',RF_SUFFIX05=variant[5:])
        elif model=='compact' and variant in ('cpu-p360','cpu-p352'):
            env.update(RF_CPU_EXPERT05='packed',EXL3_MOE_CPU_TIER='avx2',EXL3_MOE_CPU_THREADS='7',
                       RF_EXL_PROFILE='compact',RF_EXL_SPLIT=variant[-3:],RF_EXL_SWAP='0',RF_EXL_BALANCE='1',
                       EXL3_MOE_CPU_FRACTIONAL_SWIZZLE='1',RF_EXL_FULL32='1',RF_EXL_SLOTS='1',COMPACT_EXL_SPEC='32:1:1024:stock:q4')
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['COMPACT_EXL_SPEC']]
        elif model=='compact' and variant in ('place-control','place-balanced'):
            env.update(RF_MISTRAL_FAST05=str(int(variant=='place-balanced')),RF_EXL_PROFILE='compact',
                       RF_EXL_SPLIT='368',RF_EXL_SWAP='0',RF_EXL_BALANCE='1',RF_EXL_FULL32='1',RF_EXL_SLOTS='1',
                       COMPACT_EXL_SPEC='32:1:1024:stock:q4')
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['COMPACT_EXL_SPEC']]
        elif model=='compact' and variant.startswith('rank-'):
            import hashlib
            _,mode,split=variant.split('-')
            if mode not in ('control','uniform','balanced') or split not in ('360','368'):raise ValueError(variant)
            env.update(RF_EXL_SPLIT=split,RF_EXL_SWAP='0',RF_EXL_BALANCE='0' if mode=='uniform' else '1',
                       COMPACT_EXL_SPEC='32:1:1024:stock:q4')
            if mode!='control':
                seed=Path(os.environ['RF_ROUTE_SEED05'])
                row['seed_sha256']=hashlib.sha256(seed.read_bytes()).hexdigest()
                if row['seed_sha256']!='cb67408b13067b4609b1c9763493f958869881097b9ded2f30881656008bdab9':raise ValueError('Unexpected routing profile')
                env['EXL3_MOE_CPU_SPLIT_STATS']=str(seed.resolve())
        elif model=='compact' and variant.startswith('dma-'):
            budget=variant.split('-')[1]
            if budget not in ('0','1','3','6'):raise ValueError('Invalid DMA budget')
            ram=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])
            if ram<40*1024**2:raise RuntimeError('Need 40 GiB available for the pinned arena trial')
            env.update(RF_EXL_PROFILE='compact',RF_PIN05='1',RF_EXL_SPLIT='368',RF_EXL_SWAP=str(int(budget!='0')),
                       EXL3_MOE_CPU_SWAP_DEBUG='1',EXL3_MOE_CPU_PROMOTE_BUDGET=budget,EXL3_MOE_CPU_PROMOTE='2',
                       EXL3_MOE_PINNED_ARENA='1',COMPACT_EXL_SPEC='32:1:1024:stock:q4')
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['COMPACT_EXL_SPEC']]
        elif model=='compact' and variant.startswith('sweep-'):
            _,depth,budget=variant.split('-')
            if depth not in ('0','1') or budget not in ('2','5','10'):raise ValueError('Unsupported schedule')
            env.update(RF_EXL_PROFILE='compact',RF_SIENNA_MOE05='1',RF_EXL_SWAP='1',RF_EXL_SPLIT='368',
                       EXL3_MOE_CPU_PROMOTE='0',EXL3_MOE_CPU_SWAP_INTERVAL='128',EXL3_MOE_CPU_SWAP_MAX='8',
                       RF_SIENNA_SWEEP_MS=budget,RF_EXPERT_DIR05=str(folder/'stats'),COMPACT_EXL_SPEC=f'32:{depth}:1024:stock:q4')
            args=['python3',str(Path(__file__).resolve().with_name('glimmer-bench.py')),'--serve',env['COMPACT_EXL_SPEC']]
        elif model=='compact' and variant.startswith('workers-'):
            _,threads,split=variant.split('-')
            if threads not in ('5','6','7','8') or split not in ('360','368'):
                raise ValueError('Unknown CPU placement')
            env.update(EXL3_MOE_CPU_THREADS=threads,RF_EXL_SPLIT=split,COMPACT_EXL_SPEC='32:1:1024:stock:q4')
        elif model=='compact':
            depth,split,mode=variant.split('-')
            env.update(RF_EXL_SPLIT=split,COMPACT_EXL_SPEC=f'32:{depth}:1024:{mode}:q4')
        else:raise ValueError(model)
        if os.getenv('RF_RECHECK')=='1':
            reserve={'qwen38':'QWEN38_RESERVE','qwen4':'STQ_RESERVE','gemma':'GEMMA_RESERVE'}.get(model)
            if reserve:env[reserve]='1536'
            if model=='bolt':args[args.index('--fit-target')+1]='1536'
            row['reserve_mib']=1536 if reserve or model=='bolt' else None
        row.update(variant=variant,options=env,command=args[:2] if args[1:2]==['-c'] else args,idle=used)
    if port==8096:
        flag='COMPACT_EXL_SPEC' if model=='compact' else 'GLIMMER_SPEC'
        env[flag]=str(k)+':'+env[flag].split(':',1)[1]
    row['profile']=env.get('STQ_RESERVE') or env.get('GEMMA_RESERVE') or env.get('GLIMMER_SPEC') or env.get('COMPACT_EXL_SPEC') or args[-1]
    return cwd,args,env,port
production=f.plan
if staged:
    restore=f.restore_qwen
    def capture(key,window,idle,chosen,tight=False):
        label=restore(key,window,idle,chosen,tight)
        if model=='qwen38' and variant=='fallback05':
            _,args,opts,_=chosen
            if label or opts.get('QWEN38_RESERVE')!='2304' or args[-1]!='3':
                raise RuntimeError('Expected standard Qwen3.8 fallback')
            row.update(command=args.copy(),options=opts.copy(),idle=idle,profile='fallback05')
            return label
        if model in ('qwen4','qwen38') and not label:raise RuntimeError('Profile A not admitted')
        if model not in ('qwen4','qwen38','glimmer') or variant!='restored05':raise ValueError('Invalid staged trial')
        _,args,opts,_=chosen
        row.update(command=args.copy(),options=opts.copy(),idle=idle,profile=label or opts.get('GLIMMER_SPEC'))
        return label
    f.restore_qwen=capture
else:f.plan=plan
def abort(*a):raise TimeoutError('Trial timeout')
signal.signal(signal.SIGALRM,abort)
def ask(text,n,quality=False):
    body=dict(model=p.alias,temperature=0,messages=[dict(role='user',content=text)],max_tokens=n)
    if p.port in (8096,18085) or (model=='glimmer' and variant.startswith('tempest-')):body['reasoning_effort']='none' if variant=='312-direct' else 'low'
    else:body['seed']=42
    if os.getenv('RF_MUSE_CODE05')=='1' and model=='glimmer':body['reasoning_effort']='none'
    if quality and os.getenv('RF_RAW05') in ('1','medium','high'):
        effort=os.environ['RF_RAW05']
        body['reasoning_effort']='none' if effort=='1' else effort
        body['messages'].insert(0,dict(role='system',content='Return the requested value only, as plain text. Never add markdown fences, comments, labels, or explanations.'))
        row['format_mode']='plain-'+body['reasoning_effort']
    direct=model=='qwen4' and os.getenv('RF_DIRECT05')=='1'
    if direct:
        if variant!='packed' and not variant.startswith('tempest-'):raise ValueError('Unsupported direct comparison')
        body['reasoning_effort']='none'
    start=time.monotonic()
    with f.connect(p.port,'POST','/v1/chat/completions',json.dumps(body),p.headers,360 if quality else 145) as r:
        if r.status!=200:raise RuntimeError('HTTP '+str(r.status)+' '+r.read(200).decode(errors='replace'))
        obj=json.load(r)
    dt=time.monotonic()-start;u=obj['usage'];tokens=u['completion_tokens']
    rate=(obj.get('timings') or {}).get('predicted_per_second') or u.get('completion_tokens_per_sec') or u.get('response_token/s')
    result=dict(tokens=tokens,prompt=u.get('prompt_tokens'),decode=float(rate) if rate else None,wall=tokens/dt,finish=obj['choices'][0]['finish_reason'])
    if os.getenv('RF_MUSE_CODE05')=='1' and model=='glimmer':
        msg=obj['choices'][0]['message']
        result['visible']=(msg.get('content') or '').strip()
        result['thinking']=bool(msg.get('reasoning_content') or msg.get('reasoning'))
    if direct:
        message=obj['choices'][0]['message']
        if message.get('reasoning') or message.get('reasoning_content') or not (message.get('content') or '').strip():
            raise ValueError('Expected a direct visible answer')
        result['effort']='none'
    if model=='qwen4' or variant.startswith('tempest-'):
        times=obj.get('timings') or {}
        result['draft']={k:times[k] for k in ('draft_n','draft_n_accepted','decode_windows','decode_window_tokens') if k in times}
    if variant in ('wait-2','split-2-q4-15','fold-2-2','phase-2-2') or variant.startswith(('place-','fast-','cb-','fuse-','cpu-','transition-')):
        import hashlib
        m=obj['choices'][0]['message']
        result['text_digest']=hashlib.sha256(json.dumps([m.get(k) for k in ('content','reasoning','reasoning_content')]).encode()).hexdigest()
    if quality and variant.startswith(('rd-','tempest-')):
        result['prefill']={k:(obj.get('timings') or {}).get(k) for k in ('prompt_n','prompt_ms','prompt_per_second','cache_n')}
    if n==768 or quality:result['answer']=(obj['choices'][0]['message'].get('content') or '').strip()[-(4096 if quality else 100):]
    return result
def renderer_vram(pid):
    """Deduplicate engine DRM clients, including child servers with their own sessions."""
    clients={}
    descendants={pid}
    pending=[pid]
    while pending:
        parent=pending.pop()
        for children in Path(f'/proc/{parent}/task').glob('*/children'):
            try:
                new=set(map(int,children.read_text().split()))-descendants
                pending.extend(new)
                descendants.update(new)
            except (OSError,ValueError):continue
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if int(proc.name) not in descendants and os.getpgid(int(proc.name))!=pid: continue
            for fd in (proc/'fdinfo').iterdir():
                try:
                    fields=dict(line.split(':',1) for line in fd.read_text().splitlines() if ':' in line)
                    if fields.get('drm-pdev','').strip()!='0000:0d:00.0':continue
                    val,unit=fields['drm-memory-vram'].split()
                    clients[fields['drm-client-id'].strip()]=int(val)*{'KiB':1/1024,'MiB':1,'B':1/1048576}[unit]
                except (OSError,KeyError,ValueError):continue
        except OSError:continue
    return sum(clients.values()) if clients else None

def timed_reply(text,n=1024):
    def read():
        return read_sample(p.gpu,p.hw)
    def boundary(action):
        try:
            return action(read)
        except Exception as exc:
            board_stop(p,p.proc,exc)
            raise RuntimeError(p.reason) from exc
    boundary(replies.begin)
    result=ask(text,n)
    result['memory']=boundary(replies.finish)
    result['client_vram_mib']=renderer_vram(p.proc.pid)
    if variant.endswith('-graph'):
        from tempest05 import native_log
        result['graphs']=native_log(folder).count('RF_GRAPH05 ')
    return result

def board_stop(pool,proc,exc):
    pool.reason='Board guard: '+str(exc)
    with f.contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)

def watch(self,proc):
    guard=Guard()
    steady=Guard()
    while proc.poll() is None:
        try:
            window=replies.current()
            values=read_sample(self.gpu,self.hw)
            guard.sample(*values)
            if done.is_set():
                steady.sample(*values)
                row['steady']=steady.summary()
                replies.observe(window,values)
        except Exception as exc:
            board_stop(self,proc,exc)
            break
        row['peak']=round(guard.peak_used_mib,3)
        row['hot']=max(guard.peak_memory_c,guard.peak_junction_c)
        row['runtime']=guard.summary()
        time.sleep(.1)
f.Pool.watch=watch
match_idle=None
for task in sys.argv[1:]:
    task,_,variant=task.partition('@')
    model,*sizes=task.split(':');key=next(key for key,v in f.MODELS.items() if v[1]==model)
    for k in map(int,sizes or [64,128,256]):
        f.change(key,k);ctx=f.MODELS[key][2]
        name,_,_,desc=f.MODELS[key];f.MODELS[key]=(name,model,ctx,desc)
        folder=root/(f'{model}-{k}'+(f'-{variant}-{len(list(root.iterdir()))}' if variant else ''));folder.mkdir()
        if staged:f.STATE=folder
        else:f.HERE=folder
        p=f.Pool();done=threading.Event()
        replies=ReplyMemory()
        row=dict(model=model,k=k,ctx=ctx,peak=0,runs=[],variant=variant)
        if os.getenv('RF_HELDOUT05')=='1':
            if model!='glimmer' or not variant.startswith('head'):raise ValueError('Expected Muse draft-head trial')
            prompt='Write a complete Python SQLite inventory management application with migrations, transaction handling, a command line interface, CSV export, audit history and unit tests. Include all code and a detailed explanation.'
        replication=os.getenv('RF_MUSE_CODE05')=='1'
        if replication:
            if model!='glimmer' or k not in (32,64,128,256) or variant not in ('tempest-16-nvfp4-eager-vision','tempest-16-int8-eager-vision'):raise ValueError('Unsupported replica')
            row['ctx']=k*1024
        elif k!=32 or not variant:raise ValueError('Use model:32@variant')
        try:
            signal.alarm(585)
            deadline=time.monotonic()+40
            limit=f.desktop_policy.IDLE.get(model,1100)
            if model=='qwen38' and os.getenv('RF_FUSION_PAIR')=='1':limit=min(limit,750)
            if model=='qwen38' and variant.startswith('fast-'):limit=min(limit,652)
            if variant.startswith(('cpu-','place-','workers-','sweep-','dma-','rank-')):limit=850
            if staged and variant!='fallback05':limit={'qwen4':800,'qwen38':652}.get(model,limit)
            if variant.startswith('rd-'):limit=1100 if os.getenv('RF_SHORT_LEDGER')=='1' else 800
            if model=='qwen4' and variant in ('fixed115','packed115','tile32','width7'):
                limit=min(limit,1100)
            if match_idle is not None:limit=min(limit,match_idle+128)
            strict_idle=os.getenv('RF_STRICT_IDLE05')=='1'
            if strict_idle and match_idle is None:limit=min(limit,700)
            if strict_idle and match_idle is not None:limit=min(limit,match_idle+60)
            row['admission_limit_mib']=limit
            while (sample:=p.used())>limit or (strict_idle and match_idle is not None and sample<match_idle-60):
                row['last_blocked_mib']=round(sample,2)
                if time.monotonic()>deadline:raise RuntimeError('Idle VRAM admission timeout')
                time.sleep(.25)
            p.start(key)
            if strict_idle and match_idle is not None and abs(row['idle']-match_idle)>64:
                raise RuntimeError('Idle VRAM changed during admission')
            if os.getenv('RF_MATCH_IDLE05')=='1' and match_idle is None:
                match_idle=row['idle']
            if model=='cascade' or variant.startswith(('val-','k384-','r691-')):
                with f.connect(p.port,'GET','/props',headers=p.headers) as resp:
                    actual=json.load(resp)['default_generation_settings']['n_ctx']
                    if actual!=32768:raise ValueError('Unexpected context '+str(actual))
            row['warm']=ask('Say hello.',96)
            if replication:
                from muse_code05 import run
                done.set()
                series=os.getenv('RF_LRU_SERIES05')=='1'
                run(row,timed_reply if series else ask,folder,series)
                if p.reason:raise RuntimeError(p.reason)
                continue
            if variant.startswith('cpu-'):
                from cpu_expert05 import SO,SOURCE
                expected=(PROFILES/'C/cpu-prefetch05' if variant in ('cpu-prefetch','cpu-both') else SOURCE)/SO
                maps=Path(f'/proc/{p.proc.pid}/maps').read_text().splitlines()
                if not any(line.endswith(' '+str(expected.resolve())) for line in maps):raise RuntimeError('Wrong native CPU extension')
                row['loaded_expert']=variant
            if os.environ.get('RF_TEXT_CHECKS')=='1':
                from q4_quality import cases,score
                from itertools import islice
                row['quality']={}
                for name,text,expected in islice(cases(),6 if variant.endswith('-vision') else 5):
                    result=ask(text,2048 if name!='ledger' else 1024,True)
                    result['exact']=result['finish']=='stop' and score(name,result['answer'],expected) and (name!='ledger' or result['prompt']>=28000)
                    row['quality'][name]=result
                    print(name,result['prompt'],result['exact'],result['finish'],repr(result['answer'][:100]),flush=True)
                continue
            if os.getenv('RF_LRU05')=='1':
                prompt='Write a complete Python module that implements an LRU cache, a rate limiter and a retry decorator, with docstrings and unit tests.'
                row['workload']='serve_soak.code.0'
            if os.getenv('RF_WARM_CODING')=='1':
                if os.getenv('RF_SECOND_WARMUP')=='1':
                    row['initial_coding']=ask(prompt,1024)
                    if row['initial_coding']['tokens']!=1024:raise ValueError('Incomplete initial warm-up')
                row['warm_coding']=ask(prompt,1024)
                if row['warm_coding']['tokens']!=1024:raise ValueError('Incomplete coding warm-up')
                if os.getenv('RF_SHAPES05')=='1':
                    row['shape_warmups']=[ask(prompt+f' Name the world Lunar{i}.',1024) for i in (3,23)]
                    if any(x['tokens']!=1024 for x in row['shape_warmups']):raise ValueError('Incomplete shape warm-up')
                if os.getenv('RF_GRAPH_WARM05')=='1':
                    row['graph_warmups']=[ask(prompt+f' Name the world Lunar{i}.',1024) for i in range(12)]
                    if any(x['tokens']!=1024 for x in row['graph_warmups']):raise ValueError('Incomplete graph warm-up')
            if variant.startswith('kv-') or (variant.startswith('tempest-') and os.getenv('RF_DISK_LEDGER')=='1'):
                from q4_quality import cases,score
                name,text,expected=list(cases())[-2]
                t=time.monotonic();answer=ask(text,1024,True)
                answer.update(seconds=round(time.monotonic()-t,3),exact=score(name,answer['answer'],expected) and answer['prompt']>=28000 and answer['finish']=='stop')
                row['quality']={name:answer};print(name,answer,flush=True)
                continue
            if variant in ('312-vision','312-direct','312-ledger'):
                from q4_quality import cases,score
                tests=list(cases());row['quality']={}
                for name,text,expected in (tests[-2:-1] if variant=='312-ledger' else [tests[-1],*tests[:-1]]):
                    result=ask(text,768,True)
                    result['exact']=score(name,result['answer'],expected)
                    row['quality'][name]=result
                    print(name,result['prompt'],result['exact'],flush=True)
                if not all(x['exact'] for x in row['quality'].values()):raise ValueError('Check non-exact replies')
                continue
            done.set()
            if variant.startswith('fast-traffic-'):
                from q38_traffic05 import snapshot,delta
                counter_path=f.ROOT/'logs/qwen38-engine.log'
                previous=snapshot(counter_path,variant)
                row['traffic']=[]
            start=time.monotonic()
            duration=int(os.environ.get('RF_SOAK','0'))
            if not 0<=duration<=360:raise ValueError('Invalid sustained duration')
            minimum=int(os.getenv('RF_MIN_REPLIES','3' if os.getenv('RF_RECHECK')=='1' else '2'))
            if not 2<=minimum<=36:raise ValueError('Invalid reply count')
            reverse=os.getenv('RF_REVERSE05')=='1'
            if reverse:
                if not duration or model!='glimmer':raise ValueError('Expected changing Muse requests')
                row['order']='reverse'
            while len(row['runs'])<minimum or time.monotonic()-start<duration:
                i=len(row['runs'])
                if os.getenv('RF_ROUTE_SEED05') and model=='compact':
                    row['world_offset']=5
                    i+=5
                if reverse and i<minimum:i=minimum-1-i
                row['runs'].append(timed_reply(prompt if not duration else prompt+f' Name the world Ember{i}.'))
                if variant.startswith('fast-traffic-'):
                    current=snapshot(counter_path,variant)
                    row['traffic'].append(delta(previous,current))
                    previous=current
            row['duration']=time.monotonic()-start
            if variant:row['check']=ask('What is 14 times 8? Reply with just the number.',768)
            if variant.startswith('rd-'):
                from q4_quality import cases,score
                name,text,expected=next(case for case in cases() if case[0]=='ledger')
                minimum=28000
                if os.getenv('RF_SHORT_LEDGER')=='1':
                    text=text.replace(' ordinary'*9700,' ordinary'*1350)
                    minimum=4000
                started=time.monotonic()
                result=ask(text,1024,True)
                result.update(seconds=round(time.monotonic()-started,3),exact=score(name,result['answer'],expected) and result['prompt']>=minimum and result['finish']=='stop')
                row['quality']={name:result}
                print(name,result['prompt'],result['seconds'],result['exact'],flush=True)
            for m in ['decode','wall']:
                if all(r[m] for r in row['runs']):row[m]=round(statistics.harmonic_mean(r[m] for r in row['runs']),2)
        except Exception as e:row['error']=p.reason or str(e)
        finally:
            signal.alarm(0);done.clear();p.stop()
            if variant.startswith('tempest-') and (folder/'kv-scratch').is_dir():
                import shutil
                shutil.rmtree(folder/'kv-scratch')
            (folder/'report.json').write_text(json.dumps(row,indent=2))
            print(model,k,variant,row.get('decode'),row.get('wall'),row['peak'],[(r['prompt'],r['tokens']) for r in row['runs']],row.get('error',''),row.get('check',{}).get('answer',''),flush=True)
        if p.reason or row['peak']>15850 or 'Board guard' in row.get('error',''):
            sys.exit('Board guard stopped the batch')
        if row.get('error'):sys.exit(row['error'])
