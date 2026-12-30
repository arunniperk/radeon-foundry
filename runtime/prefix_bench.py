"""Measure repeated and edited prompts on an already running Foundry server."""
import argparse
import json
import time
from benchmark import request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--half', type=int, choices=(2048, 6144, 10240), default=2048,
                        help='Repeated words before and after the edited key')
    half = parser.parse_args().half
    model = request('models')['data'][0]['id']
    for key, question in [('QZ-57192','code'), ('QZ-57192','code'),
                          ('QZ-57192','identifier'), ('BR-82914','identifier')]:
        text = (' ordinary'*half + f'\nThe violet ticket is {key}.\n' + ' ordinary'*half
                + f'\nWhat is the violet ticket {question}? Reply only with its code.')
        start = time.monotonic()
        reply = request('chat/completions',dict(model=model, temperature=0, seed=42,
                        max_tokens=512, messages=[dict(role='user',content=text)]))
        choice = reply['choices'][0]
        content = choice['message'].get('content') or ''
        other = 'BR-82914' if key == 'QZ-57192' else 'QZ-57192'
        ok = key in content and other not in content and choice['finish_reason']=='stop'
        print(json.dumps(dict(key=key, question=question, ok=ok, wall_s=time.monotonic()-start,
                              usage=reply['usage'], timings=reply.get('timings'))),flush=True)
        if not ok: raise SystemExit('Recall failed')


if __name__=='__main__': main()
