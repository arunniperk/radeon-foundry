"""Review local reference reports, without loading a model or contacting a server."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

from adaptive import LAYERS
from adaptive_run import eligible
from community_test import TIERS
from fetch import records
from gpu_inventory import FAMILY
from stability import trends


def require(ok, field):
    if not ok:
        raise ValueError('Invalid ' + field)


def fields(obj, required, optional=''):
    keys = set(required.split())
    require(isinstance(obj, dict) and keys <= obj.keys() <= keys.union(optional.split()), 'fields')


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'duplicate JSON keys')
    return result


def number(value, low=0, high=1e9):
    require(type(value) in (int, float) and low <= value <= high and math.isfinite(value), 'measurement')
    return value


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, 'integer')
    return value


def digest(value):
    require(re.fullmatch('[0-9a-f]{64}', value) and len(set(value)) > 1, 'SHA-256')


def fixed(d):
    fields(d, 'protocol tier model model_sha256 hardware engine_sha256 external_server median_decode_tps runs')
    key, count, _ = TIERS[d['tier']]
    digest(d['engine_sha256'])
    require(type(d['external_server']) is bool and key == d['model'], 'fixed settings')
    rows = d['runs']
    require(isinstance(rows, list) and len(rows) == count, 'launch count')
    for r in rows:
        fields(r, 'layers predicted_ms predicted_n decode_tps prompt_ms prompt_n exact_answer')
        integer(r['layers'], LAYERS[key], LAYERS[key])
        integer(r['predicted_n'], 512, 512)
        integer(r['prompt_n'], 1, 4096-512)
        number(r['prompt_ms'], .001)
        rate = round(512000 / number(r['predicted_ms'], .001), 3)
        require(number(r['decode_tps'], .001) == rate and type(r['exact_answer']) is bool, 'decode or answer')
    require(len({r['prompt_n'] for r in rows}) == 1, 'prompt lengths')
    require(len({(r['predicted_ms'],r['prompt_ms']) for r in rows}) == count, 'repeated launch timings')
    require(statistics.median(r['decode_tps'] for r in rows) == number(d['median_decode_tps']), 'median')
    if count < 3 or not all(r['exact_answer'] for r in rows):
        return 'diagnostic only'
    return 'fixed HIP · manual review required'


SENSORS = 'vram_mib edge_c mem_c junction_c gpu_pct memory_pct watts clock_mhz temp1_c temp2_c temp3_c'


def adaptive(d):
    fields(d, 'protocol tier model model_sha256 hardware shared mobile engine_sha256 attempts status requested_minutes selected median_decode_tps')
    require(d['status'] == 'passed' and all(type(d[k]) is bool for k in ('shared','mobile')), 'status')
    engines = d['engine_sha256']
    fields(engines, '', 'ROCm0 Vulkan0')
    for value in engines.values():
        digest(value)
    minutes = integer(d['requested_minutes'], 0, 60)
    require((d['tier'] == 'stability' and minutes in (15,30,60)) or
            (d['tier'] == 'optimized' and minutes == 0), 'duration')
    attempts = d['attempts']
    require(isinstance(attempts, list) and 1 <= len(attempts) <= 10, 'attempt count')
    require(len(engines)>0, 'engines')
    candidates = []
    for i, a in enumerate(attempts):
        cfg = a['config']
        fields(cfg, 'model context batch ubatch layers fa device')
        require(cfg['model'] == d['model'] and cfg['device'] in engines and cfg['fa'] in ('on','off'), 'profile')
        integer(cfg['layers'], 1, LAYERS[d['model']])
        for k, options in [('context',(2048,4096)), ('batch',(256,512,2048)), ('ubatch',(64,128,256,512))]:
            require(type(cfg[k]) is int and cfg[k] in options, 'batch or context')
        require(cfg['ubatch'] <= cfg['batch'] <= cfg['context'], 'batch limits')
        sustained = minutes and i == len(attempts)-1
        if 'error' in a:
            fields(a, 'config error')
            require(not sustained and a['error'] in ('TimeoutError','AllocationFailure','RuntimeError','OSError',
                    'URLError','HTTPError','ValueError','ConnectionResetError','RemoteDisconnected'), 'failure')
            continue
        fields(a, 'config exact_number recall recall_final duration_s completions consistent median_decode_tps trends telemetry runs eligible')
        require(type(a['exact_number']) is bool, 'arithmetic')
        for check in (a['recall'],a['recall_final']):
            fields(check, 'recall prompt_tokens')
            require(type(check['recall']) is bool, 'recall')
            integer(check['prompt_tokens'], cfg['context']//2, cfg['context']-32)
        rows = a['runs']
        n = integer(a['completions'], 3, 100000)
        require(isinstance(rows,list) and len(rows) == n and (sustained or n == 3), 'sample count')
        duration = number(a['duration_s'], minutes*60 if sustained else .001)
        for row in rows:
            fields(row, 'first_text_ms prompt_tps decode_tps consistent vram_mib', SENSORS)
            require(type(row['consistent']) is bool, 'consistency flag')
            for k,v in row.items():
                if k != 'consistent':
                    number(v, .001 if k in ('decode_tps','prompt_tps') else 0, 100 if k.endswith('_pct') else 1e9)
        require(sum(512/r['decode_tps'] for r in rows) <= duration*1.01+.02, 'elapsed time')
        require(integer(a['consistent'],1,n) == sum(r['consistent'] for r in rows), 'consistency')
        require(number(a['median_decode_tps']) == statistics.median(r['decode_tps'] for r in rows), 'adaptive median')
        require(a['trends'] == trends(rows) and a['eligible'] is eligible(a), 'stability assessment')
        metrics = a['telemetry']
        fields(metrics, 'vram_mib', SENSORS+' board_joules output_tokens_per_joule')
        for k in set(metrics).intersection(SENSORS.split()):
            fields(metrics[k], 'mean peak')
            number(metrics[k]['mean'], 0, number(metrics[k]['peak']))
        require(metrics['vram_mib']['peak'] <= d['hardware']['vram_mib']+1, 'VRAM')
        if 'board_joules' in metrics or 'output_tokens_per_joule' in metrics:
            energy = number(metrics['board_joules'], .01)
            require(abs(number(metrics['output_tokens_per_joule'])-512*n/energy) <= .001+512*n*.01/energy**2, 'efficiency')
        if not sustained and a['eligible']:
            candidates.append(a)
    require(candidates, 'screening results')
    winner = attempts[-1] if minutes else max(candidates,key=lambda a:(a['config']['context'],a['median_decode_tps']))
    require(winner['eligible'] and d['selected'] == winner['config'] and
            number(d['median_decode_tps']) == winner['median_decode_tps'], 'selected result')
    return 'adaptive · unranked'


def review(d, seen):
    hw = d['hardware']
    fields(hw, 'gfx family device_id revision vram_mib active_display')
    require(hw['family'] == FAMILY[hw['gfx']] and type(hw['active_display']) in (bool,type(None)), 'GPU')
    integer(hw['vram_mib'], 1, 1048576)
    require(re.fullmatch('0x[0-9a-f]{4}',hw['device_id']) and re.fullmatch('0x[0-9a-f]{2}',hw['revision']), 'PCI fields')
    require(d['model'] in LAYERS, 'model')
    (_, expected, _), = records('reference', d['model'])
    require(d['model_sha256'] == expected, 'model hash')
    validate = {'rf-reference-512-v1':fixed,'rf-adaptive-v1':adaptive}[d['protocol']]
    label = validate(d)
    if 'runs' in d:
        # Fixed launches are independent. Reordering or reformatting the
        # same timing pairs must not create a new submission.
        measurements = sorted((float(r['predicted_ms']), float(r['prompt_ms'])) for r in d['runs'])
    else:
        measurements = [a['runs'] for a in d['attempts'] if 'runs' in a]
    signature = hashlib.sha256(json.dumps(measurements,sort_keys=True,allow_nan=False).encode()).hexdigest()
    require(signature not in seen, 'duplicate measurements')
    seen.add(signature)
    return f"{d['tier']} · {d['model']} · {hw['gfx']} · {d['median_decode_tps']:.2f} tok/s · {label} · {signature}"


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    args = parser.parse_args()
    seen = set()
    for index, path in enumerate(args.reports,1):
        try:
            require(path.is_file() and path.stat().st_size <= 16*1024*1024, 'file size')
            print(review(json.loads(path.read_text(encoding='utf8'),object_pairs_hook=unique),seen))
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError,RecursionError):
            parser.error(f'Report {index} rejected: check schema, measurements, status and duplicates.')
