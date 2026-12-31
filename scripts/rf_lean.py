"""Run OpenCode with the current RF Connect catalogue and a separate config."""
import argparse
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile


def endpoint(url):
    match = re.fullmatch(r'https://([0-9.]+):([0-9]{1,5})/v1', url)
    if match:
        host = ipaddress.IPv4Address(match[1])
        port = int(match[2])
        if 1024 <= port <= 65535 and any(host in ipaddress.ip_network(net) for net in
                                         ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
            return str(host), port
    raise ValueError('Expected a private RF Connect HTTPS endpoint')


def configuration(rows, url, key_path):
    models = {}
    active = []
    for row in rows:
        name = row['id']
        size = row.get('context_length', 32768)
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+', name) or type(size) is not int or not 8192 < size <= 262144:
            raise ValueError('Unexpected model or context size')
        models[name] = dict(name=name + ' · LAN', type='chat',
                            capabilities=dict(tools=True, input=['text'], output=['text']),
                            compatibility=dict(reasoningField='reasoning_content'),
                            limit=dict(context=size, input=size - 8192, output=4096))
        if row.get('loaded') is True:
            active.append(name)
    if not models or (any('loaded' in row for row in rows) and len(active) != 1):
        raise ValueError('Load one model on the desktop before starting OpenCode')
    selected = active[0] if active else ('gemma4-26b' if 'gemma4-26b' in models else next(iter(models)))
    provider = dict(package='@opencode/ai/providers/openai-compatible', name='Radeon Foundry LAN',
                    settings=dict(baseURL=url, apiKey='{file:' + str(key_path) + '}'), models=models)
    return dict(providers={'rf-lan': provider}, model='rf-lan/' + selected,
                compaction=dict(auto=True, buffer='30%', keep=dict(tokens=5000)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify the catalogue without starting OpenCode')
    parser.add_argument('export', type=Path, help='private RF Connect agent export directory')
    parser.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    folder = args.export.expanduser().resolve()
    url = (folder / 'base-url.txt').read_text().strip()
    host, port = endpoint(url)
    cert = folder / 'desktop.crt'
    key = folder / 'agent.key'
    conn = http.client.HTTPSConnection(host, port, timeout=10,
                                       context=ssl.create_default_context(cafile=str(cert)))
    try:
        conn.request('GET', '/v1/models', headers={'Authorization': 'Bearer ' + key.read_text().strip()})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f'RF Connect returned HTTP {response.status}. Check the agent export.')
        config = configuration(json.load(response)['data'], url, key)
    finally:
        conn.close()
    print('RF Connect default', config['model'], '· match /models to the desktop.', file=sys.stderr)
    if args.check:
        return
    os.umask(0o077)
    root = Path.home() / '.local/share/rf-core/opencode/lean-config'
    target = root / 'opencode/opencode.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=target.parent, delete=False) as tmp:
        json.dump(config, tmp, indent=2)
    os.replace(tmp.name, target)
    os.environ.update(XDG_CONFIG_HOME=str(root), NODE_EXTRA_CA_CERTS=str(cert))
    os.execvp('opencode', ['opencode', '--standalone', *args.args])


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        sys.exit('Check the RF Connect export, TLS address, active desktop model and OpenCode installation.')
