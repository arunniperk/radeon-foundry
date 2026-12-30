"""Isolated dispatch overlay: allow HIP's implemented Dory rectangular GDN shape."""
import hashlib, os, shlex, subprocess
from pathlib import Path
from dory05 import ROOT


def build():
    tools = ROOT.parents[2]/'build/rf-release-test/tools'
    env = dict(os.environ, PYTHONPATH=str(tools/'python'))
    base, dest = ROOT/'hip', ROOT/'gdn'
    dest.mkdir(exist_ok=True)
    lib = 'bin/libggml-base.so.1.1.1'
    lines = subprocess.check_output([tools/'python/bin/ninja','-t','commands',lib],cwd=base,env=env,text=True).splitlines()
    line, = [s for s in lines if s.endswith('/ggml-backend.cpp')]
    args = shlex.split(line)
    src = Path(args[-1])
    obj = args[args.index('-o')+1]
    raw = src.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '190810d3829985578bef81a18b6b33451245a6191670018c1d28421766457bb5':
        raise ValueError('Unexpected backend revision')
    anchor = 'if (strcmp(name, "CPU") != 0 && strcmp(name, "CUDA") != 0'
    assert raw.decode().count(anchor)==1
    code = raw.decode().replace(anchor, '''const bool dory_hip = strcmp(name, "ROCm") == 0 &&
            op->src[0]->ne[0] == 64 && op->src[2]->ne[0] == 32 && op->src[3]->ne[0] == 1 &&
            op->src[6] == nullptr && op->op_params[0] == 1;
        if (!dory_hip && strcmp(name, "CPU") != 0 && strcmp(name, "CUDA") != 0''')
    (dest/src.name).write_text(code)
    new = str(dest/'dispatch.o')
    compile_args = [s.replace(obj,new) for s in args[:-1]]
    subprocess.run([*compile_args,'-I'+str(src.parent),dest/src.name],cwd=base,check=True)
    link, = [s for s in lines if f'-o {lib} ' in s and obj in s]
    args = [s for s in shlex.split(link.removeprefix(': && ').removesuffix(' && :')) if not s.startswith('-Wl,--dependency-file')]
    args[args.index(obj)] = new
    tmp = dest/'dispatch.tmp'
    args[args.index('-o')+1] = str(tmp)
    subprocess.run(args,cwd=base,check=True)
    tmp.replace(dest/'libggml-base.so.1')
    subprocess.run(['g++','-std=c++17','-O2','-I'+str(ROOT/'src/ggml/include'),
                    Path(__file__).with_name('dory_parity05.cpp'),'-L'+str(base/'bin'),
                    '-Wl,-rpath,'+str(dest)+':'+str(base/'bin'),'-lggml-cpu','-lggml-hip','-lggml-base',
                    '-o',dest/'parity'],check=True)


if __name__=='__main__':build()
