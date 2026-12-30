"""RF Core 0.5 Linux/gfx1201 setup. downloads05 owns the worker and setup lock.

Only prepare() may acquire model data. The service can use runtime(root) as
its working directory for all seven models after ensure() succeeds. Upstream
credits and licenses: THIRD_PARTY_NOTICES.md and rf-core/PROVENANCE.md.
"""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile

import cascade


SOURCE = Path(__file__).resolve().parent
PY = 'tools/native-python/bin/python'
NATIVE = (PY, 'tools/native-python/bin/python3', *(
    f'tools/native-python/lib/python3.12/site-packages/{module}/__init__.py'
    for module in ('numpy', 'requests', 'yaml')))
CAL = 'src/caldera-f2e975e75c55c5888cceed6604e79fa7086ad757'
IE = 'build/rdna4-amd-infer-48cd5b2c4e0cc53e7346201190dbc90d6caebe8d'
STRATA = 'src/strata-current/terminal'
EXL = 'src/exllamav3-603c31c4bc6c209b9893dbdfcbaebba8753c3807'
RECIPE = 'src/exl3-rdna4-recipes-d6d4d91359ca92866cc34b3f6d33dc23f370c805'
TABBY = 'src/tabbyAPI-d6c644d4db3b53fee10506fa2912d9f2629e9b77'
VAL = 'Profiles/B/valinor'
VAL_REV = '0e805f569ed6710ea262a0965511c02abe82c3d6'
VAL_SHA = '073f6b63a45f535d5eca478f5ade62039cec68f135af977c85704edef3c17947'
CONVERTER = 'src/scripts/convert_dflash2_to_gguf.py'
INK = 'Inkling-2-Mini'
Q38 = 'Qwen3.8-Flash-Next-122B'
Q4 = 'Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt'
ORIGINAL = 'Inkling-2-Mini-AD-IQ3_XXS.gguf'
PROJECTOR = 'mmproj-Inkling-2-Mini-Q8_0.gguf'
LINKS = {
    'models/'+Q4: 'Qwen4-35B/STQ/'+Q4, 'models/gemma': 'Gemma-4-26B',
    'models/glimmer-exl3': 'Muse-Glimmer-1.5-30B/EXL3', 'models/qwen38': Q38,
    'models/'+ORIGINAL: INK+'/'+ORIGINAL, 'models/'+PROJECTOR: INK+'/'+PROJECTOR,
    'models/inkling-dspark': INK+'/DSpark',
    'build/ie-fast.gguf': INK+'/Optimized/ie-fast.gguf',
    'build/ie-dspark.gguf': INK+'/Optimized/ie-dspark.gguf',
}


def runtime(root: Path) -> Path:
    return root.resolve()/'build/rf-core-runtime'


def _file(path):
    try:
        return path.is_file() and path.stat().st_size > 0
    except FileNotFoundError:
        return False


def _llama(folder):
    return tuple(folder+'/bin/'+name for name in (
        'llama-server', 'libllama-server-impl.so', 'libllama.so', 'libllama-common.so',
        'libggml.so', 'libggml-base.so', 'libggml-cpu.so', 'libggml-hip.so', 'libmtmd.so'))


