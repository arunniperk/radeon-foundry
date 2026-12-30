"""Isolated K384 trials; no change to the installed Mistral route."""
from pathlib import Path

TARGET='NemoChonk-Diet-95B-A7B-K384.gguf'
PROJECTOR='mmproj-NemoChonk-Nano-95B-A7B-Preview-BF16.gguf'
SERVERS={'stock':'build/rf-release-test/build/nemo-hip/bin/llama-server',
         'r691':'Profiles/C/r691/hip/bin/llama-server',
         'r691first':'Profiles/C/r691/hip/bin/llama-server'}

def command(key,variant):
    name,backend,cpu,kv=variant.split('-')
    if name!='k384' or cpu not in ('21','23','25') or kv not in ('q4','q8','vision'):
        raise ValueError(variant)
    root=Path(__file__).resolve().parents[3]
    folder=Path.home()/'Models/Mistral-5-Nano-95B/NemoChonk-Diet-K384'
    args=[str(root/SERVERS[backend]),'-m',str(folder/TARGET),'--alias',key,
          '--host','127.0.0.1','--port','8081','-np','1','-c','32768','-t','7',
          '-ngl','all','--n-cpu-moe',cpu,'--fit-target','1536','--jinja',
          '-b','512','-ub','128','-fa','on','-ctk','q8_0','-ctv','q8_0' if kv=='q8' else 'q4_0']
    if backend.startswith('r691'):
        # This model has no mixed KV path in r691. Avoid its automatic arena
        # consuming the memory freed by moving additional layers to the CPU.
        args[-1]='q4_0' if kv=='q4' else 'q8_0'
        args[args.index('-ctk')+1]=args[-1]
        args+=['--moe-cache-mib','0']
    if kv=='vision':args+=['--mmproj',str(folder/PROJECTOR),'--no-mmproj-offload']
    return args


def flash_command(key, variant, home=None):
    if variant not in ('r691-plain','r691-mtp'):
        raise ValueError(variant)
    folder=(home or Path.home())/'Models/Qwen3.8-Flash-Next-122B'
    target,=(folder/'IQ2_XS').glob('*00001-of-00002.gguf')
    server=Path(__file__).resolve().parents[3]/SERVERS['r691']
    args=[str(server),'-m',str(target),'--alias',key,'--host','127.0.0.1','--port','8081',
          '-np','1','-c','32768','-t','7','--fit-target','1536','--jinja',
          '-b','512','-ub','128','-fa','on','-ctk','q8_0','-ctv','q8_0',
          '--cpu-moe','--limit-host-experts','26','--moe-cache-mib','6144']
    if variant=='r691-mtp':
        args+=['-md',str(folder/'mtp/mtp-q2_0.gguf'),'--spec-type','draft-mtp',
               '--spec-draft-n-max','4','--spec-draft-ngl','all','--spec-draft-p-min','0.4']
    return args
