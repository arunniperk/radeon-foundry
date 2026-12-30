"""Offline comparison of guarded 32K replays. Only export aggregate measurements."""
import json
import sys
from pathlib import Path
from statistics import harmonic_mean

from final_screen import verify

TARGETS = dict(qwen38=85, bolt=95, qwen4=180, inkling=175, compact=85, glimmer=105, gemma=220)


def launch(data):
    model, variant = data['model'], data['variant']
    if model not in TARGETS or data['ctx'] != 32768 or data.get('error'):
        raise ValueError('Incomplete trial or wrong context')
    opts, args = data['options'], data['command']
    if model == 'qwen4':
        allowed = (opts.get('STQ_RESERVE') == '1536' and opts.get('WIDTH') == '8'
                   and opts.get('STQ_PLE') == 'direct' and opts.get('STQ_KV') == 'nvfp4'
                   and (variant, opts.get('RF_SCALE'), opts.get('RF_SAVED_KERNEL')) in [
                       ('packed', None, None), ('packed115', '115', 'draft115'),
                       ('tile32', '115', 'draft115-tile4-groups32')])
    elif model == 'inkling' and variant in ('depth7','p65'):
        allowed = args[-1] == {'depth7':'32:7:p0.7','p65':'32:6:p0.65'}[variant]
    else:
        allowed = verify(model, variant, data) == 'verified'
    if model == 'bolt':
        allowed &= args[args.index('--fit-target') + 1] == '1536'
        allowed &= args[args.index('-ub') + 1] == ('64' if variant.endswith('-ub64') else '128')
    if model == 'qwen38':
        allowed &= opts['QWEN38_RESERVE'] == '1536'
    if not allowed or not 0 < data['peak'] <= 15850 or not 0 < data['hot'] < 100:
        raise ValueError('Settings or telemetry mismatch')
    if data['check']['answer'].strip() not in ('112','112.'):
        raise ValueError('Failed arithmetic')
    runs = data['runs']
    if len(runs) != 3 or any(r['tokens'] != 1024 or not 0 < (r.get('decode') or 0) < 10000
                             or not 0 < (r.get('prompt') or 0) <= 31744 for r in runs):
        raise ValueError('Three complete 1,024-token outputs required')
    if 'warm_coding' in data and (data['warm_coding']['tokens'] != 1024 or
                                  data['warm_coding'].get('prompt') != runs[0]['prompt']):
        raise ValueError('Incomplete coding warm-up')
    return dict(model=model, variant=variant, idle=data['idle'], peak=data['peak'], hot=data['hot'],
                coding_warmup='warm_coding' in data,
                rates=[r['decode'] for r in runs], prompt=[r['prompt'] for r in runs])


def compare(rows, reverse=False):
    a,b,c,d = rows
    if (len({r['model'] for r in rows}) != 1 or len({p for r in rows for p in r['prompt']}) != 1
            or len({r['coding_warmup'] for r in rows}) != 1
            or a['variant'] != d['variant'] or b['variant'] != c['variant'] or a['variant'] == b['variant']):
        raise ValueError('Expected matched ABBA trials')
    def rate(*group):
        return harmonic_mean(v for r in group for v in r['rates'])
    if reverse:
        a,b,c,d = b,a,d,c
    ratios = [rate(b)/rate(a),rate(c)/rate(d)]
    matched = max(r['idle'] for r in rows)-min(r['idle'] for r in rows) <= 128
    return dict(model=a['model'],target=TARGETS[a['model']],control=rate(a,d),candidate=rate(b,c),
                 control_variant=a['variant'],candidate_variant=b['variant'],
                 changes_pct=[100*(x-1) for x in ratios],matched_idle=matched,
                 repeatable=matched and min(ratios) > 1.02, launches=rows)


def sustained(data):
    """Validate a single-server greedy speed check separately from paired replays."""
    runs, runtime = data['runs'], data['runtime']
    if (data['model'] != 'inkling' or data['variant'] != 'p65' or len(runs) < 3
            or not 90 <= data['duration'] <= 600 or runtime['stop_reason']
            or runtime['sustained_growth'] or data['check']['finish'] != 'stop'):
        raise ValueError('Incomplete or unsafe sustain check')
    for i in range(0, len(runs), 3):
        launch({**data, 'runs': runs[min(i,len(runs)-3):][:3]})
    return dict(model='inkling', variant='p65', ctx=data['ctx'], duration=data['duration'],
                peak=data['peak'], hot=data['hot'], caution=runtime['caution'],
                arithmetic_ok=True, tokens_per_reply=1024,
                rates=[r['decode'] for r in runs],
                decode=harmonic_mean(r['decode'] for r in runs),
                wall=harmonic_mean(r['wall'] for r in runs))


def standalone(log):
    lines = Path(log).read_text().splitlines()
    launches = []
    for i, part in enumerate(('\n' + '\n'.join(lines)).split('\nranking U\n')[1:]):
        folder = Path(lines[0]) / f'{i}-3:1:13824:32768'
        samples = json.loads((folder/'sensors.json').read_text())
        peak = max(s[1] for s in samples)
        hot = max(max(s[3:5]) for s in samples)
        rates = {}
        for line in (folder/'rates').read_text().splitlines():
            task, prompt, count, _, speed, _, _, experts, ctx = line.split()
            if task in ('adventure','sqlite'):
                if (count,experts,ctx) != ('1024','3702','32768') or not 0 < float(speed) < 10000:
                    raise ValueError('Invalid standalone run')
                rates[task] = float(speed)
        checks = ('count','python','math','recall','warm','exact')
        if not (0 < peak <= 15850 and 0 < hot < 100 and len(rates)==2 and
                all(name+' True' in part.splitlines() for name in checks)):
            raise ValueError('Incomplete or unsafe standalone launch')
        launches.append(dict(peak=peak, hot=hot, checks=len(checks), **rates))
    if len(launches) != 3:
        raise ValueError('Three Gemma launches required')
    return dict(model='gemma', target=TARGETS['gemma'], launches=launches,
                adventure=harmonic_mean(r['adventure'] for r in launches),
                sqlite=harmonic_mean(r['sqlite'] for r in launches))


if __name__ == '__main__':
    results=[]
    for log in sys.argv[1:]:
        if Path(log).name == 'gemma.log':
            results.append(standalone(log))
            continue
        folder=Path(Path(log).read_text().splitlines()[0])
        files=sorted(folder.glob('*/report.json'),key=lambda p:int(p.parent.name.rsplit('-',1)[1]))
        if Path(log).name == 'inkling-sustain.log' and len(files)==1:
            results.append(sustained(json.loads(files[0].read_text())))
            continue
        results.append(compare([launch(json.loads(f.read_text())) for f in files],
                               reverse=Path(log).stem.endswith('-reverse')))
    print(json.dumps(results,indent=2,allow_nan=False))
