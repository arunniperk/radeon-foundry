"""Verified model packs are shared. Profiles select guarded launch settings."""
import json

TITLES = {'standard':'Standard','speed':'Maximum Speed','quality':'Maximum Quality','long':'Long Context'}
OPTIONS = {
    'qwen4-35b': ('Direct coding when available; reasoning off', 'Reasoning enabled, INT8 cache when memory permits'),
    'muse-glimmer-30b': ('Experimental Rapid coding when available; low reasoning', 'Q6 cache when memory permits, full reasoning'),
    'mistral5-nano-95b': ('368 CPU experts with one draft token', 'Native decoding with Q6 cache when memory permits'),
    'qwen38-122b': ('Four draft tokens with 4K checkpoints', 'Conservative draft acceptance and 4K checkpoints'),
    'inkling-2-mini': ('Greedy depth 6, 0.65 acceptance threshold', 'Original output head without drafting'),
    'gemma4-26b': ('Greedy text worker if verified locally', 'Q8 cache and extended thinking budget'),
    'nemotron-cascade-3-30b': ('Capped assistant if verified locally', 'Native IQ4_XS with Q8 cache, no draft'),
}

def choices(key):
    speed,quality=OPTIONS.get(key,('Fast decoding','Full reasoning'))
    descriptions=('Balanced desktop settings',speed,quality,'256K allocation with memory safeguards')
    return [dict(id=k,name=name,description=desc,window=256 if k=='long' else 32)
            for (k,name),desc in zip(TITLES.items(),descriptions)]

def read(state):
    try: data=json.loads((state/'profiles05.json').read_text())
    except (OSError,ValueError):return {}
    if not isinstance(data,dict):return {}
    return {k:v for k,v in data.items() if k in OPTIONS and isinstance(v,str) and v in TITLES}

def save(state,key,profile):
    if key not in OPTIONS or profile not in TITLES:raise ValueError('Unknown profile')
    tmp=state/'profiles05.tmp'
    tmp.write_text(json.dumps({**read(state),key:profile}))
    tmp.replace(state/'profiles05.json')

def adjust(key,profile,window,idle,plan,tight):
    """Do not override manual context changes, memory constraints or the sampler."""
    if window!=32 or profile not in ('speed','quality') or tight or not 0<idle<=850:
        return False
    _,args,opts,_=plan
    speed=profile=='speed'
    if key=='inkling-2-mini':
        if idle>800:return False
        args[-1]='32:6:p0.65' if speed else '32:0:original'
    elif key=='qwen38-122b':
        if speed and idle>652:return False
        args[-1]='4' if speed else '3'
        opts.update(QWEN38_PMIN='0.4' if speed else '0.5',QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096')
        if speed:opts['QWEN38_RESERVE']='1536'
    elif key=='mistral5-nano-95b':
        opts.update(COMPACT_EXL_SPEC='32:1:1024:stock:q4' if speed else '32:0:1024:stock:q6',
                    RF_EXL_SPLIT='368' if speed else '400',RF_EXL_SWAP='0')
    elif not speed and key=='muse-glimmer-30b':opts['GLIMMER_SPEC']='32:15:1024:tuned:q6'
    elif not speed and key=='qwen4-35b':opts.update(STQ_KV='int8',WIDTH='6')
    elif not speed and key=='gemma4-26b':opts.update(GEMMA_BUDGET='4096',GEMMA_MTP='0')
    elif not speed and key=='nemotron-cascade-3-30b':pass  # Base route already uses native Q8 KV.
    else:return False
    return True
