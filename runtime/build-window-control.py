"""Relink the local HIP CLI with just the stock sliding window enabled."""
import os, shlex, subprocess
from pathlib import Path

root=Path(__file__).resolve().parents[3]
sdk=root/'build/rf-release-test/tools/python'
build=root/'Profiles/B/kvmem/hip'
src=build.parent/'src/tools/llama-kvmem-cli.cpp'
text=src.read_text()
needle='ctx_params.n_seq_max = 1;'
if text.count(needle)!=1:raise ValueError('Unexpected source version')
out=build/'native-window.cpp'
out.write_text(text.replace(needle,needle+'\n    ctx_params.swa_full = false;'))
steps=subprocess.check_output([sdk/'bin/ninja','-t','commands','llama-kvmem-cli'],cwd=build,env=dict(os.environ,PYTHONPATH=str(sdk)),text=True)
obj='CMakeFiles/llama-kvmem-cli.dir/tools/llama-kvmem-cli.cpp.o'
compile_step,link_step=[line for line in steps.splitlines() if obj in line]
cmd=shlex.split(compile_step.replace(obj,'native-window.o').replace(str(src),str(out)))
subprocess.run([*cmd,'-I'+str(src.parent)],check=True,cwd=build)
link=link_step.split(' && ')[1].replace(obj,'native-window.o').replace('bin/llama-kvmem-cli','bin/native-window').replace('CMakeFiles/llama-kvmem-cli.dir/link.d','native-window-link.d')
subprocess.run(shlex.split(link),check=True,cwd=build)