# Components which must come from the same installation are checked together.
# The keys are the directories exposed in the service working directory.
ENGINES = {
    'Caldera / Basalt': ((CAL,), (CAL+'/bin/basalt', CAL+'/serve/server.py')),
    'SaloQT / rdna4-amd-infer': ((IE, 'tools/hip'), (
        IE+'/scripts/inkling2_requant.py', IE+'/scripts/inkling2_dspark_convert.py',
        IE+'/scripts/gguf_lite.py', 'tools/hip/lib/python3.12/site-packages/_rocm_sdk_devel/lib/libamdhip64.so',
        *(IE+'/engine/build/'+name for name in ('ie-serve', 'ie_kernels.hsaco',
          'ie_inkling_kernels.hsaco', 'ie_mk_inkling.hsaco', 'ie_mk_inkling_ver.hsaco', 'ie_vision_kernels.hsaco')))),
    'llama.cpp': (('build/nemo-hip',), _llama('build/nemo-hip')),
    'RDNA Boosts / llama.cpp': (('build/boost-hip',), _llama('build/boost-hip')),
    'Strata': (('src/strata-current', 'build/qwen38-engine'), (
        'build/qwen38-engine/strata', 'build/qwen38-engine/strata-vision',
        *(STRATA+'/'+name for name in ('serve/server.py', 'data/expert-profile.bin', 'data/draft_vocab.bin',
          'tools/iq_pack.py', 'tools/mtp_fetch.py', 'tools/mtp_pack.py', 'tools/mtp_rt.py')))),
    'ExLlamaV3 / TabbyAPI': ((EXL, RECIPE, TABBY, 'tools/glimmer'), (
        'tools/glimmer/bin/python', EXL+'/exllamav3_ext.cpython-312-x86_64-linux-gnu.so',
        *(f'tools/glimmer/lib/python3.12/site-packages/{module}/__init__.py'
          for module in ('torch', 'fastapi', 'yaml')),
        RECIPE+'/serve/config.glimmer.yml', RECIPE+'/serve/config.nemochonk.yml',
        RECIPE+'/serve/templates/nemochonk-low-default.jinja', TABBY+'/main.py')),
    'Valinor': ((VAL,), (*_llama(VAL+'/hip'), VAL+'/'+CONVERTER)),
}
EXECUTABLES = {'basalt', 'ie-serve', 'llama-server', 'strata', 'strata-vision', 'python', 'python3'}


def _ready(base, files):
    return all(_file(base/f) and (Path(f).name not in EXECUTABLES or os.access(base/f, os.X_OK))
               for f in files)


def _providers(root):
    build = root.resolve()/'build'
    fresh = runtime(root)/'install'
    bases = [build/name for name in ('rf-release-test', 'rf-final-validation', 'rf-proof')]
    sources = {}
    for name, (dirs, files) in ENGINES.items():
        candidates = [root.resolve()] if VAL in dirs else bases
        for base in [*candidates, fresh]:
            if base == fresh and (not (fresh/'.complete').is_file() or _pending(fresh, dirs[0]).exists()):
                continue
            if _ready(base, files) and ((VAL in dirs and base != fresh) or _ready(base, NATIVE)):
                sources[name] = base
                break
    return sources


def inspect(root: Path) -> list[dict]:
    base = runtime(root)
    common = (_ready(base, NATIVE) and os.access(base/'run.sh', os.X_OK)
              and all(_file(base/name) for name in LAUNCHERS))
    def assembled(dirs, files):
        if not common or not _ready(base, files):
            return False
        if TABBY in dirs:
            token = base/TABBY/'api_tokens.yml'
            if token.is_symlink() or not _file(token) or token.stat().st_mode & 0o077:
                return False
        return True
    return [dict(name=name, ready=assembled(*spec)) for name, spec in ENGINES.items()]


def _run(base, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
               PIP_CACHE_DIR=str(base/'.cache/pip'), PIP_DISABLE_PIP_VERSION_CHECK='1',
               XDG_CACHE_HOME=str(base/'.cache'), PYTHONPATH=str(base/'tools/python'),
               PATH=os.pathsep.join([str(base/p) for p in ('tools/native-python/bin',
                   'tools/python/cmake/data/bin', 'tools/python/bin', 'tools/hip/bin')]+[os.environ['PATH']]))
    for key in ('STRATA_ALLOW_UNPINNED', 'STRATA_MTP_REVISION', 'STRATA_SOURCE', 'HF_ENDPOINT',
                'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER', 'PYTHONHOME'):
        env.pop(key, None)
    with (base/'logs/setup.log').open('ab') as log:
        subprocess.run(args, cwd=base, env=env, check=True, stdin=subprocess.DEVNULL,
                       stdout=log, stderr=subprocess.STDOUT, umask=0o077)


