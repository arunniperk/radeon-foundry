"""Replay the requests through adventure against one running local server."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmark import request, tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=['bolt', 'compact'])
    profile = parser.parse_args().profile
    model = request('models')['data'][0]['id']
    sequence = list(tasks)
    if profile == 'compact':
        sequence.append(('document', 'The shipment code is MAPLE-614.\n' +
                         'No information is recorded on this line.\n' * 480 +
                         'Reply with only the shipment code.', 'MAPLE-614'))
    else:
        sequence.append(('sqlite', 'Write a complete Python SQLite inventory management application '
                         'with migrations, transaction handling, a command line interface, CSV export, '
                         'audit history and unit tests. Include all code and a detailed explanation.', ''))
    sequence.append(('adventure', 'Write a self-contained Python implementation of a text adventure game '
                     'with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. '
                     'Include the complete runnable code and unit tests.', ''))
    for task, prompt, expected in sequence:
        reply = request('chat/completions', dict(model=model, temperature=0, seed=42,
                        max_tokens=512 if task == 'document' else 1024,
                        messages=[dict(role='user', content=prompt)]))
        choice = reply['choices'][0]
        text = choice['message'].get('content') or ''
        tokens = reply['usage']['completion_tokens']
        print(json.dumps(dict(task=task, tokens=tokens, timings=reply['timings'])), flush=True)
        if expected:
            match = text.strip() == expected if task == 'document' else expected in ''.join(text.split())
            if not match or choice['finish_reason'] != 'stop':
                raise SystemExit(f'{task} failed')
        elif tokens != 1024:
            raise SystemExit(f'{task} ended before the comparison limit')


if __name__ == '__main__':
    main()
