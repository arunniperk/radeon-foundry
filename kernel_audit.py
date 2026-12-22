"""Inspect AMD code-object metadata. No GPU execution or driver changes."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FIELDS = ('name','vgpr_count','sgpr_count','vgpr_spill_count','sgpr_spill_count',
          'private_segment_fixed_size','group_segment_fixed_size','wavefront_size')


def kernels(text):
    for block in re.split(r'^  - \.',text,flags=re.M)[1:]:
        fields = dict(re.findall(r'^    \.(\w+):\s*([^\s]+)',block,re.M))
        if all(k in fields for k in FIELDS):
            yield {k:fields[k] if k=='name' else int(fields[k]) for k in FIELDS}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('objects',type=Path,nargs='*')
    parser.add_argument('--reader',type=Path,default=next(ROOT.glob('tools/hip/lib/python*/site-packages/_rocm_sdk_core/lib/llvm/bin/llvm-readobj'),None))
    args=parser.parse_args()
    files=args.objects or sorted(ROOT.glob('build/rdna4-amd-infer-*/engine/build/*.hsaco'))
    if not args.reader or not files: parser.error('Need ROCm LLVM and .hsaco files; install Inkling or specify --reader and files')
    for path in files:
        text=subprocess.check_output([args.reader,'--notes',path.resolve()],text=True)
        rows=list(kernels(text))
        if not rows or len(rows)!=len(re.findall(r'^    \.name:',text,re.M)):
            raise SystemExit(f'Missing or incomplete AMDGPU kernel metadata in {path}')
        for row in rows: print(json.dumps(dict(object=path.name,**row)))
        spilled=sum(bool(r['vgpr_spill_count'] or r['sgpr_spill_count']) for r in rows)
        print(f'{path.name}: {len(rows)} kernels, {spilled} with reported spills',file=sys.stderr)


if __name__=='__main__':main()
