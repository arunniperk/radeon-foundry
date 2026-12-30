"""Final 32K serving check. Run only after the matching screen, one GPU at a time."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess

from replay05 import CANDIDATES, command, settings_ok
from runtime115 import Guard


def memory_trend(runs):
    """Compare like phases across requests, independent of the launch guard.

    Diagnostic tolerances in MiB, not changes to board or promotion limits.
    Require five replies, each with both boundaries and >=3 periodic samples.
    """
    windows = [run.get('memory') for run in runs]
    result = dict(status='insufficient', replies=len(windows), stable=False)
    if any(w is None for w in windows):
        return result
    for w in windows:
        Guard().sample(w['peak_used_mib'], w['min_available_ram_mib'],
                       w['peak_junction_c'], w['peak_memory_c'])
        if (w['stop_reason'] is not None or type(w['samples']) is not int
                or type(w['sustained_growth']) is not bool
                or any(type(w[k]) not in (int, float) or not 0 < w['min_used_mib'] <= w[k] <= w['peak_used_mib']
                       for k in ('min_used_mib', 'start_used_mib', 'last_used_mib'))):
            raise ValueError('Invalid reply telemetry')
    if len(windows) < 5 or min(w['samples'] for w in windows) < 5:
        return result

    # Median thirds resist isolated excursions. Also inspect endpoints, the
    # second half and small persistent increases that fit within the noise band.
    n = max(2, len(windows)//3)
    phases = {}
    for phase in ('start', 'min', 'last', 'peak'):
        values = [w[phase+'_used_mib'] for w in windows]
        net = values[-1]-values[0]
        early = statistics.median(values[:n])
        middle = statistics.median(values[n:-n])
        late = statistics.median(values[-n:])
        shift = late-early
        tail = values[-1]-values[len(values)//2]
        span = max(values)-min(values)
        rising = (net > 1 and tail > 0 and
                  (all(a <= b for a,b in zip(values,values[1:])) or
                   (early < middle < late and shift > 1)))
        phases[phase] = dict(net_mib=net, median_shift_mib=shift, tail_mib=tail,
                             span_mib=span, growth=rising or min(net, shift, tail) > 8,
                             uncertain=max(net, shift, tail) > 8 or span > 32)
    flagged = [w for w in windows if w['sustained_growth']]
    retained = windows[-1]['last_used_mib']-windows[0]['start_used_mib']
    if any(phases[k]['growth'] for k in ('start', 'min', 'last')):
        status = 'cross_request_growth'
    elif (retained > 8 or phases['peak']['growth'] or any(p['uncertain'] for p in phases.values())
          or any(w['last_used_mib'] > w['start_used_mib']+8 or
                 w['peak_used_mib']-w['last_used_mib'] < w['largest_rise_mib']-1 or
                 w['peak_used_mib'] <= w['last_used_mib'] for w in flagged)):
        status = 'inconclusive'
    else:
        status = 'transient' if flagged else 'bounded'
    result.update(status=status, stable=status in ('bounded', 'transient'),
                  phases=phases, retained_mib=retained, flagged_replies=len(flagged))
    return result


def summarize(row, model, variant, minimum):
    if (row.get('error') or row['model'] != model or row['variant'] != variant
            or row['k'] != 32 or row['ctx'] != 32768 or not settings_ok(model,variant,row)):
        raise ValueError('Unexpected launch')
    for part in ('runtime','steady'):
        s = row[part]
        Guard().sample(s['peak_used_mib'],s['min_available_ram_mib'],s['peak_junction_c'],s['peak_memory_c'])
        if type(s['samples']) is not int or s['samples'] < minimum or s['stop_reason'] is not None:
            raise ValueError('Incomplete monitoring')
    if (row['check']['finish'] != 'stop' or row['check']['answer'].strip() not in ('112','112.')
            or not minimum <= row['duration'] < 585 or len(row['runs']) < 3):
        raise ValueError('Insufficient duration, generations or accuracy')
    rates=[]
    for r in row['runs']:
        if r['tokens'] != 1024 or not 0 < r['decode'] < 10000:
            raise ValueError('Incomplete generation')
        rates.append(r['decode'])
    n=max(1,len(rates)//3)
    delta=100*(statistics.harmonic_mean(rates[-n:])/statistics.harmonic_mean(rates[:n])-1)
    trend=memory_trend(row['runs'])
    growth=row['steady']['sustained_growth']
    if type(growth) is not bool:
        raise ValueError('Invalid steady growth flag')
    return dict(model=model,variant=variant,tokens_per_reply=1024,replies=len(rates),
                pooled_tps=statistics.harmonic_mean(rates),seconds=row['duration'],
                peak_mib=row['runtime']['peak_used_mib'],hot_c=row['hot'],
                rate_change_pct=delta,growth=growth,memory_trend=trend,
                stable=delta>=-5 and not growth and trend['stable'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('models',nargs='+',choices=list(CANDIDATES))
    p.add_argument('--folder',required=True,type=Path)
    p.add_argument('--seconds',type=int,default=90,choices=range(60,361),metavar='60..360')
    p.add_argument('--run',action='store_true')
    a=p.parse_args()
    for model in a.models:
        folder=a.folder.resolve()/('sustain-'+model)
        screen=a.folder/f'replay-{model}'/f'{model}.json'
        if model=='cascade':
            # Requires explicit experimental policy and the quality/confirmation gates.
            if os.environ.get('RF_CORE_POLICY')!='experimental':
                p.error('Cascade requires explicit experimental policy')
            variant='val-capped'
        else:
            result=json.loads(screen.read_text())
            if result['model']!=model or result['candidate']!=CANDIDATES[model]:
                p.error('Stale screening file')
            variant=CANDIDATES[model] if result['repeatable'] and result.get('meets_v03') is True else 'desktop'
        print(model,variant,flush=True)
        if not a.run:continue
        folder.mkdir(mode=0o700)
        env=dict(os.environ,RF_SOAK=str(a.seconds),RF_DEV_OUTPUT=str(folder),RF_WARM_CODING='1',
                 RF_TEXT_CHECKS='0',RF_RECHECK='0')
        subprocess.run(command(model,variant),check=True,env=env)
        path,=folder.glob('ctx-*/*/report.json')
        out=summarize(json.loads(path.read_text()),model,variant,a.seconds)
        (folder/'summary.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
        print(out,flush=True)


if __name__=='__main__':main()
