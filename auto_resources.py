"""Control Center: one guarded, context-preserving choice per cold launch."""
from pathlib import Path
import desktop_policy as policy
from gpu_devices import primary

# Conservative host admission budgets (GiB), excluding a separate OS reserve.
RAM = dict(qwen4=16, inkling=16, gemma=16, bolt=16, qwen38=48, compact=40, glimmer=20)
# Idle board ceilings for the tested desktop placements, in MiB.
IDLE = dict(qwen4=2000, inkling=1800, gemma=1800, bolt=2000, qwen38=1400, compact=2000, glimmer=1200)

def snapshot():
    gpu = primary()
    if gpu.name != '0000:0d:00.0':
        raise ValueError('No approved desktop GPU at 0d:00.0')
    fields = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    def mib(name):
        return int((gpu / ('mem_info_vram_' + name)).read_text()) / 1048576
    return dict(total=mib('total'), used=mib('used'), ram=int(fields['MemAvailable'].split()[0]) // 1024)

def choose(model, ctx, resources, table):
    if ctx not in [policy.capacity(model,k) for k in policy.WINDOWS]:
        raise ValueError('Unsupported context for this engine')
    total, used, ram = (resources[k] for k in ('total','used','ram'))
    if not (16000 <= total <= 16384 and 0 < used <= IDLE[model]):
        raise ValueError(f'Check GPU or free VRAM. Idle limit: {IDLE[model]:,} MiB.')
    required = RAM[model]*1024 + 2048
    if ram < required:
        raise ValueError(f'Free RAM needed: {required//1024} GiB including OS reserve.')
    tight = ram < required + 4096
    variant = 'desktop' if tight else policy.select(table, model, ctx, used)
    reserve = 3072 if used > 1100 and not tight else 2304
    layers = 30 if used > 1250 and not tight else 24
    # Avoid moving extra weights into RAM under simultaneous pressure.
    if tight and used > 1250 and model in ('qwen4','gemma','bolt'):
        raise ValueError('Free GPU memory or RAM before offloading more layers.')
    description = dict(qwen4=f'DFlash2-6 · {reserve} MiB reserve',
                       gemma=f'Q8 KV · {reserve} MiB reserve', bolt=f'LiLiCorr-4 · {layers} CPU layers',
                       qwen38='MTP-3 · 2,304 MiB reserve', inkling='DSpark-6 · lean KV',
                       glimmer='DFlash2-15 · Q4 KV', compact='Q4 KV · host experts')[model]
    return dict(variant=variant, reserve=reserve, layers=layers,
                label=description if variant=='desktop' else 'Calibrated · '+variant)

def apply(choice, model, args, opts, greedy):
    if choice['variant'] != 'desktop':
        policy.apply(choice['variant'],model,args,opts,greedy)
    elif model in ('qwen4','gemma'):
        opts['STQ_RESERVE' if model=='qwen4' else 'GEMMA_RESERVE']=str(choice['reserve'])
    elif model=='bolt':
        args[args.index('--n-cpu-moe')+1]=str(choice['layers'])
