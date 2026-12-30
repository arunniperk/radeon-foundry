"""Summarize completed glimmer-bench.py trials, excluding warm-up."""
import json, sys
from pathlib import Path

print('trial checks short_t/s code_t/s code_wall_t/s accepted_pct second_t/s deep_tokens peak_MiB board_W wall_tok/J recall_prefill_t/s')
for run in sys.argv[1:]:
    for path in sorted(Path(run).glob('*/recall.json')):
        data={f.stem:json.loads(f.read_text()) for f in path.parent.glob('*.json') if f.stem!='warmup'}
        short=[data[k]['usage'] for k in ('math','count','recall')]
        rate=sum(u['completion_tokens'] for u in short)/sum(u['completion_time'] for u in short)
        code=data['code']['usage']
        detail=code['completion_tokens_details']
        accepted=detail['accepted_prediction_tokens']
        total=accepted+detail['rejected_prediction_tokens']
        checks=[v['ok'] for k,v in data.items() if k not in ('code','second')]
        print(path.parent.name, f'{sum(checks)}/{len(checks)}', round(rate,2),code['completion_tokens_per_sec'],
              round(code['completion_tokens']/data['code']['seconds'],2),round(100*accepted/total,1) if total else '-',
              data.get('second',{}).get('usage',{}).get('completion_tokens_per_sec','-'),
              data.get('deep',{}).get('usage',{}).get('prompt_tokens','-'),max(v['peak_mib'] for v in data.values()),
              data['code'].get('board_w','-'),round(code['completion_tokens']/data['code']['seconds']/data['code']['board_w'],3) if data['code'].get('board_w') else '-',
              data['recall']['usage']['prompt_tokens_per_sec'])
