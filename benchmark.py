"""Check a running Foundry server on localhost:8081. Never execute model output."""
import json
from pathlib import Path
import time
import urllib.request
from prompts import tasks


def request(endpoint, body=None, timeout=600):
    data = None if body is None else json.dumps(body).encode()
    path = '/health' if endpoint == 'health' else '/v1/' + endpoint
    req = urllib.request.Request('http://127.0.0.1:8081' + path, data,
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def main():
    model = request('models')['data'][0]['id']
    print('Testing', model)
    prompt = ('Write a self-contained Python implementation of a text adventure game with at least '
              '12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete '
              'runnable code and unit tests.')
    results = []
    for task, text, expected in tasks + [('adventure', prompt, '')]:
        start = time.monotonic()
        reply = request('chat/completions', dict(model=model, temperature=0, seed=42,
                        max_tokens=1024, messages=[dict(role='user', content=text)]))
        elapsed = time.monotonic() - start
        choice = reply['choices'][0]
        content = choice['message'].get('content') or ''
        ok = (expected in ''.join(content.split()) and choice['finish_reason'] == 'stop') if expected else None
        rate = reply.get('timings', {}).get('predicted_per_second')
        count = reply['usage']['completion_tokens']
        row = dict(task=task, tokens=count, decode_tok_s=rate, wall_tok_s=round(count / elapsed, 2),
                   check=ok, finish=choice['finish_reason'])
        print(row, flush=True)
        results.append(row)
    dest = Path(__file__).resolve().parent / 'logs' / f'bench-{time.time_ns()}.json'
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(dict(model=model, results=results), indent=2))
    print(dest)
    if any(r['check'] is False for r in results):
        raise SystemExit('One or more short checks failed')


if __name__ == '__main__':
    main()
