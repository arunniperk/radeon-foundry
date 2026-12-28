"""Export only completed Profile B screens. No prompt text or generated code."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'Profiles/B'
TASKS = ('trace', 'code', 'order', 'number', 'ledger', 'vision')


def screen(folder, label, control=False):
    def read(name):
        return json.loads((folder / (name + '.json')).read_text())

    if (folder / 'cutoff').exists() or list(folder.glob('*.guard')):
        raise ValueError('board guard')
    if control:
        if (folder / 'exit-code').read_text().strip() != '0':
            raise ValueError('control incomplete')
    else:
        board = read('board')
        if not (0 < board['peak'] <= 15850 and 0 < board['hot'] < 100):
            raise ValueError('board guard')
    warm = read('warm')
    correct = warm['choices'][0]['message']['content'].strip() == '112' if control else warm['valid']
    if not correct:
        raise ValueError('warmup')
    rates = []
    for name in ('adventure', 'sqlite'):
        data = read(name)
        if control:
            n = data['usage']['completion_tokens']
            rate = data['timings']['predicted_per_second']
        else:
            n = data['tokens']
            rate = float(data['stats']['decode_tps'])
        if n != 1024 or not math.isfinite(rate) or rate <= 0:
            raise ValueError('invalid timed request')
        rates.append(rate)
    strict = None
    if (folder/'trace.json').exists() or control:
        strict = sum(read(task)['ok' if control else 'valid'] is True for task in TASKS)
        if read('ledger')['prompt'] < 28000:
            raise ValueError('short retrieval')
    return dict(label=label, run=folder.name, adventure=rates[0], sqlite=rates[1],
                combined=round(2 / sum(1/x for x in rates), 2), strict=strict,
                peak=None if control else round(board['peak']))


def main():
    logs = ROOT/'octa'
    names = {'caldera-control':'Caldera STQ • DFlash2-8'}
    for key, label in [('e8p12','E8P12'),('fast_mix-safe','Fast Mix')]:
        for depth in (2,3,4):
            names[f'{key}-{depth}'] = f'{label} • MTP-{depth}'
    names.update({f'e8p12-test-{k}':f'E8P12 • {label}' for k,label in
                  [('plain','repeat'),('lookup','lookup'),('confidence','confidence'),('both','combined'),('single','MTP-1')]})
    results=[]
    for key, label in names.items():
        log=logs/(key+'.log')
        if not log.exists():
            continue
        try:
            run=ROOT/'runs'/Path(log.read_text().splitlines()[0]).name
            results.append(screen(run,label,key=='caldera-control'))
        except (IndexError, KeyError, OSError, ValueError, TypeError) as exc:
            print('Excluded',key,str(exc))
    if not results or results[0]['label'] != names['caldera-control']:
        raise ValueError('missing valid control')
    target=ROOT/'octa-screen.json'
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(results,indent=2)+'\n')
    tmp.replace(target)
    for r in results:
        print(r['label'],r['adventure'],r['sqlite'],r['combined'],r['strict'])


if __name__=='__main__':
    main()
