"""Rebuild only the two affected objects into a private libllama overlay."""
import os,shlex,subprocess
from kvmem_probe import ROOT,LAB
sdk=ROOT/'build/rf-release-test/tools/python'
os.chdir(LAB/'hip')
dest=LAB/'bolt';dest.mkdir(exist_ok=True)
commands=subprocess.check_output([sdk/'bin/ninja','-t','commands','llama'],env=dict(os.environ,PYTHONPATH=str(sdk)),text=True).splitlines()
src=LAB/'src/src/adapter';hybrid='llama-memory-kvmem-hybrid.cpp'
predicate='((model.arch != LLM_ARCH_NEMOTRON_H_MOE && model.arch != LLM_ARCH_NEMOTRON_H) || model.hparams.n_ff(il) == 0)'
body=(src/hybrid).read_text().replace('model.hparams.n_layer() &&','model.hparams.n_layer() && '+predicate+' &&')
assert body.count(predicate)==2
(dest/hybrid).write_text(body)
link,=[line.split(' && ')[1] for line in commands if ' -o bin/libllama.so.' in line]
for name in ['llama-memory-kvmem.cpp','unity_11_cxx.cxx']:
    cmd,=[shlex.split(c) for c in commands if c.endswith('/'+name)]
    old=cmd[-1];text=open(old).read()
    if name.endswith('.cxx'):
        assert str(src/hybrid) in text
        text=text.replace(str(src/hybrid),str(dest/hybrid))
    else:
        text=text.replace('if (!model.hparams.is_recr(il)', 'if ('+predicate+' && !model.hparams.is_recr(il)')
        assert text.count(predicate)==3
    (dest/name).write_text(text);cmd[-1]=str(dest/name)
    obj=cmd[cmd.index('-o')+1];new=str(dest/(name+'.o'));assert obj in link
    link=link.replace(obj,new);cmd[cmd.index('-o')+1]=new
    if '-MF' in cmd:cmd[cmd.index('-MF')+1]=new+'.d'
    subprocess.run(cmd,check=True)
cmd=shlex.split(link);cmd[cmd.index('-o')+1]=str(dest/'libllama.so.1')
subprocess.run(cmd,check=True)
