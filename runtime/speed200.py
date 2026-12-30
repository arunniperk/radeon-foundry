"""Explicit, workstation-local 32K coding selection. No downloads."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from tempest05 import launch

PRESETS = {
    'qwen4-35b': ('qwen4', 'tempest-8-nvfp4', 800,
                  '715d7074f17eb0d8daaefec7b284de17d4f0493a7336fe15f5a3996376c84fdd'),
    'muse-glimmer-30b': ('glimmer', 'tempest-16-nvfp4-eager-vision', 850,
                         '990e76ae1c5787e236bd7028ed88e4980c515c89c763cecc730787032ae5e929'),
}

def selected(state,key,window,passes):
    return (key in PRESETS and window==32 and passes in (None,1) and os.getenv('RF_CODE05','1')=='1'
            and (state/('coding-'+key)).is_file())

def enabled(state,key,window,passes,idle):
    return selected(state,key,window,passes) and 0<idle<=PRESETS[key][2]

def plan(base,state,key):
    import qwen4_local
    model,variant,_,digest=PRESETS[key]
    root=base/'Profiles/C/tempest'
    hot=base/'build/rf-final-validation/logs/hot-1798023568420009953/expert.bin'
    if model=='qwen4':
        qwen4_local.verify(hot,'574b5998834e8821a5e411b4e0d6bcb10ba8cd279afd92af3a0e68e8e5276a8f')
    private=TemporaryDirectory(dir=state,prefix='coding-')
    try:
        args,opts=launch(base/'Profiles',Path(private.name),model,32,variant,hot)
        qwen4_local.verify(Path(args[args.index('--engine-bin')+1]),digest)
        if not Path(args[2]).is_file():raise FileNotFoundError('Missing runner')
        return private,(root/'src',args,opts,8081)
    except BaseException:
        private.cleanup()
        raise

def configure(body):
    if body.pop('rf_default_temperature',False) is True:
        body.pop('temperature',None)
    body.setdefault('temperature',0)
    if not {'reasoning','reasoning_effort','enable_thinking','reasoning_budget','chat_template_kwargs','tools'}.intersection(body):
        body['reasoning_effort']='none'


def select(state, keys, active):
    """Select only verified local builds. Leave other model settings intact."""
    import json
    state = state.resolve(strict=True)
    if state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        raise ValueError('Private service directory required')
    if not keys or not set(keys) <= PRESETS.keys():
        raise ValueError('Unknown coding preset')
    if active:
        base = Path(os.getenv('RF_ROOT', Path.home() / 'RadeonFoundry')).resolve()
        for key in keys:
            private, _ = plan(base, state, key)
            private.cleanup()
        prefs = state / 'windows.json'
        windows = json.loads(prefs.read_text()) if prefs.exists() else {}
        windows.update(dict.fromkeys(keys, 32))
        with TemporaryDirectory(dir=state) as tmp:
            new = Path(tmp) / 'windows.json'
            new.write_text(json.dumps(windows))
            new.replace(prefs)
    for key in keys:
        marker = state / ('coding-' + key)
        if active:
            marker.touch(mode=0o600)
        else:
            marker.unlink(missing_ok=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['coding','standard'])
    parser.add_argument('models', nargs='+', choices=sorted(PRESETS))
    options = parser.parse_args()
    select(Path.home()/'.local/share/rf-core/service',options.models,options.mode=='coding')
