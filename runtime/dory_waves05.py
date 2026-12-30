"""Recompile only the Dory single-column Q8_0 dispatch for each wave count."""
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import sys

from dory05 import ROOT


def build(rows=1):
    if rows not in (1,2):raise ValueError('Unsupported row tile')
    tools=ROOT.parents[2]/'build/rf-release-test/tools'
    env=dict(os.environ,PYTHONPATH=str(tools/'python'),PATH=str(tools/'hip/bin')+':'+os.environ['PATH'])
    base=ROOT/'hip'
    lib='bin/libggml-hip.so.1.1.1'
    commands=subprocess.check_output([tools/'python/bin/ninja','-t','commands',lib],cwd=base,env=env,text=True).splitlines()
    line,=[s for s in commands if s.endswith('/mmvq.cu') and '--offload-arch=gfx1201' in s]
    args=shlex.split(line)
    source=Path(args[-1])
    obj=args[args.index('-o')+1]
    link,=[s for s in commands if f'-o {lib} ' in s and obj in s]
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='d360572361f736b01fe56c601ef521640b6e5cba6a0b1a91f3eec0e8feec331e':
        raise ValueError('Wrong source')
    anchor='        // nwarps=8 benefits types with simple vec_dot'
    if raw.decode().count(anchor)!=1:raise ValueError('Unknown dispatch table')
    code=raw.decode()
    if rows==2:
        line=next(s for s in code.splitlines() if ' int calc_rows_per_block(' in s)
        code=code.replace(line,line+'\n    if (table_id == MMVQ_PARAMETERS_RDNA4 && type == GGML_TYPE_Q8_0 && ncols_dst == 1) return 2;')
    for n in (1,2,4):
        dest=ROOT/(f'w{n}' if rows==1 else f'w{n}r2')
        dest.mkdir(exist_ok=True)
        (dest/'mmvq.cu').write_text(code.replace(anchor,
            f'        if (type == GGML_TYPE_Q8_0 && ncols_dst == 1) return {n};\n'+anchor))
        compile_args=[s.replace(obj,str(dest/'mmvq.o')) for s in args[:-1]]
        subprocess.run([*compile_args,'-I'+str(source.parent),dest/'mmvq.cu'],env=env,cwd=base,check=True)
        command=shlex.split(link.removeprefix(': && ').removesuffix(' && :'))
        command[command.index(obj)]=str(dest/'mmvq.o')
        tmp=dest/'libggml-hip.so.1.tmp'
        command[command.index('-o')+1]=str(tmp)
        subprocess.run(command,env=env,cwd=base,check=True)
        tmp.replace(dest/'libggml-hip.so.1')
        print('Built',n,flush=True)


if __name__=='__main__':build(int(sys.argv[1]) if len(sys.argv)>1 else 1)
