"""Export fully measured launches separately from preflight/guard exclusions."""
import json
import sys
from pathlib import Path
from statistics import harmonic_mean

from stability05 import summarize


def extract(folder):
    row=json.loads((folder/'report.json').read_text())
    model,variant=row['model'],row['variant']
    if model not in ('compact','qwen38') or not variant.startswith(('k384-', 'r691-')):
        raise ValueError('Unexpected profile')
    if row.get('error'):
        log=(folder/'engine.log').read_text(errors='replace')
        if 'Board guard' in row['error']:
            reason='board guard'
        elif 'require the same K and V cache types' in log:
            reason='mixed cache unsupported'
        elif "unknown model architecture: 'qwen4exp-mtp'" in log:
            reason='installed qwen4exp-mtp assistant unsupported'
        else:
            raise ValueError(f'Inspect {folder} before excluding it')
        args=row['command']
        return dict(model=model,variant=variant,excluded=reason,completed=len(row['runs']),
                    cache=[args[args.index(flag)+1] for flag in ('-ctk','-ctv')])
    result=summarize(row,model,variant,1)
    if result['replies']!=5 or row['warm_coding']['tokens']!=1024:
        raise ValueError('Expected full warm-up and five changing replies')
    result['trend']=result.pop('memory_trend')['status']
    if model=='compact':
        result['layer_order']='last' if variant.startswith('k384-r691-') else 'first'
    result.update(rates=[x['decode'] for x in row['runs']],idle=row['idle'],
                  wall_tps=harmonic_mean(x['wall'] for x in row['runs']))
    return result


def report(logs):
    launches=[]
    seen=set()
    for log in logs:
        root=Path(Path(log).read_text().splitlines()[0]).resolve()
        paths=sorted(root.glob('*/report.json'))
        if root in seen or not paths:raise ValueError('Duplicate or missing series')
        seen.add(root)
        launches.extend(extract(p.parent) for p in paths)
    return dict(source_tip='e1581863dec104988a7136b022bbefe6bc4135af',context=32768,
                fit_target_mib=1536,launches=launches)


if __name__=='__main__':
    print(json.dumps(report(sys.argv[1:]),indent=2,allow_nan=False))
