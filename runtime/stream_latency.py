"""Measure arrival of text chunks on a running local Foundry chat server."""
import json
import time
import urllib.request

from benchmark import request


def observe(lines, start, clock=time.monotonic):
    arrivals = []
    visible = []
    finish = None
    for line in lines:
        if not line.startswith(b'data:'):
            continue
        payload = line[5:].strip()
        if payload == b'[DONE]':
            break
        event = json.loads(payload)
        if 'error' in event:
            raise RuntimeError('Server reported a streaming error')
        for choice in event.get('choices', []):
            delta = choice.get('delta') or {}
            content = delta.get('content') or ''
            if content or delta.get('reasoning_content') or delta.get('reasoning'):
                arrivals.append((clock()-start)*1000)
                visible.append(content)
            finish = choice.get('finish_reason') or finish
    if finish != 'stop' or len(arrivals) < 2:
        raise ValueError('Need a completed response and two or more text chunks')
    return dict(first_chunk_ms=arrivals[0], second_gap_ms=arrivals[1]-arrivals[0],
                last_chunk_ms=arrivals[-1], chunks=len(arrivals)), ''.join(visible)


def probe(model, repetitions, code):
    text = ('The ledger contains ordinary records.\n'*repetitions +
            f'Approval number: {code}. Reply with just the approval number, no punctuation.')
    body = dict(model=model, temperature=0, seed=42, max_tokens=512, stream=True,
                messages=[dict(role='user', content=text)])
    req = urllib.request.Request('http://127.0.0.1:8081/v1/chat/completions',
                                 json.dumps(body).encode(), {'Content-Type':'application/json'})
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=600) as response:
        result, answer = observe(response, start)
    if answer.strip() != code:
        raise ValueError('Exact recall failed')
    return dict(lines=repetitions, **result)


if __name__ == '__main__':
    name = request('models')['data'][0]['id']
    for count, key in [(1, 'G972'), (480, 'K235'), (480, 'X637')]:
        print(json.dumps(probe(name, count, key)), flush=True)
