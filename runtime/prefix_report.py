"""Check Qwen3.8 prompt reuse on paired prefix_bench runs, including fact edits."""
import json
import math
import sys
from pathlib import Path
from statistics import mean

PROMPTS = [('QZ-57192', 'code'), ('QZ-57192', 'code'),
           ('QZ-57192', 'identifier'), ('BR-82914', 'identifier')]


def summarize(runs):
    if not runs:
        raise ValueError('No runs')
    for rows in runs:
        if [(r['key'], r['question']) for r in rows] != PROMPTS:
            raise ValueError('Wrong edit order')
        for row in rows:
            t = row['timings']
            n = row['usage']['prompt_tokens']
            if (row['ok'] is not True or t['cache_n'] < 0 or t['prompt_n'] < 0
                    or t['prompt_n'] + t['cache_n'] != n):
                raise ValueError('Recall failed or inconsistent prompt counts')
            if not (0 < row['wall_s'] < math.inf and 0 <= t['prompt_ms'] < math.inf):
                raise ValueError('Invalid timing')
    result = {}
    for key, group in zip(('initial', 'repeat', 'question_edit', 'fact_edit'), zip(*runs)):
        lengths = {r['usage']['prompt_tokens'] for r in group}
        if len(lengths) != 1:
            raise ValueError('Mixed prompt lengths across launches')
        result[key] = dict(tokens=lengths.pop(), cached=[r['timings']['cache_n'] for r in group],
                           prefill_ms=round(mean(r['timings']['prompt_ms'] for r in group), 2),
                           wall_s=round(mean(r['wall_s'] for r in group), 3))
    return result


if __name__ == '__main__':
    print(json.dumps(summarize([json.loads(Path(p).read_text()) for p in sys.argv[1:]]), indent=2))