def _write(path, text, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
        f.write(text)
    tmp = Path(f.name)
    tmp.chmod(mode)
    tmp.replace(path)


def _replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('RF setup script changed; review the engine-only recipe')
    return text.replace(old, new)


def _recipes(base, missing):
    for name in ('fetch.py', 'native-python.txt', 'glimmer.txt', 'build-caldera', 'THIRD_PARTY_NOTICES.md'):
        _write(base/name, (SOURCE/({'THIRD_PARTY_NOTICES.md':'../THIRD_PARTY_NOTICES.md','SOURCES.md':'../docs/SOURCES.md'}.get(name,name))).read_text())
    # Boosts fetches its own pinned fork via build-llama. Select only the
    # archives needed to repair the remaining components.
    selected = {CAL: 'qwen4', 'build/nemo-hip': 'gemma', 'src/strata-current': 'qwen38', EXL: 'glimmer'}
    wanted = {group for key, group in selected.items() if key in missing}
    manifest = ''
    for line in (SOURCE/'engines.tsv').read_text().splitlines():
        groups, _, target, _ = line.split('\t')
        if wanted.intersection(groups.split(',')) or (target == IE and IE in missing):
            manifest += line+'\n'
    if VAL in missing:
        manifest += f'cascade\t{VAL_SHA}\tsrc/valinor-{VAL_REV}\thttps://codeload.github.com/chaples55/valinor-llm/tar.gz/{VAL_REV}\n'
    _write(base/'engines.tsv', manifest)
    # SaloQT's upstream make targets are independent of the conversion tail.
    compile_only, boundary, _ = (SOURCE/'build-ie-eval').read_text().partition('if [[ ! -s build/ie-dspark.gguf ]]')
    if not boundary or 'models/' in compile_only:
        raise RuntimeError('Cannot isolate Inkling build from model preparation')
    _write(base/'build-ie-eval', compile_only)
    llama = (SOURCE/'build-llama').read_text()
    _write(base/'build-llama', _replace(llama, '"build/$1/bin/llama-server" --list-devices', ''))
    glimmer = (SOURCE/'build-glimmer').read_text()
    # Target gfx1201 explicitly. Device admission belongs to the launcher.
    glimmer = '\n'.join(line for line in glimmer.splitlines() if not line.startswith((
        'export ROCR_VISIBLE_DEVICES=', '[[ $ROCR_VISIBLE_DEVICES', 'PYTHONPATH="$root" python -c ')))
    _write(base/'build-glimmer', glimmer+'\n')
    val = (SOURCE/'build-valinor-local').read_text()
    val = _replace(val, 'cd "$(dirname "$0")/../../.."', 'cd "$(dirname "$0")"')
    _write(base/'build-valinor', _replace(val, '$PWD/build/rf-release-test/tools', '$PWD/tools'))


def _pending(base, component):
    return base / ('.pending-' + component.replace('/', '-'))


def _install(base, missing, progress):
    if os.geteuid() == 0 or any(c.isspace() for c in str(base)):
        raise RuntimeError('Use a normal user and a writable path without spaces')
    for name in ('logs', '.cache', 'tools', 'src', 'build'):
        (base/name).mkdir(parents=True, exist_ok=True)
    if VAL in missing:
        (base/VAL).mkdir(parents=True, exist_ok=True)
    # Preserve previously linked engines if an unrelated new build fails.
    for component in missing:
        _pending(base, component).touch()
    _recipes(base, missing)
    py = os.environ.get('PYTHON', 'python3.12')
    # Strata ships prebuilt executables; it only needs the native Python environment.
    compile_components = missing - {'src/strata-current'}
    prerequisites = [py, 'curl']
    if compile_components:
        prerequisites.extend(('make', 'gcc', 'g++'))
    if EXL in missing:
        prerequisites.append('patch')
    for cmd in prerequisites:
        if not shutil.which(cmd):
            raise RuntimeError('Missing prerequisite: '+cmd)

    def run(*args):
        _run(base, *args)

    def venv(name):
        path = 'tools/'+name
        if not _ready(base, [path+'/bin/python']):
            run(py, '-m', 'venv', path)
        return path+'/bin/python'

    progress('Installing Python 3.12 dependencies')
    run(py, '-c', 'import sys; sys.exit(sys.version_info[:2] != (3, 12))')
    run(venv('native-python'), '-m', 'pip', 'install', '-r', 'native-python.txt')
    if compile_components:
        progress('Installing pinned ROCm SDK')
        hip = venv('hip')
        run(hip, '-m', 'pip', 'install', 'setuptools==78.1.0', 'wheel==0.48.0', 'packaging==26.4')
        run(hip, '-m', 'pip', 'install', '--no-build-isolation', '--index-url',
            'https://rocm.nightlies.amd.com/v2/gfx120X-all/', 'rocm[libraries,devel]==7.14.0a20260612')
        run('tools/hip/bin/rocm-sdk', 'init')
        if not _ready(base, ['tools/python/bin/ninja', 'tools/python/cmake/data/bin/cmake']):
            run(PY, '-m', 'pip', 'install', '--target', 'tools/python', 'cmake==3.31.10', 'ninja==1.13.2')
    progress('Downloading and verifying pinned engine archives')
    run(PY, 'fetch.py', 'all', 'engines')
    if VAL in missing:
        _link(base/VAL/'src', base/('src/valinor-'+VAL_REV))
    for component, script in [('build/nemo-hip', ('build-llama',)), ('build/boost-hip', ('build-llama', 'boosts')),
                              (CAL, ('build-caldera',)), (IE, ('build-ie-eval',)), (VAL, ('build-valinor',))]:
        if component in missing:
            progress('Building '+script[0]+' '+' '.join(script[1:]))
            run('bash', *script)
    if EXL in missing:
        progress('Installing pinned ExLlamaV3 and PyTorch ROCm dependencies')
        exl = venv('glimmer')
        run(exl, '-I', '-m', 'pip', 'install', '-r', 'glimmer.txt')
        run(exl, '-I', '-m', 'pip', 'install', '--index-url', 'https://download.pytorch.org/whl/rocm7.2',
            '-r', RECIPE+'/setup/requirements-torch.txt')
        run(exl, '-I', '-m', 'pip', 'check')
        progress('Applying RDNA4 recipes and building ExLlamaV3')
        run('bash', 'build-glimmer')
    if not _ready(base, NATIVE):
        raise RuntimeError('Missing native Python dependencies')
    for name, (dirs, files) in ENGINES.items():
        if dirs[0] in missing and not _ready(base, files):
            raise RuntimeError('Incomplete build: '+name)
    (base/'.complete').touch()
    for component in missing:
        _pending(base, component).unlink()


def _link(dest, target):
    if dest.is_symlink() and dest.readlink() == target:
        return
    if dest.exists() and not dest.is_symlink():
        raise RuntimeError('Refusing to replace existing '+dest.name)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        link = Path(tmp)/'link'
        link.symlink_to(target)
        link.replace(dest)


LAUNCHERS = ('run.sh', 'gpu_devices.py', 'gpu_inventory.py', 'ie-bench.py', 'ie_python_check.py',
                 'prompts.py', 'ink_cache.py', 'glimmer-bench.py', 'qwen38.py', 'prepare-qwen38',
                 'offload.py', 'fetch.py', 'models.tsv', 'THIRD_PARTY_NOTICES.md', 'SOURCES.md')

def _launchers(base):
    for name in LAUNCHERS:
        _write(base/name, (SOURCE/({'THIRD_PARTY_NOTICES.md':'../THIRD_PARTY_NOTICES.md','SOURCES.md':'../docs/SOURCES.md'}.get(name,name))).read_text(), 0o700 if name == 'run.sh' else 0o600)


def ensure(root: Path, progress, required=None):
    required = set(ENGINES if required is None else required)
    if not required or required - ENGINES.keys():
        raise ValueError('Unknown or empty engine selection')
    base = runtime(root)
    progress('Checking local serving engines')
    for folder in (base, base/'install', base/'src', base/'tools', base/'build', base/'logs', base/'models', base/'Profiles', base/'Profiles/B'):
        if folder.is_symlink():
            raise RuntimeError('Refusing linked runtime directory: '+folder.name)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    providers = _providers(root)
    missing = {ENGINES[name][0][0] for name in required if name not in providers}
    if missing:
        _install(base/'install', missing, progress)
        providers = _providers(root)
    _launchers(base)
    for name, (dirs, _) in ENGINES.items():
        if name not in required:
            continue
        if name not in providers:
            raise RuntimeError('Missing engine: '+name)
        provider = providers[name]
        progress(('Using local ' if provider != base/'install' else 'Installed ')+name)
        for directory in dirs:
            if directory == TABBY:
                # Tabby writes tokens, templates and logs beside main.py. Keep
                # its writable tree private, even on a reused installation.
                tabby = base/TABBY
                if tabby.is_symlink():
                    raise RuntimeError('Refusing linked TabbyAPI directory')
                if not tabby.exists():
                    with tempfile.TemporaryDirectory(dir=base/'src') as tmp:
                        copy = Path(tmp)/'tabby'
                        def ignore(path, names):
                            excluded = {'__pycache__', '.git'}
                            if Path(path) == provider/TABBY:
                                excluded.update(('api_tokens.yml', 'logs', 'config.yml', 'models', 'loras'))
                            return excluded.intersection(names)
                        shutil.copytree(provider/TABBY, copy, ignore=ignore)
                        copy.rename(tabby)
                token = tabby/'api_tokens.yml'
                if not token.exists():
                    _write(token, f'api_key: "{secrets.token_hex(32)}"\nadmin_key: "{secrets.token_hex(32)}"\n')
            else:
                _link(base/directory, provider/directory)
    native = next((providers[n] for n in ENGINES if n in required and _ready(providers[n], NATIVE)), None)
    if native is None:
        raise RuntimeError('Missing native Python dependencies')
    _link(base/'tools/native-python', native/'tools/native-python')
    if not _ready(base, NATIVE):
        raise RuntimeError('Missing native Python dependencies')
    for link, relative in LINKS.items():
        _link(base/link, root.resolve().parent/'Models'/relative)
    for name, (_, files) in ENGINES.items():
        if name in required and not _ready(base, files):
            raise RuntimeError('Incomplete runtime: '+name)
    progress('Serving engines ready')


def _convert(dest, size, convert, digest=None):
    """Publish a complete GGUF without overwriting another installation."""
    def check(path):
        if not _file(path) or path.stat().st_size != size:
            raise RuntimeError('Unexpected size for '+path.name)
        if digest:
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                    raise RuntimeError('Unexpected SHA-256 for '+path.name)

    if dest.is_symlink() or dest.parent.is_symlink():
        raise RuntimeError('Refusing linked conversion output')
    if dest.exists():
        check(dest)
        return
    dest.parent.mkdir(exist_ok=True)
    if shutil.disk_usage(dest.parent).free < size + 1024**3:
        raise RuntimeError('Insufficient space for '+dest.name+' and 1 GiB margin')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        output = Path(tmp)/dest.name
        convert(output)
        check(output)
        os.link(output, dest)


def _qwen38(base, folder, progress):
    # These are the installed Strata pack sizes for the pinned IQ2_XS shards
    # and q2_0 draft. Do not accept stale ready markers after partial cleanup.
    for stage, required in (
        ('model', {'pack/dense.bin': 1538035200, 'pack/experts.bin': 35454976000,
                   'pack/index.txt': None, 'pack/tokenizer/vocab.json': None,
                   'pack/tokenizer/chat_template.jinja': None}),
        ('mtp', {'mtp/mtp-q2_0.gguf': 889017216, 'mtp/rt/dense.bin': 116099072,
                 'mtp/rt/experts.bin': 707788800, 'mtp/rt/draft_vocab.bin': 425196,
                 'mtp/rt/dense.txt': None}),
    ):
        marker = folder/('.'+stage+'-ready')
        output = folder/('pack' if stage == 'model' else 'mtp')
        if output.is_symlink() or marker.is_symlink():
            raise RuntimeError('Refusing linked Qwen3.8 output')

        def complete():
            return marker.is_file() and all(_file(folder/p) and (n is None or (folder/p).stat().st_size == n)
                                            for p, n in required.items())

        if complete():
            continue
        if output.exists() and any(p.is_symlink() or (p.is_file() and p.stat().st_nlink > 1)
                                   for p in output.rglob('*')):
            raise RuntimeError('Refusing to update linked Qwen3.8 pack files')
        if stage == 'mtp':
            progress('Downloading and verifying pinned Qwen3.8 MTP tensors')
            _run(base, PY, STRATA+'/tools/mtp_fetch.py', 'fetch', '--out', 'models/qwen38/mtp')
        progress('Preparing Qwen3.8 '+stage+' pack')
        _run(base, 'bash', 'prepare-qwen38', stage)
        if not complete():
            raise RuntimeError('Incomplete Qwen3.8 '+stage+' pack')


def prepare(root: Path, model_id: str, progress):
    """Called by downloads05 only after the selected catalog files verify."""
    base = runtime(root)
    models = root.resolve().parent/'Models'
    if model_id in ('qwen4-35b', 'gemma4-26b', 'muse-glimmer-30b', 'mistral5-nano-95b'):
        return  # Directly served STQ, GGUF and EXL3 packs.
    if model_id not in ('inkling-2-mini', 'qwen38-122b', cascade.ID):
        raise ValueError('Unknown model ID')
    folder = models/{'inkling-2-mini': INK, 'qwen38-122b': Q38, cascade.ID: cascade.FOLDER}[model_id]
    if not folder.is_dir() or not folder.resolve().is_relative_to(models.resolve()):
        raise RuntimeError('Missing or invalid model directory')
    if model_id == 'inkling-2-mini':
        ggml = ('--ggml-dir', 'build/nemo-hip/bin', '--threads', '5')
        progress('Converting Inkling DSpark')
        _convert(folder/'Optimized/ie-dspark.gguf', 204662656, lambda out: _run(
            base, PY, IE+'/scripts/inkling2_dspark_convert.py', folder/'DSpark/mtp.safetensors',
            folder/'DSpark/config.json', out, *ggml))
        progress('Requantizing Inkling output.weight from Q8_0 to Q4_K')
        _convert(folder/'Optimized/ie-fast.gguf', 12344518624, lambda out: _run(
            base, PY, IE+'/scripts/inkling2_requant.py', folder/ORIGINAL,
            '--plan', r'^output\.weight$=Q4_K', '--out', out, *ggml))
    elif model_id == cascade.ID:
        progress('Preparing Cascade BF16 DFlash2 draft with Valinor')
        _convert(folder/'DFlash2/draft.gguf', 1064404992, lambda out: _run(
            base, PY, VAL+'/'+CONVERTER, '--checkpoint', folder/'DFlash2',
            '--target-gguf', folder/cascade.FILE, '--outtype', 'bf16', '--outfile', out),
            '13b2719065e1fa7f8b2db286baeb29186bc4747a171b8dfa32655aab5bfc43b8')
    else:
        if (base/'models/qwen38').resolve() != folder.resolve():
            raise RuntimeError('Run engine setup to link Qwen3.8 first')
        _qwen38(base, folder, progress)
