"""Relink the solo draft-window selector. Never relax target verification."""
import os,shlex,subprocess
from pathlib import Path

def transform(text):
    anchor='while (T < cap && T - 1 < n && basalt::core::draft_keep(cum.table, chance, T - 1, threshold)) ++T;'
    if text.count(anchor)!=1:raise ValueError('Unexpected selector source')
    return '#include <cstdio>\n#include <cstdlib>\n'+text.replace(anchor,r'''
    static const int pct = std::getenv("RF_THRESHOLD05") ? std::atoi(std::getenv("RF_THRESHOLD05")) : 100;
    const float adjusted = e_.df_on && pct>=70 && pct<=140 ? threshold * (pct / 100.f) : threshold;
    while (T < cap && T - 1 < n && basalt::core::draft_keep(cum.table, chance, T - 1, adjusted)) ++T;
    if (e_.df_on && n > 0) {
        static thread_local unsigned calls=0, changed=0;
        int ref=1;
        while (ref < cap && ref - 1 < n && basalt::core::draft_keep(cum.table, chance, ref - 1, threshold)) ++ref;
        changed += ref!=T;
        if (++calls%256==0) std::fprintf(stderr,"RF_THRESHOLD05 %d %u %u\n",pct,calls,changed);
    }''')

def graph_trace(text):
    anchor='graphs_.emplace(key, std::move(gr));'
    if text.count(anchor)!=1:raise ValueError('Unexpected graph source')
    return '#include <cstdio>\n'+text.replace(anchor,anchor+r'''
    std::fprintf(stderr,"RF_GRAPH05 %zu %lld %d %d %d\n",graphs_.size(),(long long)keys,head,rows,(int)tree);''')

def flat_only(text):
    for name in ('supported','cow_supported'):
        anchor='bool '+name+'() {'
        if text.count(anchor)!=2:raise ValueError('Unknown VMM implementation')
        text=text.replace(anchor,anchor+'\n    return false;',1)
    return text

def build(graph=False,flat=False):
    root=Path(__file__).resolve().parents[3]
    path=root/'Profiles/C/tempest'
    src=path/'src/src/models'/('museglimmer/session_forward.cpp' if graph else 'qwen4exp/serve/session.cpp')
    dst=path/('graph' if graph else 'selection');dst.mkdir(exist_ok=True)
    if flat:
        src=path/'src/src/core/vmm.cpp'
        dst=path/'flat';dst.mkdir(exist_ok=True)
    ninja=root/'build/rf-release-test/tools/python/bin/ninja'
    commands=subprocess.check_output([ninja,'-t','commands','basalt'],cwd=path/'hip',text=True,
        env=dict(os.environ,PYTHONPATH=str(ninja.parents[1]))).splitlines()
    compile_line,=[s for s in commands if s.endswith(' '+str(src))]
    cpp=dst/src.name;cpp.write_text((flat_only if flat else graph_trace if graph else transform)(src.read_text()))
    obj=dst/'session.o'
    cmd=shlex.split(compile_line)
    cmd=cmd[:cmd.index('-MD')]+['-I'+str(src.parent),'-c',str(cpp),'-o',str(obj)]
    subprocess.run(cmd,cwd=path/'hip',check=True)
    link=shlex.split(commands[-1].split(' && ')[1])
    link[link.index('-o')+1]=str(dst/'tempest')
    link.insert(link.index('libcore.a' if flat else 'libmodel_museglimmer.a' if graph else 'libmodel_qwen4exp.a'),str(obj))
    subprocess.run(link,cwd=path/'hip',check=True)

if __name__=='__main__':
    import sys
    build(sys.argv[1:]==['--graph'],sys.argv[1:]==['--flat'])
