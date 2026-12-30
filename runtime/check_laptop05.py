"""Opt-in TLS streaming smoke on a private, temporary RF Core instance."""
import http.client
import json
import os
import signal
import ssl
import sys
from pathlib import Path
from unittest.mock import patch

import laptop_api as api
from test_laptop05 import Laptop


def run(fixture):
    os.environ.update(RF_STATE_DIR=str(fixture.service.parent), RF_AUTO_RESOURCES='1', RF_CORE_POLICY='safe')
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'rf-core/desktop/service'))
    import foundry as f
    f.pool = f.Pool()
    fixture.addCleanup(f.pool.stop)
    core = f.ThreadingHTTPServer(('127.0.0.1', 0), f.Handler)
    fixture.serve(core)
    server = api.Server
    with patch.object(api, 'Server', lambda addr, cls: server(('127.0.0.1', 0), cls)):
        relay = api.make_server()
    relay.upstream = core.server_port
    fixture.serve(relay)
    tls = ssl.create_default_context(cafile=str(fixture.root/'desktop.crt'))

    def request(path, body=None, expected=200):
        client = http.client.HTTPSConnection(*relay.server_address, context=tls, timeout=290)
        try:
            client.request('GET' if body is None else 'POST', path,
                           None if body is None else json.dumps(body),
                           {'Authorization': 'Bearer '+fixture.agent})
            response = client.getresponse()
            if response.status != expected:
                raise ValueError(f'{path}: expected {expected}, received {response.status}')
            return response.read()
        finally:
            client.close()

    key = 'qwen4-35b'
    ids = {r['id'] for r in json.loads(request('/v1/models'))['data']}
    if ids != set(f.MODELS) or len(ids) != 7:
        raise ValueError('Unexpected model list')
    request('/load', {'model': key}, 404)
    path = '/v1/chat/completions'
    body = dict(model=key, stream=True, temperature=0, max_tokens=1024,
                messages=[dict(role='user', content='What is 14 times 8? Reply with just the number.')])
    request(path, body, 409)
    f.change(key, 32)
    f.pool.start(key)
    request(path, dict(body, model='inkling-2-mini'), 409)
    packets = [line[6:] for line in request(path, body).splitlines() if line.startswith(b'data: ')]
    if not packets or packets.pop() != b'[DONE]':
        raise ValueError('Stream did not complete')
    text = ''.join(choice['delta'].get('content') or '' for packet in packets
                   for choice in json.loads(packet)['choices'])
    if text.strip().rstrip('.') != '112' or f.pool.key != key or f.pool.samples.stop_reason:
        raise ValueError('Unexpected response or telemetry')
    print(json.dumps(dict(models=len(ids), window=32, model=key, packets=len(packets), exact=True,
                          rejected=[404,409,409], peak_mib=f.pool.samples.peak_used_mib)))


if __name__ == '__main__':
    def expired(*_):
        raise TimeoutError('TLS smoke exceeded the time budget')
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(575)
    Laptop.setUpClass()
    try:
        case = Laptop()
        try:
            case.setUp()
            run(case)
        finally:
            case.doCleanups()
    finally:
        Laptop.doClassCleanups()
        signal.alarm(0)
