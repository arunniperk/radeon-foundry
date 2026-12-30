"""Preview 32K desktop ABBA trials. --run NEW_DIRECTORY opts into GPU work."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import shlex
from statistics import harmonic_mean
import subprocess
import sys

from desktop_policy import IDLE, EXPERIMENTAL
from final_screen import verify
from runtime115 import Guard

WORKER = Path(__file__).resolve().with_name('final_workstation.py')
CANDIDATES = dict(qwen4='packed115', inkling='p65', qwen38='4-1536-0.5',
                  compact='0-352-stock', glimmer='13-tuned', cascade='val-capped',
                  gemma='1536')


def order(model):
    b = CANDIDATES[model]
    return ('desktop', b, b, 'desktop')


def settings_ok(model, variant, row):
    opts, args = row['options'], row['command']
    if variant.startswith('tempest-'):
        from tempest05 import verified
        return verified(model,variant,row)
    if model=='qwen4' and variant=='packed':
        return args==['./run.sh','qwen4'] and bool(opts.get('RF_HOT')) and not opts.get('RF_SAVED_KERNEL') and dict(
            WIDTH='8',DRAFTER='dflash2',STQ_CTX='32768',STQ_EVERY='1',STQ_DECAY='0.85',
            STQ_RESERVE='1536',STQ_KV='nvfp4',STQ_PLE='direct').items()<=opts.items()
    if (model=='compact' and variant.startswith('k384-')) or (model=='qwen38' and variant.startswith('r691-')):
        from diet05 import command, flash_command
        expected={}
        if 'r691' in variant:
            expected['MOE_EXPERT_CACHE_RESERVE_MIB']='1536'
            if model=='compact':expected['MOE_EXPERT_CACHE_MIB']='0'
            if '-r691first-' in variant:expected['LLAMA_HOST_EXPERTS_FROM_END']='0'
        try:
            build=command if model=='compact' else flash_command
            return opts==expected and args==build(args[args.index('--alias')+1],variant)
        except (ValueError,KeyError,IndexError):
            return False
    desktop = variant == 'desktop'
    if model=='qwen38' and variant.startswith('fast-traffic-'):
        from q38_traffic05 import MODES,baseline
        return (variant in MODES and row.get('idle',10000)<=652 and args[1:]==['-c'] and row.get('reserve_mib')==1536
                and {k:v for k,v in opts.items() if k.startswith(('STRATA_','QWEN38_'))}==baseline('fast-control')
                and len(row.get('traffic',[]))==len(row['runs'])>0)
    if model=='qwen38' and variant.startswith('fast-'):
        from q38_fast05 import MODES,options
        return (variant in MODES and row.get('idle',10000)<=652 and args[-2:]==['32','4'] and
                {k:v for k,v in opts.items() if k.startswith(('STRATA_','QWEN38_'))}==options(variant))
    if model=='qwen38' and variant.startswith('iq-'):
        from muse100 import iq_options
        expected=iq_options(variant)
        return args[-2:]==['32','4'] and expected.items()<=opts.items() and not any(
            k.startswith(('STRATA_IQ','STRATA_MTP')) and k not in expected for k in opts)
    if model=='qwen38' and variant.startswith('draft-'):
        arms={'draft-fuse':'STRATA_MTP_FUSE_HEAD_GR','draft-stream':'STRATA_MTP_SIDE_STREAM',
              'draft-cost':'STRATA_SPEC_COST','draft-tier':'STRATA_MTP_2TIER_VOCAB'}
        return (variant in arms and args[-2:]==['32','4'] and opts.get('QWEN38_RESERVE')=='1536'
                and opts.get('QWEN38_PMIN')=='0.4' and opts.get(arms[variant])=='1'
                and sum(opts.get(k)=='1' for k in arms.values())==1)
    if model=='compact' and variant in ('cpu-control','cpu-prefetch','cpu-packed','cpu-both','cpu-h0','cpu-h4','cpu-h8','cpu-p360','cpu-p352'):
        split=variant[-3:] if variant in ('cpu-p360','cpu-p352') else '368'
        packed=variant in ('cpu-packed','cpu-both','cpu-p360','cpu-p352')
        suffix=variant[5:] if variant.startswith('cpu-h') else None
        return (dict(RF_CPU_EXPERT05='control' if suffix else 'packed' if split!='368' else variant[4:],EXL3_MOE_CPU_TIER='avx2',EXL3_MOE_CPU_THREADS='7',RF_EXL_PROFILE='compact',
                     RF_EXL_SPLIT=split,RF_EXL_SWAP='0',RF_EXL_BALANCE='1',RF_EXL_FULL32='1',RF_EXL_SLOTS='1',
                     COMPACT_EXL_SPEC='32:1:1024:stock:q4').items()<=opts.items()
                and opts.get('RF_SUFFIX05')==suffix and opts.get('EXL3_MOE_CPU_FRACTIONAL_SWIZZLE','0')==str(int(packed))
                and row.get('loaded_expert')==variant and args[-2:]==['--serve','32:1:1024:stock:q4'])
    if model=='compact' and variant in ('place-control','place-balanced'):
        return (dict(RF_MISTRAL_FAST05=str(int(variant=='place-balanced')),RF_EXL_PROFILE='compact',
                     RF_EXL_SPLIT='368',RF_EXL_SWAP='0',RF_EXL_BALANCE='1',RF_EXL_FULL32='1',RF_EXL_SLOTS='1',
                     COMPACT_EXL_SPEC='32:1:1024:stock:q4').items()<=opts.items()
                and not opts.get('EXL3_MOE_CPU_SPLIT_STATS') and args[-2:]==['--serve','32:1:1024:stock:q4'])
    if model=='compact' and variant.startswith('rank-'):
        _,mode,split=variant.split('-')
        seeded=mode!='control'
        return (row.get('world_offset')==5 and mode in ('control','uniform','balanced') and bool(opts.get('EXL3_MOE_CPU_SPLIT_STATS'))==seeded
                and (not seeded or row.get('seed_sha256')=='cb67408b13067b4609b1c9763493f958869881097b9ded2f30881656008bdab9')
                and opts.get('RF_EXL_BALANCE')==('0' if mode=='uniform' else '1') and opts.get('RF_EXL_SWAP')=='0'
                and opts.get('RF_EXL_SPLIT')==split and opts.get('COMPACT_EXL_SPEC')=='32:1:1024:stock:q4'
                and opts.get('RF_EXL_FULL32')=='1')
    if model=='compact' and variant.startswith('dma-'):
        budget=variant.split('-')[1]
        return (budget in ('0','1','3','6') and dict(RF_EXL_PROFILE='compact',RF_PIN05='1',RF_EXL_FULL32='1',
                RF_EXL_SWAP=str(int(budget!='0')),RF_EXL_SPLIT='368',EXL3_MOE_CPU_PROMOTE_BUDGET=budget,
                EXL3_MOE_CPU_PROMOTE='2',EXL3_MOE_PINNED_ARENA='1').items()<=opts.items()
                and args[-2:]==['--serve','32:1:1024:stock:q4'])
    if model=='compact' and variant.startswith('sweep-'):
        _,depth,budget=variant.split('-')
        return (dict(RF_EXL_PROFILE='compact',RF_SIENNA_MOE05='1',RF_EXL_SWAP='1',RF_EXL_SPLIT='368',
                     EXL3_MOE_CPU_PROMOTE='0',EXL3_MOE_CPU_SWAP_INTERVAL='128',EXL3_MOE_CPU_SWAP_MAX='8',
                     RF_SIENNA_SWEEP_MS=budget,RF_EXL_FULL32='1').items()<=opts.items()
                and args[-2:]==['--serve',f'32:{depth}:1024:stock:q4'])
    if model=='compact' and variant.startswith('workers-'):
        _,threads,split=variant.split('-')
        return (opts.get('EXL3_MOE_CPU_THREADS')==threads and opts.get('RF_EXL_SPLIT')==split
                and opts.get('RF_EXL_FULL32')=='1' and opts.get('COMPACT_EXL_SPEC')=='32:1:1024:stock:q4')
    if model=='glimmer' and variant.startswith('window-'):
        return (opts.get('RF_WINDOW05')==variant.split('-')[1] and opts.get('RF_EXL_FULL32')=='1'
                and opts.get('EXL3_DEC_SPLIT_MULT')=='2' and opts.get('RF_HEAD05')=='0'
                and args[-2:]==['--serve','32:15:1024:dynamic:q4'])
    if model=='glimmer' and variant=='wait-2':
        return (opts.get('RF_WAIT05')=='1' and opts.get('RF_EXL_FULL32')=='1' and opts.get('RF_HEAD05')=='0'
                and opts.get('EXL3_DEC_SPLIT_MULT')=='2' and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith(('phase-','fold-')):
        from phase_split05 import MODES
        mode=variant.partition('-')[2]
        return (mode in MODES and opts.get('RF_PHASE05')==mode and opts.get('RF_HEAD05')=='0'
                and opts.get('RF_REDUCE05')==('1' if variant.startswith('fold-') else None)
                and opts.get('RF_EXL_FULL32')=='1' and opts.get('RF_TILE05')=='4-32-1'
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant in ('block-2','block-4','block-2-wide'):
        return (opts.get('RF_BLOCK05')=='1' and opts.get('RF_HEAD05')=='0' and opts.get('RF_EXL_FULL32')=='1'
                and opts.get('EXL3_DEC_SPLIT_MULT')==variant.split('-')[1]
                and opts.get('RF_TILE05')==('4-32-1' if variant.endswith('-wide') else None)
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant in ('fuse-control','fuse-interior'):
        return (dict(RF_MUSE_FUSE05=str(int(variant=='fuse-interior')),RF_TILE05='4-32-1',RF_EXL_FULL32='1',
                     EXL3_DEC_SPLIT_MULT='2',RF_HEAD05='0').items()<=opts.items() and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant in ('cb-host','cb-device'):
        return (opts.get('RF_CB05')==variant[3:] and opts.get('RF_EXL_FULL32')=='1'
                and opts.get('RF_HEAD05')=='0' and opts.get('EXL3_DEC_SPLIT_MULT')=='2'
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith('gemv-'):
        mode=variant[5:]
        from muse100 import gemv_options
        try:expected=gemv_options(mode)
        except ValueError:return False
        return ({k:v for k,v in opts.items() if k.startswith('EXL3_GEMV')}==expected and opts.get('RF_HEAD05')=='0'
                and opts.get('RF_EXL_FULL32')=='1' and opts.get('EXL3_DEC_SPLIT_MULT')=='2'
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith('mix-'):
        mode=variant[4:]
        tune='dynamic' if mode=='adaptive' else 'tuned'
        return (mode in ('8','32','adaptive','fixed') and opts.get('RF_TILE05')=='4-32-1'
                and opts.get('RF_HEAD05')=='0' and opts.get('RF_EXL_FULL32')=='1' and opts.get('EXL3_DEC_SPLIT_MULT')=='2'
                and opts.get('RF_WINDOW05')==('1.0' if mode=='adaptive' else None)
                and opts.get('RF_SELECTOR05')==(mode if mode in ('8','32') else None)
                and args[-2:]==['--serve',f'32:15:1024:{tune}:q4'])
    if model=='glimmer' and variant.startswith('transition-'):
        from transition05 import STRENGTHS
        value=variant.partition('-')[2]
        return (value in STRENGTHS and opts.get('RF_TRANSITION05')==value and opts.get('RF_SELECTOR05')=='16'
                and opts.get('RF_HEAD05')=='0' and opts.get('RF_EXL_FULL32')=='1' and opts.get('EXL3_DEC_SPLIT_MULT')=='2'
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith('select-'):
        _,width,mult=variant.split('-')
        return (opts.get('RF_SELECTOR05')==width and opts.get('RF_HEAD05')=='0'
                and opts.get('RF_EXL_FULL32')=='1' and opts.get('EXL3_DEC_SPLIT_MULT')==mult
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith('tile-'):
        return (opts.get('RF_TILE05')==variant[5:] and opts.get('RF_HEAD05')=='0'
                and opts.get('RF_EXL_FULL32')=='1' and opts.get('EXL3_DEC_SPLIT_MULT')=='2'
                and args[-2:]==['--serve','32:15:1024:tuned:q4'])
    if model=='glimmer' and variant.startswith('split-'):
        _,mult,kv,depth=variant.split('-')
        spec=f'32:{depth}:1024:tuned:{kv}'
        return (opts.get('RF_HEAD05')=='0' and opts.get('RF_EXL_FULL32')=='1'
                and opts.get('EXL3_DEC_SPLIT_MULT')==mult and opts.get('GLIMMER_SPEC')==spec
                and args[-2:]==['--serve',spec])
    if model=='glimmer' and variant in ('head0','head8192','head16384'):
        return (opts.get('RF_HEAD05')==variant[4:] and opts.get('RF_EXL_FULL32')=='1'
                and opts.get('GLIMMER_SPEC')=='32:15:1024:tuned:q4'
                and args[-2:]==['--serve',opts['GLIMMER_SPEC']])
    if variant=='fallback05':
        return (model=='qwen38' and row.get('profile')=='fallback05' and args[-2:]==['32','3'] and
                dict(QWEN38_PMIN='0.5',QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096',
                     QWEN38_RESERVE='2304').items()<=opts.items())
    if variant=='restored05':
        if model=='qwen4':
            return (row.get('idle',10000)<=800 and row.get('profile','').startswith('Profile A') and
                    not opts.get('RF_SAVED_KERNEL') and bool(opts.get('RF_HOT')) and
                    dict(STQ_CTX='32768',WIDTH='8',STQ_KV='nvfp4',STQ_PLE='direct',
                         STQ_EVERY='1',STQ_DECAY='0.85',STQ_RESERVE='1536',DRAFTER='dflash2').items()<=opts.items())
        if model=='qwen38':
            return (row.get('idle',10000)<=652 and row.get('profile','').startswith('Profile A') and
                    args[-2:]==['32','4'] and dict(QWEN38_PMIN='0.5',QWEN38_CHUNK='4096',
                        QWEN38_CHECKPOINT='4096',QWEN38_RESERVE='1536').items()<=opts.items())
        return model=='glimmer' and opts.get('GLIMMER_SPEC')=='32:15:1024:tuned:q4'
    if model in ('compact', 'glimmer', 'qwen38', 'inkling'):
        return verify(model, variant, row) == 'verified'
    if model == 'qwen4':
        expected = dict(STQ_CTX='32768', STQ_KV='nvfp4', STQ_PLE='direct')
        if desktop:
            expected.update(WIDTH='6', STQ_RESERVE='2304')
        else:
            expected.update(WIDTH='8', STQ_RESERVE='1536', RF_SCALE='115', RF_SAVED_KERNEL='draft115')
    elif model == 'gemma':
        expected = dict(GEMMA_CTX='32768', GEMMA_KV='q8_0')
        if desktop:
            expected.update(GEMMA_ENGINE='boosts', GEMMA_MTP='0', GEMMA_RESERVE='2304', UBATCH='128')
        else:
            expected.update(GEMMA_ENGINE='boosts-adaptive', GEMMA_MTP='4', GEMMA_RESERVE='1536', UBATCH='256')
    elif model == 'cascade':
        def flag(key, value):
            return args.count(key) == 1 and args[args.index(key)+1:args.index(key)+2] == [value]
        if not (flag('-c', '32768') and flag('--fit-target', '1536')):
            return False
        if desktop:
            return args[0] == 'build/nemo-hip/bin/llama-server' and flag('--n-cpu-moe', '16')
        if not (args[0] == 'hip/bin/llama-server' and flag('--spec-type', 'draft-dflash')
                and flag('--spec-draft-n-max', '7') and flag('--moe-tail-skip', '0')):
            return False
        expected = dict(LLAMA_DFLASH_WEIGHT_Q4='1', LLAMA_DFLASH_HEAD_Q4='1', GGML_CUDA_MOE_CACHE_BUDGET_MB='9728')
    else:
        return False
    return expected.items() <= opts.items()


def validate(model, variant, row):
    if (row.get('error') or (row['model'], row['variant'], row['k'], row['ctx']) !=
            (model, variant, 32, 32768) or not settings_ok(model, variant, row)):
        raise ValueError('Unexpected launch or settings')
    rt = row['runtime']
    Guard().sample(rt['peak_used_mib'], rt['min_available_ram_mib'],
                   rt['peak_junction_c'], rt['peak_memory_c'])
    limit = 1100 if model in ('cascade', 'qwen4') else IDLE[model]
    if (rt['stop_reason'] is not None or type(rt['samples']) is not int or rt['samples'] <= 0
            or row['peak'] != round(rt['peak_used_mib'], 3)
            or row['hot'] != max(rt['peak_junction_c'], rt['peak_memory_c'])
            or not 0 < row['idle'] <= limit or row['idle'] >= row['peak']):
        raise ValueError('Unsafe or incomplete telemetry')
    runs = row['runs']
    prompt = row['warm_coding']['prompt']
    if (len(runs) != 2 or row['warm_coding']['tokens'] != 1024 or not 0 < prompt <= 31744
            or any(r['tokens'] != 1024 or r['prompt'] != prompt or not 0 < r['decode'] < math.inf
                   for r in runs) or row['check']['finish'] != 'stop'
            or row['check']['answer'].strip() not in ('112', '112.')):
        raise ValueError('Incomplete workload or failed arithmetic')
    return dict(variant=variant, prompt=prompt, idle=row['idle'], peak=row['peak'],
                hot=row['hot'], rates=[r['decode'] for r in runs],
                steady_growth=row.get('steady',rt).get('sustained_growth',False))


def compare(model, launches):
    if (tuple(r['variant'] for r in launches) != order(model)
            or len({r['prompt'] for r in launches}) != 1):
        raise ValueError('Expected matched ABBA launches')
    a, b, c, d = (harmonic_mean(r['rates']) for r in launches)
    idle = [r['idle'] for r in launches]
    matched = max(idle) - min(idle) <= 128
    ratios = (b/a, c/d)
    drift = (max(a,d)/min(a,d)-1)*100
    growth = any(r.get('steady_growth') for r in launches)
    base = EXPERIMENTAL.get(model)
    rate = harmonic_mean([b, c])
    return dict(model=model, candidate=CANDIDATES[model], baseline_v03_tps=base,
                candidate_tps=rate, vs_v03_pct=100*(rate/base-1) if base else None,
                paired_control_tps=harmonic_mean([a, d]), paired_changes_pct=[100*(r-1) for r in ratios],
                 matched_idle=matched, identical_settings=False,
                 control_drift_pct=drift, growth_warning=growth,
                 meets_v03=min(b,c)>=base if base is not None else None,
                 repeatable=matched and drift <= 5 and not growth and min(ratios) > 1.02, launches=launches)


def command(model, variant):
    return [sys.executable, '-B', str(WORKER), f'{model}:32@{variant}']


def replay(model, output):
    launches = []
    for i, variant in enumerate(order(model)):
        folder = output / f'{model}-{i}'
        folder.mkdir(mode=0o700)
        # RF_RECHECK would also rewrite the desktop reserve. Keep the fast two-reply default.
        env = dict(os.environ, RF_DEV_OUTPUT=str(folder), RF_WARM_CODING='1',
                   RF_RECHECK='0', RF_TEXT_CHECKS='0', RF_SOAK='0')
        env.pop('RF_STAGED_TABLE', None)
        subprocess.run(command(model, variant), env=env, check=True)
        report, = folder.glob('ctx-*/*/report.json')
        launches.append(validate(model, variant, json.loads(report.read_text())))
    return compare(model, launches)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('models', nargs='+', choices=CANDIDATES)
    parser.add_argument('--run', type=Path, metavar='NEW_DIRECTORY')
    args = parser.parse_args()
    if len(set(args.models)) != len(args.models):
        parser.error('Specify each model once')
    if not args.run:
        for model in args.models:
            for variant in order(model):
                print('Preview:', shlex.join(command(model, variant)))
        return
    # Serialize entire batches; the worker separately takes the desktop GPU lock per launch.
    with WORKER.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        output = args.run.resolve()
        output.mkdir(mode=0o700)
        for model in args.models:
            result = json.dumps(replay(model, output), indent=2, allow_nan=False)
            (output / f'{model}.json').write_text(result + '\n')
            print(result, flush=True)


if __name__ == '__main__':
    main()
