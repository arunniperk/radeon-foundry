"""Bounded reference profiles, separate from the fixed HIP leaderboard protocol."""
import os
import re
import subprocess

import fetch
import gpu_devices
from board_watch import MIB
from reference import SERVER

LAYERS = {'smol':31, 'qwen05':25, 'qwen17':29}
WORKING = {'smol':384, 'qwen05':832, 'qwen17':1850}


def profiles(card, model='auto', shared=False, mobile=False, ram=None):
    if not card['vram_bytes'] or not card['free_vram_bytes']:
        raise ValueError('Need valid VRAM readings')
    reserve = max(512, card['vram_bytes']/MIB*.06)
    free = int(card['free_vram_bytes']/MIB - reserve)
    if shared or mobile:
        if not ram or ram < 3072:
            raise ValueError('Need 3 GiB available host memory for shared/mobile testing')
        free = min(free, ram//4, 1600 if shared else 3000)
    if free < 256:
        raise ValueError('Too little GPU memory after desktop reserve')
    if model == 'auto':
        model = 'qwen17' if free >= 2560 else 'qwen05' if free >= 1152 else 'smol'
    context = 4096 if free >= WORKING[model]+256 and not shared else 2048
    layers = min(LAYERS[model], int(LAYERS[model]*(free-128)/WORKING[model]))
    if layers < 1 or (layers < LAYERS[model] and (not ram or ram < 3072)):
        raise ValueError('Insufficient available memory for partial offload')
    batch = 2048 if free >= 3072 and not mobile else 512 if free >= 1024 else 256
    ub = min(batch, 128 if mobile or shared else 512)
    base = dict(model=model, context=context, batch=batch, ubatch=ub, layers=layers, fa='off')
    candidates = [base]
    if card['gfx'] in ('gfx1100','gfx1101','gfx1102','gfx1103','gfx1150','gfx1151',
                       'gfx1152','gfx1153','gfx1200','gfx1201'):
        candidates.append(dict(base, fa='on', ubatch=min(128,ub)))
    return candidates


def smaller(config, ram):
    if not ram or ram < 3072 or config['layers'] < 2:
        return None
    return dict(config, context=2048, batch=256, ubatch=64, layers=config['layers']//2, fa='off')


def backends(card, args):
    servers = {}
    if args.backend != 'vulkan':
        if args.server:
            servers['ROCm0'] = args.server.resolve()
        elif gpu_devices.reference(card) and SERVER.is_file():
            servers['ROCm0'] = SERVER.resolve()
    if args.backend != 'hip' and args.vulkan_server:
        servers['Vulkan0'] = args.vulkan_server.resolve()
    found = {}
    for name, server in servers.items():
        if not server.is_file() or not os.access(server, os.X_OK):
            continue
        try:
            listing = subprocess.check_output([str(server),'--list-devices'],text=True,
                                              stderr=subprocess.STDOUT,timeout=30)
        except (subprocess.SubprocessError, OSError):
            continue
        if f'{name}: AMD' in listing and name[:-1]+'1:' not in listing:
            found[name] = server
    if not found:
        raise SystemExit('No isolated compatible AMD server. Run setup or provide --server / --vulkan-server.')
    return found


def launch(server, config):
    key = config['model']
    (model, _, _), = fetch.records('reference', key)
    return [str(server), '-m', str(model), '--alias', key, '--device', config['device'],
            '--host','127.0.0.1','--port','8081','--parallel','1','--reasoning','off','-lv','4',
            '-c',str(config['context']),'-b',str(config['batch']),'-ub',str(config['ubatch']),
            '-ngl',str(config['layers']),'-fa',config['fa']]


def verify(text, card, config):
    expected = {'n_ctx':config['context'], 'n_batch':config['batch'], 'n_ubatch':config['ubatch'],
                'flash_attn':'enabled' if config['fa']=='on' else 'disabled'}
    if not any('using device '+config['device']+' ' in line and '('+card['pci']+')' in line
               for line in text.splitlines()):
        raise RuntimeError('Unexpected GPU placement')
    if f"offloaded {config['layers']}/{LAYERS[config['model']]} layers to GPU" not in text:
        raise RuntimeError('Unexpected offload ratio')
    for key, value in expected.items():
        if not re.search(r'\b'+key+r'\s+= '+str(value)+r'\b', text):
            raise RuntimeError('Unexpected setting: '+key)
