"""Summarize completed ie-bench.py runs, including failed or guarded trials."""
import json, sys
from pathlib import Path
from ie_python_check import check_python

print('spec                      checks  short   code  visible_chars  step   peak   context/prefill   extra')
for folder in sys.argv[1:]:
    for path in sorted(Path(folder).glob('*.json')):
        row = json.loads(path.read_text())
        answers = row['answers']
        for answer in answers:
            if answer['task']=='visible':
                reply=answer['reply']
                answer['ok']=reply['finish_reason']=='stop' and check_python(reply['message'].get('content') or '')
        usage = {a['task']:a['usage'] for a in answers}
        short = answers[:5]
        ms = sum(a['usage']['response_ms'] for a in short)
        rate = 1000*sum(a['usage']['completion_tokens'] for a in short)/ms if ms else 0
        code = usage.get('code',{})
        ctx = usage.get('context',{})
        visible = next((len(a['reply']['message'].get('content') or '') for a in answers if a['task']=='visible'), '-')
        extra = ' '.join(a['task']+('+' if a['ok'] else '-') for a in answers[5:] if a['ok'] is not None)
        print(f"{row['spec']:25} {sum(a['ok'] for a in short)}/5 {rate:8.1f} {code.get('response_token/s',0):6} {visible:>14} {code.get('mtp_tokens_per_step',0):5} {row['peak']:6} {ctx.get('prompt_tokens',0):8}/{ctx.get('prompt_token/s',0):5}    {extra}", 'VRAM guard' if row.get('guard') else '')
