"""Build a public-safe report from completed local release checks, never from engine logs."""
import argparse
import json
from pathlib import Path
import math

from desktop_policy import EXPERIMENTAL
from context_evidence05 import validate
from stability05 import summarize

PROFILES = {'qwen38':'4-1536-0.4', 'inkling':'p65', 'glimmer':'15-tuned',
            'qwen4':'packed115', 'compact':'0-352-stock'}


def sustained(row):
    model=row['model']
    if any(row.get(k,{}).get('tokens')!=1024 for k in ('initial_coding','warm_coding')):
        raise ValueError('Missing matched coding warm-ups')
    profile=row.get('variant')
    data=summarize(row,model,profile if profile in ('restored05','fallback05') else PROFILES[model],90)
    if not (0<data['peak_mib']<=15850 and 0<data['hot_c']<100):
        raise ValueError('Invalid board sample')
    values=[r.get('client_vram_mib') for r in row['runs']]
    if all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in values):
        data['drm_end_mib']=[round(v,3) for v in values]
    data['warmup_count']=2
    data['reference_tps']=EXPERIMENTAL[model]
    data['vs_reference_pct']=round(100*(data['pooled_tps']/EXPERIMENTAL[model]-1),2)
    data['sustained_pass']=data['stable'] and data['pooled_tps']>=EXPERIMENTAL[model]
    return data


def launches(rows):
    expected=set(json.loads(Path(__file__).with_name('model_catalog05.json').read_text()))
    if len(rows)!=7 or {r['model'] for r in rows}!=expected:
        raise ValueError('Expected seven distinct runtime checks')
    clean=[]
    for r in rows:
        validate(r)
        if (r.get('ok') is not True or r.get('runtime_only') is not True or r.get('error')
                or r['window']!=32 or r['tokens']!=32768 or r['route']!='desktop' or r['policy']!='safe'
                or not 0<r['seconds']<600 or not 0<r['peak']<=15850 or not 0<r['hot']<100):
            raise ValueError('Unsafe or incomplete runtime check')
        clean.append({k:r[k] for k in ('model','window','tokens','policy','route','runtime_only','peak','hot','seconds','ok')})
    return clean


def desktop_checks(folder, coding):
    standard = launches([json.loads(line) for line in (folder/'standard.jsonl').read_text().splitlines()])
    routes = {'qwen4-35b':'RF HIP Direct','muse-glimmer-30b':'RF HIP Rapid'}
    selected = []
    for line in coding.read_text().splitlines():
        r=json.loads(line)
        if (r.get('ok') is not True or 'error' in r or r['tokens']!=32768 or r['window']!=32
                or r['model'] not in routes or routes.pop(r['model'])!=r['route'] or r['policy']!='opt-in'
                or not 0<r['seconds']<600 or not 0<r['peak']<=15850 or not 0<r['hot']<100):
            raise ValueError('Coding route check failed')
        selected.append({k:r[k] for k in ('model','route','window','tokens','peak','hot','seconds','ok')})
    clients=[]
    expected={'control-center','design-lab'}
    for line in (folder/'clients.log').read_text().splitlines():
        if not line.startswith('{"client":'): continue
        item=json.loads(line)
        if (item['client'] not in expected or item['answer']!=112 or item['unloaded'] is not True
                or not 0<item['peak_mib']<=15850 or not 0<item['hot_c']<100):
            raise ValueError('Client stream check failed')
        expected.remove(item['client'])
        clients.append({k:item[k] for k in ('client','answer','unloaded','peak_mib','hot_c')})
    if routes or expected:raise ValueError('Incomplete desktop checks')
    return dict(runtime=standard,coding=selected,streams=clients)


def attempts(rows):
    checks=[]
    skipped=0
    for row in rows:
        if (row.get('model')=='qwen4' and row.get('variant')==PROFILES['qwen4']
                and row.get('error')=='Qwen4 idle guard' and row.get('peak')==0
                and not row.get('runs')):
            skipped+=1
            continue
        checks.append(sustained(row))
    if {c['model'] for c in checks}!=set(PROFILES):
        raise ValueError('Incomplete five-model recheck')
    return checks,skipped


def collect(folder, runtime, tls, resume=()):
    paths=[p for d in (folder,*resume) for p in sorted(d.glob('*/report.json'))]
    if len(set(p.resolve() for p in paths))!=len(paths):
        raise ValueError('Duplicate run')
    checks,skipped=attempts(json.loads(p.read_text()) for p in paths)
    results=launches([json.loads(line) for line in runtime.read_text().splitlines()])
    relay=json.loads(tls.read_text())
    if (relay['models']!=7 or relay['model']!='qwen4-35b' or relay['window']!=32 or
            not 0<relay['peak_mib']<=15850 or not relay['packets']>0 or
            relay['exact'] is not True or relay['rejected']!=[404,409,409]):
        raise ValueError('Incomplete TLS check')
    return dict(runtime=results, sustained=checks, idle_guard_skips=skipped, loopback_tls={k:relay[k] for k in
        ('models','model','window','peak_mib','packets','exact','rejected')})


def table(report):
    names={'qwen4':'Qwen4','qwen38':'Qwen3.8','glimmer':'Muse','compact':'Mistral','inkling':'Inkling'}
    lines=['| Model | v0.3 tok/s | Sustained tok/s | Replies | Last vs first third | Peak MiB | Check |',
           '|---|---:|---:|---:|---:|---:|---|']
    for entry in report['sustained']:
        reasons=[]
        if entry['pooled_tps']<entry['reference_tps']:reasons.append('below v0.3')
        if entry['rate_change_pct'] < -5:reasons.append('slowdown')
        if entry['growth'] or not entry['memory_trend']['stable']:reasons.append('memory warning')
        if entry['sustained_pass'] != (not reasons):raise ValueError('Inconsistent verdict')
        lines.append(f"| {names[entry['model']]} | {entry['reference_tps']:.2f} | {entry['pooled_tps']:.2f} | "
                     f"{entry['replies']} | {entry['rate_change_pct']:+.2f}% | {entry['peak_mib']:,.0f} | "
                     f"{', '.join(reasons) or 'passed'} |")
    return '\n'.join(lines)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('folder','runtime','tls'):p.add_argument(name,type=Path)
    p.add_argument('--resume',type=Path,action='append',default=[])
    p.add_argument('--markdown',action='store_true')
    flags=vars(p.parse_args())
    markdown=flags.pop('markdown')
    evidence=collect(**flags)
    print(table(evidence) if markdown else json.dumps(evidence,indent=2,allow_nan=False))
