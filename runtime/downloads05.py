"""One authenticated RF Core download queue shared by both desktop clients."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import profiles05

SOURCE = Path(__file__).resolve().parent
DISPLAY = {
    'Caldera / Basalt':'RF HIP STQ', 'SaloQT / rdna4-amd-infer':'RF HIP DSpark',
    'llama.cpp':'RF HIP Standard', 'RDNA Boosts / llama.cpp':'RF HIP Accelerated',
    'Strata':'RF HIP Hybrid', 'ExLlamaV3 / TabbyAPI':'RF HIP Vector',
    'Valinor':'RF HIP Adaptive',
}
_ALIASES = {**DISPLAY, 'RF HIP EXL3':'RF HIP Vector', 'exl3':'RF HIP Vector',
    'Mofumofu':'RF HIP MoE', 'OctaQuanta':'RF HIP Lattice', 'PolyStrata':'RF HIP Unified',
    'build-llama boosts':'RF HIP Accelerated', 'build-llama':'RF HIP Standard',
    'build-ie-eval':'RF HIP DSpark','build-caldera':'RF HIP STQ','build-valinor':'RF HIP Adaptive',
    'caldera':'RF HIP STQ','basalt':'RF HIP STQ','saloqt':'RF HIP DSpark','tempest':'RF HIP Coding',
    'rdna4-amd-infer':'RF HIP DSpark','exllamav3':'RF HIP Vector','tabbyapi':'RF Serving',
    'kvmem':'RF Memory','llama-server':'RF HIP Standard','rdna boosts':'RF HIP Accelerated'}
_LABELS = {k.lower():v for k,v in _ALIASES.items()}
_NAMES = re.compile('|'.join(map(re.escape,sorted(_LABELS,key=len,reverse=True))),re.I)

def display(text):
    return _NAMES.sub(lambda match:_LABELS[match[0].lower()],text)

# First provider is the serving engine. Additional providers supply the
# conversion library or draft preparation tools for this particular pack.
PROVIDERS = {
    'caldera': ('Caldera / Basalt',),
    'saloqt': ('SaloQT / rdna4-amd-infer', 'llama.cpp'),
    'boosts': ('RDNA Boosts / llama.cpp',),
    'llama': ('llama.cpp', 'Valinor'),
    'strata': ('Strata',),
    'exl3': ('ExLlamaV3 / TabbyAPI',),
}
PAIRS = {k: PROVIDERS[v['backend']] for k,v in
         json.loads((SOURCE/'../rf-core/models.json').read_text()).items()}

PREPARED = {
    'inkling-2-mini': {'Inkling-2-Mini/Optimized/ie-fast.gguf': 12344518624,
                       'Inkling-2-Mini/Optimized/ie-dspark.gguf': 204662656},
    'nemotron-cascade-3-30b': {'Nemotron-Cascade-3-30B-A3B/DFlash2/draft.gguf': 1064404992},
    'qwen38-122b': {'Qwen3.8-Flash-Next-122B/'+path: size for path, size in {
        'pack/dense.bin': 1538035200, 'pack/experts.bin': 35454976000,
        'mtp/rt/dense.bin': 116099072, 'mtp/rt/experts.bin': 707788800,
        'mtp/rt/draft_vocab.bin': 425196, '.model-ready': None, '.mtp-ready': None}.items()},
}


def validate(catalog, ids):
    if set(catalog) != set(ids):
        raise ValueError('Model registry and download catalog differ')
    seen = set()
    for entry in catalog.values():
        if not entry['files']:
            raise ValueError('Missing model files')
        for item in entry['files']:
            path = Path(item['path'])
            if (not path.parts or path.is_absolute() or '..' in path.parts or path in seen
                    or type(item['size']) is not int or item['size'] <= 0
                    or not re.fullmatch('[0-9a-f]{64}',item['sha256'])
                    or not re.fullmatch(r'https://huggingface.co/[^/\s]+/[^/\s]+/resolve/[0-9a-f]{40}/[^\s]+',item['url'])):
                raise ValueError('Invalid model manifest')
            seen.add(path)


def fingerprint(path):
    try:
        st=path.stat()
    except FileNotFoundError:
        return None
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]


class Manager:
    def __init__(self,root,state,catalog,ids,engine,models=None):
        validate(catalog,ids)
        self.pairs={k: PAIRS[k] for k in catalog}
        self.root,self.state,self.catalog,self.engine=root,state,catalog,engine
        self.models=models or Path.home()/'Models'
        self.lock=threading.RLock()
        self.active=self.message=self.error=''
        self.worker=None
        self.updates=None
        self.apply_profile=None
        self.receipt=state/'verified05.json'
        try:
            self.verified=json.loads(self.receipt.read_text())
            if not isinstance(self.verified,dict): self.verified={}
        except (FileNotFoundError, ValueError):
            self.verified={}

    def info(self,key,available=None):
        entry=self.catalog[key]
        size=missing=0
        checked=True
        for item in entry['files']:
            path=self.models/item['path']
            stat=fingerprint(path)
            size+=item['size']
            if not stat or stat[2]!=item['size']:
                part=fingerprint(path.with_name(path.name+'.part'))
                missing+=item['size']-(part[2] if part and part[2]<item['size'] else 0)
            if not stat or self.verified.get(item['path'])!=[item['sha256'],stat]:checked=False
        for relative,expected in PREPARED.get(key,{}).items():
            output=fingerprint(self.models/relative)
            if not output or (expected is not None and output[2]!=expected):checked=False
        fmt=entry['format']
        if fmt.startswith('EXL3 '):fmt=fmt[5:]+' bpw'
        if available is None:
            available={e['name'] for e in self.engine.inspect(self.root) if e['ready']}
        required=self.pairs[key]
        engine_ready=available.issuperset(required)
        return dict(id=key,name=entry['name'],format=fmt,bytes=size,
                    engine=DISPLAY[required[0]],engine_ready=engine_ready,
                    missing_bytes=missing,ready=checked and not missing and engine_ready,
                    url=entry['files'][0]['url'].split('/resolve/')[0])

    def status(self):
        rows=self.engine.inspect(self.root)
        available={e['name'] for e in rows if e['ready']}
        engines=[dict(name=DISPLAY.get(e['name'],'RF HIP'),ready=e['ready']) for e in rows]
        with self.lock:
            updates,states=self.updates.snapshot() if self.updates else ({},{})
            settings=profiles05.read(self.state)
            models=[dict(self.info(k,available),profiles=profiles05.choices(k),
                         profile=settings.get(k,'speed' if k in ('qwen4-35b','muse-glimmer-30b') and
                                              (self.state/('coding-'+k)).is_file() else 'standard'),
                         upstream=states.get(k,'unknown')) for k in self.catalog]
            return dict(engines=engines,models=models,updates=updates,
                        busy=bool(self.active),active=self.active,message=display(self.message),error=display(self.error))

    def progress(self,text):
        with self.lock:self.message=str(text)[:220]

    def start(self,key,profile=None):
        if key=='updates' and self.updates and profile is None:
            self.updates.start(force=True)
            return
        if profile is not None and (not isinstance(profile,str) or profile not in profiles05.TITLES or key not in self.catalog):
            raise ValueError('Unknown installation profile')
        if not isinstance(key,str) or key!='engines' and key not in self.catalog:
            raise ValueError('Unknown catalog ID')
        with self.lock:
            if self.active:
                if profile is None and (key==self.active or key=='engines'):return
                raise BlockingIOError('Another installation is running')
            self.error=''
            self.message='Checking installed files'
            self.active=key
            self.worker=threading.Thread(target=self.run,args=(key,profile),daemon=True)
            self.worker.start()

    def run(self,key,profile=None):
        try:
            with (self.state/'setup.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                # Startup repairs installed packs only, never pulls unrelated providers.
                selected=[k for k in self.catalog if not self.info(k)['missing_bytes']] if key=='engines' else [key]
                required={name for k in selected for name in self.pairs[k]}
                if required:
                    self.engine.ensure(self.root,self.progress,required)
                    if not required.issubset(e['name'] for e in self.engine.inspect(self.root) if e['ready']):
                        raise RuntimeError('Engine verification failed')
                if key!='engines':
                    if profile is None or not self.info(key)['ready']:self.obtain(key)
                    if profile is not None:
                        if not self.info(key)['ready']:raise RuntimeError('Model preparation incomplete')
                        (self.apply_profile or (lambda k,v:profiles05.save(self.state,k,v)))(key,profile)
                self.progress(('Installed models checked' if required else 'Choose a model to install its engine')
                              if key=='engines' else 'Verified '+self.catalog[key]['name']+' + '+DISPLAY[self.pairs[key][0]]+
                              (' · '+profiles05.TITLES[profile]+' saved' if profile else ''))
        except (Exception,SystemExit) as exc:
            # Never return command lines, logs, credentials or signed redirect URLs.
            if isinstance(exc,subprocess.CalledProcessError):reason=f'Command failed (exit {exc.returncode})'
            elif isinstance(exc,(RuntimeError,ValueError)) and '://' not in str(exc):reason=str(exc)[:180]
            else:reason=type(exc).__name__
            with self.lock:self.error=f'{self.message}: {reason}. Retry to resume.'
        finally:
            with self.lock:self.active=''

    def obtain(self,key):
        self.models.mkdir(parents=True,exist_ok=True)
        needed=self.info(key)['missing_bytes']
        if needed and shutil.disk_usage(self.models).free < needed + 1024**3:
            raise RuntimeError('Insufficient free space for model and 1 GiB margin')
        verified={}
        files=self.catalog[key]['files']
        for i,item in enumerate(files,1):
            path=self.models/item['path']
            if not path.resolve().is_relative_to(self.models.resolve()):
                raise ValueError('File outside the model library')
            path.parent.mkdir(parents=True,exist_ok=True)
            part=path.with_name(path.name+'.part')
            label=f'{i}/{len(files)} · {self.catalog[key]["name"]}'
            stamp=fingerprint(path)
            if stamp and self.verified.get(item['path'])==[item['sha256'],stamp]:continue
            if not stamp:
                if part.is_symlink() or path.is_symlink() or (part.exists() and part.stat().st_nlink!=1):
                    raise RuntimeError('Refusing to update a linked partial file')
                if not part.exists() or part.stat().st_size < item['size']:
                    self.progress('Downloading '+label)
                    subprocess.run(['curl','-q','-fsSL','--proto','=https','--retry','4',
                                    '--connect-timeout','30','--speed-limit','1024','--speed-time','90',
                                    '--continue-at','-','--output',str(part),item['url']],check=True)
            self.progress('Verifying '+label)
            src=path if stamp else part
            before=fingerprint(src)
            with src.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
            if before!=fingerprint(src) or before[2]!=item['size'] or digest!=item['sha256']:
                if not stamp:part.replace(part.with_name(part.name+'.bad-'+str(before[1])))
                raise RuntimeError('SHA-256 or size mismatch; existing model preserved')
            if not stamp:
                os.link(part,path)  # Do not clobber a file added by another process.
                part.unlink()
            verified[item['path']]=[digest,fingerprint(path)]
        self.engine.prepare(self.root,key,self.progress)
        with self.lock:
            updated={**self.verified,**verified}
            tmp=self.receipt.with_suffix('.tmp')
            tmp.write_text(json.dumps(updated))
            tmp.replace(self.receipt)
            self.verified=updated


def create(root,state,ids):
    import engine_setup05
    catalog=json.loads((SOURCE/'model_catalog05.json').read_text())
    return Manager(root,state,catalog,ids,engine_setup05,root.resolve().parent/'Models')
