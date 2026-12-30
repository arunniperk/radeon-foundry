"""Control Center: one guarded, context-preserving choice per cold launch."""
from pathlib import Path
import math
import os
import desktop_policy as policy
from gpu_devices import primary

# Conservative host admission budgets (GiB), excluding a separate OS reserve.
RAM = dict(qwen4=16, inkling=16, gemma=16, bolt=16, cascade=20, qwen38=48, compact=40, glimmer=20)
# Idle board ceilings for the tested desktop placements, in MiB.
IDLE = dict(qwen4=2000, inkling=1800, gemma=1800, bolt=2000, cascade=2000, qwen38=1400, compact=2000, glimmer=1200)

def snapshot():
    gpu = primary()
    if gpu.name != '0000:0d:00.0':
        raise ValueError('No approved desktop GPU at 0d:00.0')
    fields = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    def mib(name):
        return int((gpu / ('mem_info_vram_' + name)).read_text()) / 1048576
    return dict(total=mib('total'), used=mib('used'), ram=int(fields['MemAvailable'].split()[0]) // 1024)

def budget(model, ctx, resources, mount=None):
    """Cold-start limits. No extrapolation of a measured KV footprint to a new model."""
    if model not in RAM or type(ctx) is not int:
        raise ValueError('Unknown profile or invalid capacity')
    if ctx not in [policy.capacity(model,k) for k in policy.WINDOWS]:
        raise ValueError('Unsupported context for this engine')
    total, used, ram = (resources.get(k) for k in ('total','used','ram'))
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (total,used,ram)):
        raise ValueError('Missing or invalid memory measurements')
    if not (16000 <= total <= 16384 and 0 < used <= IDLE[model]):
        raise ValueError(f'Check GPU or free VRAM. Idle limit: {IDLE[model]:,} MiB.')
    required = RAM[model]*1024 + 2048
    if ram < required:
        raise ValueError(f'Free RAM needed: {required//1024} GiB including OS reserve.')
    out = dict(context=ctx, host_min_mib=required, host_spare_mib=int(ram-required),
               board_room_mib=math.floor(policy.LIMIT-used), board_limit_mib=policy.LIMIT,
               storage='primary', disk_kv=False, tight=ram < required + 4096)
    # Only the Caldera wrapper checks this staged replica against the model digest.
    if model=='qwen4' and mount:
        location=Path(mount)
        if location.is_absolute() and location != Path('/') and location.is_mount() and location.resolve()==location:
            out.update(storage='staged',mount=str(location))
        else:
            out['storage']='primary-fallback'
    return out

def choose(model, ctx, resources, table):
    allocation=budget(model,ctx,resources,os.environ.get('RF_CORE_NVME'))
    used=resources['used']
    tight=allocation['tight']
    variant = 'desktop' if tight else policy.select(table, model, ctx, used)
    if model=='cascade':
        return dict(variant='desktop',reserve=1536,label='IQ4_XS · Q8 KV · HIP + host experts',budget=allocation)
    reserve = 3072 if used > 1100 and not tight else 1536 if used <= 800 and ctx==32768 else 2304
    layers = 30 if used > 1250 and not tight else 24
    # Avoid moving extra weights into RAM under simultaneous pressure.
    if tight and used > 1250 and model in ('qwen4','gemma','bolt'):
        raise ValueError('Free GPU memory or RAM before offloading more layers.')
    description = dict(qwen4=f'DFlash2-6 · {reserve} MiB reserve',
                       gemma=f'Q8 KV · {reserve} MiB reserve', bolt=f'LiLiCorr-4 · {layers} CPU layers',
                       qwen38='MTP-3 · 2,304 MiB reserve', inkling='DSpark-6 · lean KV',
                       glimmer='DFlash2-15 · Q4 KV', compact='Q4 KV · host experts')[model]
    return dict(variant=variant, reserve=reserve, layers=layers,budget=allocation,
                label=description if variant=='desktop' else 'Calibrated · '+variant)

def apply(choice, model, args, opts, greedy):
    if model=='qwen4' and choice.get('budget',{}).get('storage')=='staged':
        opts.update(STQ_OFFLOAD=choice['budget']['mount'],STQ_FALLBACK='1')
    if choice['variant'] != 'desktop':
        policy.apply(choice['variant'],model,args,opts,greedy)
    elif model in ('qwen4','gemma'):
        opts['STQ_RESERVE' if model=='qwen4' else 'GEMMA_RESERVE']=str(choice['reserve'])
    elif model=='bolt':
        args[args.index('--n-cpu-moe')+1]=str(choice['layers'])
