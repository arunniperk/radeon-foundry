"""Whitelist synthetic benchmark measurements. Never export raw chats or launch environments."""
import json
import sys
from pathlib import Path


def measurement(data):
    if 'quality' in data:
        q = data['quality']['ledger']
        if data.get('error') or data['ctx'] != 32768 or not 28000 <= q['prompt'] < data['ctx']:
            raise ValueError('Wrong context or underfilled ledger')
        row = dict(engine='native', model=data['model'], variant=data['variant'],
                   prompt=q['prompt'], seconds=q['seconds'], exact=q['exact'],
                   generated=q['tokens'], peak_mib=data['peak'], hottest_c=data['hot'])
        if q.get('decode'):
            row['reported_decode_tps'] = float(q['decode'])
    else:
        poly = 'completed' in data
        if not data.get('completed' if poly else 'verified') or data['status'] != 0:
            raise ValueError('No completed measurement')
        row = dict(engine='poly' if poly else 'llama', model=data['model'],
                   budget=data['budget'], prompt=int(data['prompt'] if poly else data['STAGE_prefill_n']),
                   peak_mib=round(data['peak_used_mib'], 2), exact=data['exact'],
                   hottest_c=max(data['peak_memory_c'],data['peak_junction_c']))
        if poly:
            row['prompt_ms'] = float(data['timing'][2])
            if data['budget'] and row['prompt']>data['budget']:
                metrics=data['metrics']
                if not (any('KVMEM_QUERY source=' in line and 'recall=1' in line for line in metrics)
                        and any('kv_rows=4096 kv_capacity=5120' in line for line in metrics)
                        and any('KVMEM_HOST host_mib=4096 disk_mib=0' in line for line in metrics)):
                    raise ValueError('Missing evidence of managed recall')
            if data.get('decode_tps'):
                if data['timing'][0]!='192' or (data['budget'] and not data['managed_verified']):
                    raise ValueError('Incomplete decode trial')
                row.update(decode_ms=float(data['timing'][3]),generated=192)
        else:
            row.update(launch_seconds=data['elapsed'],host_bytes=data.get('STORAGE_host_bytes',0))
    if not (0 < row['peak_mib'] <= 15850 and 0 < row['hottest_c'] < 100):
        raise ValueError('Unqualified telemetry')
    return row


def paired_decode(rows):
    """Pool equal-length outputs; require the same prefix length and balanced order."""
    if len(rows) != 4 or len({(r['model'], r['prompt']) for r in rows}) != 1:
        raise ValueError('Need four matched runs')
    order = [r['budget'] for r in rows]
    if order not in ([0,4096,4096,0], [4096,0,0,4096]):
        raise ValueError('Unbalanced order')
    if any(r['engine'] != 'poly' or r['generated'] != 192 or not 0 < r['decode_ms'] < 600000 for r in rows):
        raise ValueError('Invalid generation record')
    def rate(group, budget):
        times = [r['decode_ms'] for r in group if r['budget'] == budget]
        return 191000 * len(times) / sum(times)
    def delta(group):
        return 100 * (rate(group,4096) / rate(group,0) - 1)
    return dict(native=rate(rows,0), managed=rate(rows,4096), pooled_pct=delta(rows),
                pairs_pct=[delta(rows[:2]),delta(rows[2:])])


if __name__ == '__main__':
    files = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    if not files or len(files)!=len(set(files)):
        raise SystemExit('Supply unique result.json or report.json paths')
    print(json.dumps([measurement(json.loads(f.read_text())) for f in files],indent=2,allow_nan=False))
