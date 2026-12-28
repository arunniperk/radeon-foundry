"""Build isolated single-variable Qwen4 projection trials from the pinned checkout."""
from pathlib import Path
import argparse
import hashlib
import shutil
import subprocess

base = Path(__file__).resolve().parents[1] / 'rf-final-validation'
src = Path('src/caldera-f2e975e75c55c5888cceed6604e79fa7086ad757')
dst = Path('build/dense4-src')
changes = {
    'dense4': ('constexpr int kRowsPerCta = 8;', 'constexpr int kRowsPerCta = 4;'),
    'tile4': ('constexpr int TB = (T > 4 && CH > 4) ? 4 : T;',
              'constexpr int TB = T > 4 ? 4 : T;'),
    'cached': ('wv[c] = dense_stream16(wr4 + c * 32 + lane);',
               'wv[c] = wr4[c * 32 + lane];'),
}
group_anchor = '(const float*) v_.nat_xq_, v_.hit_scratch_, dst_buf, cs, gy);'
for cap in (32, 48):
    changes[f'groups{cap}'] = (group_anchor, group_anchor.replace('gy);', f'gy == 0 ? {cap} : gy);'))


def apply(text, variant):
    old, new = changes[variant]
    if text.count(old) != 1:
        raise ValueError(f'Expected one source match for {variant}, got {text.count(old)}')
    return text.replace(old, new)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant', nargs='?', choices=[*changes,'tile4-groups32','tile4-groups48'], default='dense4')
    variant = parser.parse_args().variant
    shutil.copytree(base/src, base/dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('bin', '__pycache__', '.git'))
    for name in variant.split('-'):
        unit = ('decode/verify/record_moe.cpp' if name.startswith('groups') else 'kernels/dense_sk.cu')
        kernel = base/dst/'src/models/qwen4exp'/unit
        kernel.write_text(apply(kernel.read_text(), name))
    # copytree preserves upstream timestamps, including for a reverted experiment.
    for path in ('kernels/dense_sk.cu', 'decode/verify/record_moe.cpp'):
        (base/dst/'src/models/qwen4exp'/path).touch()
    script = (base/'build-caldera').read_text().replace('cd "$(dirname "$0")"','')
    script = script.replace(str(src),str(dst)).replace('build/caldera','build/dense4-bin')
    script = script.replace('logs/caldera-build','logs/dense4-build').replace('basalt basalt-bench -j 5','basalt -j 4')
    subprocess.run(['bash'], input=script, text=True, cwd=base, check=True)
    binary = base/dst/'bin/basalt'
    saved = base.parents[1]/'Profiles/B/kernels'/variant
    saved.mkdir(parents=True, exist_ok=True)
    shutil.copy2(binary,saved/'basalt.next')
    (saved/'basalt.next').replace(saved/'basalt')
    print(variant, hashlib.sha256(binary.read_bytes()).hexdigest())
