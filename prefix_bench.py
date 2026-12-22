"""Measure repeated and edited prompts on an already running Foundry server."""
import json
import time
from benchmark import request


def main():
    model = request('models')['data'][0]['id']
    for key, question in [('QZ-57192','code'), ('QZ-57192','code'),
                          ('QZ-57192','identifier'), ('BR-82914','identifier')]:
        text = (' ordinary'*2048 + f'\nThe violet ticket is {key}.\n' + ' ordinary'*2048
                + f'\nWhat is the violet ticket {question}? Reply only with its code.')
        start = time.monotonic()
        reply = request('chat/completions',dict(model=model, temperature=0, seed=42,
                        max_tokens=512, messages=[dict(role='user',content=text)]))
        choice = reply['choices'][0]
        ok = key in (choice['message'].get('content') or '') and choice['finish_reason']=='stop'
        print(json.dumps(dict(key=key, question=question, ok=ok, wall_s=time.monotonic()-start,
                              usage=reply['usage'], timings=reply.get('timings'))),flush=True)
        if not ok: raise SystemExit('Recall failed')


if __name__=='__main__': main()
