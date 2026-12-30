"""Instrument Caldera DFlash2 window selection and actual committed solo windows."""
from dense_trial import base, src, Path, shutil, subprocess, apply
import argparse, hashlib


def replace(path, anchor, code):
    text = path.read_text()
    if text.count(anchor) != 1:
        raise ValueError(f'{path}: unexpected source')
    path.write_text('#include <cstdio>\n#include <cstdlib>\n' + text.replace(anchor, code))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('variant',nargs='?',default='draft115',choices=['draft115','draft115-tile4','draft115-tile4-groups32','draft115-tile4-groups48'])
    variant=parser.parse_args().variant
    dst = Path('build/b3-src')
    shutil.copytree(base/src, base/dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('bin', '__pycache__', '.git'))
    serve = base/dst/'src/models/qwen4exp/serve'
    for name,unit in [('tile4','kernels/dense_sk.cu'),('groups','decode/verify/record_moe.cpp')]:
        path=serve.parent/unit
        for option in variant.split('-'):
            if option.startswith(name):path.write_text(apply(path.read_text(),option))
        path.touch()
    anchor = 'while (T < cap && T - 1 < n && basalt::core::draft_keep(cum.table, chance, T - 1, threshold)) ++T;'
    replace(serve/'session.cpp', anchor, r'''
    static const int scale = std::getenv("RF_SCALE") ? std::atoi(std::getenv("RF_SCALE")) : 100;
    const float th = e_.df_on && scale != 100 && scale >= 60 && scale <= 150 ? threshold * (scale / 100.0f) : threshold;
    while (T < cap && T - 1 < n && basalt::core::draft_keep(cum.table, chance, T - 1, th)) ++T;
    if (e_.df_on && n > 0) {
        static thread_local unsigned calls=0, changed=0, selected=0;
        int ref=1;
        while (ref < cap && ref - 1 < n && basalt::core::draft_keep(cum.table, chance, ref - 1, threshold)) ++ref;
        ++calls; changed += ref != T; selected += T;
        if (calls % 64 == 0) if (const char* path=std::getenv("RF_DECISIONS")) {
            if (auto* f=std::fopen(path,"a")) {
                std::fprintf(f,"select %d %u %u %u\n", scale, calls, changed, selected); std::fclose(f);
            }
        }
    }''')
    anchor = 'if (solo_T_ > 1 && solo_own_) solo_cum_.observe(solo_conf_, solo_T_ - 1, keep - 1);'
    replace(serve/'solo.cpp', anchor, anchor + r'''
    if (df_on) {
        static thread_local unsigned windows=0, verified=0, kept=0;
        ++windows; verified += solo_T_; kept += keep;
        if (windows % 64 == 0) if (const char* path=std::getenv("RF_DECISIONS")) {
            if (auto* f=std::fopen(path,"a")) {
                std::fprintf(f,"commit %u %u %u\n", windows, verified, kept); std::fclose(f);
            }
        }
    }''')
    script = (base/'build-caldera').read_text().replace('cd "$(dirname "$0")"','')
    script = script.replace(str(src),str(dst)).replace('build/caldera','build/b3-bin')
    script = script.replace('logs/caldera-build','logs/b3-build').replace('basalt basalt-bench -j 5','basalt -j 4')
    subprocess.run(['bash'], input=script, text=True, cwd=base, check=True)
    binary=base/dst/'bin/basalt'
    saved=base.parents[1]/'Profiles/B/kernels'/variant
    saved.mkdir(parents=True,exist_ok=True)
    shutil.copy2(binary,saved/'basalt.next')
    (saved/'basalt.next').replace(saved/'basalt')
    print(variant, hashlib.sha256(binary.read_bytes()).hexdigest())
