"""Confirm nonempty generation and report a separate arithmetic check."""
import argparse
import json

from benchmark import request
from fetch import REFERENCES


def check(key):
    if request('models', timeout=10)['data'][0]['id'] != key:
        raise SystemExit('Unexpected server model on port 8081')
    reply = request('chat/completions', dict(model=key, temperature=0, seed=42,
                    max_tokens=32, messages=[dict(role='user', content='What is 2 + 2? Answer with just the number.')]), timeout=60)
    choice = reply['choices'][0]
    text = (choice['message'].get('content') or '').strip()
    tokens = reply['usage']['completion_tokens']
    if not text or tokens <= 0 or choice['finish_reason'] not in ('stop', 'length'):
        raise SystemExit('No usable completion')
    return dict(model=key, tokens=tokens, generation=True, exact_answer=text == '4',
                finish=choice['finish_reason'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=REFERENCES)
    print(json.dumps(check(parser.parse_args().key)))
