"""Paired reference-model HIP tests. Writes timings locally; no uploads."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.error import URLError

from benchmark import request
import fetch
from reference_check import check

PROMPT = ('Write a detailed guide to the solar system. Give each planet a separate chapter '
          'of at least 300 words. Start with Mercury.')


def trial(key, mode, path, *, command=None):
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', 8081)) == 0:
            raise SystemExit('Stop the service on port 8081 first.')
    with path.with_suffix('.log').open('w') as log:
        proc = subprocess.Popen(command or ['./run.sh', key], env=dict(os.environ, RF_REFERENCE=mode),
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            end = time.monotonic() + 120
            while True:
                if proc.poll() is not None or time.monotonic() > end:
                    raise SystemExit(f'Server failed; inspect {log.name}')
                try:
                    if request('health', timeout=2).get('status') == 'ok':
                        break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.2)
            row = check(key)
            reply = request('chat/completions', dict(model=key, temperature=0, seed=42,
                            max_tokens=512, ignore_eos=True, cache_prompt=False,
                            messages=[dict(role='user', content=PROMPT)]), timeout=120)
            t = reply['timings']
            if t['predicted_n'] != 512 or not (reply['choices'][0]['message']['content'] or '').strip():
                raise SystemExit('Incomplete speed sample')
            row.update(mode=mode, **{k: t[k] for k in ('prompt_n', 'prompt_ms', 'predicted_n', 'predicted_ms')})
            row['decode_tps'] = round(512000 / t['predicted_ms'], 3)
            path.write_text(json.dumps(row, indent=2) + '\n')
            print(path.name, row['decode_tps'], row['exact_answer'], flush=True)
            return row
        finally:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=(*fetch.REFERENCES, 'all'))
    parser.add_argument('--reverse', action='store_true', help='reverse mode order for a second block')
    args = parser.parse_args()
    os.chdir(fetch.ROOT)
    folder = Path('logs') / f'reference-{time.time_ns()}'
    folder.mkdir(parents=True, mode=0o700)
    print(folder, flush=True)
    for key in fetch.REFERENCES if args.key == 'all' else [args.key]:
        order = ['baseline', 'tuned', 'tuned', 'baseline', 'baseline', 'tuned']
        if args.reverse:
            order.reverse()
        for i, mode in enumerate(order, 1):
            trial(key, mode, folder / f'{key}-{i}.json')
