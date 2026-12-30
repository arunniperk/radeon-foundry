"""Run with Python 3 to regenerate the v0.5 release SVGs.

Frozen Profile A references and selected tests: docs/RELEASE-05.md,
docs/TEMPEST05.md and evidence/target100.json. Rates are decode tok/s.
"""
from pathlib import Path
from html import escape

OUT = Path(__file__).resolve().parents[1] / 'assets' / 'performance'
RED, WHITE, MUTED = '#ff5962', '#f7f8fa', '#b9c1ce'

# slug, model, RF HIP engine, frozen rate, profile, sustained rate, notes
MODELS = [
    ('qwen4', 'Qwen4 35B A3B', 'STQ', 174.07, 'Standard', 169.25, [
        '20 replies after two warm-ups. Standard fell 2.77% below v0.3 and triggered a board memory warning.',
        'Direct: 213.48–214.63 tok/s with thinking off',
        'Two runs of 22 changing coding requests. Different prompts rule out a direct speedup claim.']),
    ('inkling', 'Inkling 2 Mini', 'DSpark', 168.84, 'Greedy recheck', 181.28, [
        '16 replies in the sustained recheck. Decode slowed 4.77% from the first third to the last.',
        'An earlier run slowed by 11.08%',
        'The recheck passed. The earlier slowdown keeps the 0.65 greedy setting opt-in.']),
    ('gemma', 'Gemma 4 26B A4B', 'Accelerated', 223.67, 'Opt-in worker', 226.32, [
        'One persistent greedy worker streamed 27 replies in 123.42 seconds, including reasoning tokens.',
        'The delivery path changed between versions',
        'The frozen reference ran standalone. The worker result includes streamed replies; code quality was ungraded.']),
    ('cascade', 'Cascade-3 30B A3B', 'Standard + Adaptive', None, 'Capped Q4 assistant', 129.22, [
        '12 replies in 96.61 seconds. Board memory peaked at 15,121 MiB with no sustained growth.',
        'Cascade-3 joined the lineup in v0.5',
        'The capped assistant is opt-in at 32K. There is no earlier Cascade-3 result to compare.']),
    ('muse', 'Muse Glimmer 1.5 30B', 'Vector', 95.34, 'Original', 96.66, [
        'Original slowed 6.18% over 9 replies. Rapid used 24 changing coding requests per run and flagged memory growth.',
        'Rapid: 113.28–114.64 tok/s on changing code prompts',
        'The separate 231.12 tok/s result applies only to short LRU variants. Just 36 of 72 finished before the limit.']),
    ('mistral', 'Mistral 5 Nano 95B', 'Vector', 82.10, 'Service recheck', 83.57, [
        'The service recheck passed, but control runs varied. The packed tests below used different prompts.',
        'Packed: 104.99–105.50 tok/s with 368 CPU experts',
        'Memory stayed bounded across two runs of 16 changing requests each. Code quality equivalence is untested.']),
    ('qwen38', 'Qwen3.8 Flash Next 122B', 'Hybrid', 82.77, '190 s confirmation', 85.37, [
        '15 replies in 190.30 seconds. The shorter 91-second test reached 82.66 tok/s.',
        'Both runs triggered memory growth warnings',
        'Peak board use reached 15,674 MiB. Desktop activity affects these readings, so the cause remains uncertain.']),
]


SPECIAL = [
    ('qwen4-direct', 'Qwen4 35B A3B', 'Direct', 'Direct coding', 214.63,
     [('Run 1', 214.63), ('Run 2', 213.48)], '22 changing requests per run · 1,024 tokens each',
     'Thinking disabled', 'End-to-end rates were 204.60 and 203.58 tok/s. Use Standard for reasoning tasks.'),
    ('muse-lru', 'Muse Glimmer 1.5 30B', 'Rapid', 'Short LRU cache prompts', 231.12,
     [('Decode', 231.12), ('End to end', 174.17)], '72 LRU + TTL variants · 320-token output limit',
     '36 of 72 replies finished before the limit', 'Decode slowed by 9.72% across the session. This was a short, repetitive coding task.'),
    ('muse-coding', 'Muse Glimmer 1.5 30B', 'Rapid', 'Sustained coding', 114.64,
     [('Run 1', 114.64), ('Run 2', 113.28)], '24 changing requests per run · 1,024 tokens each',
     'Memory growth flagged in both runs', 'The experimental profile stayed above 113 tok/s in both runs. Automatic selection remains off.'),
    ('mistral-packed', 'Mistral 5 Nano 95B', 'Vector', 'Packed CPU experts', 105.50,
     [('Run 1', 104.99), ('Run 2', 105.50)], '368 CPU experts · 16 changing requests per run',
     'Memory stayed bounded in both runs', 'End-to-end rates were 101.17 and 101.65 tok/s. Each reply generated 1,024 tokens.'),
    ('gemma-standalone', 'Gemma 4 26B A4B', 'Accelerated', 'Standalone median', 228.18,
     [('Adventure', 228.18), ('SQLite', 247.21)], '34 cycles · 329 seconds of timed generation',
     '40 of 40 checks passed', 'Headline: Adventure median. SQLite used a different prompt. These runs bypassed the desktop service.'),
]


def chart(number, slug, model, engine, base, profile, rate, notes):
    reference = 'Standalone' if slug == 'gemma' else 'Fixed prompts'
    baseline = f'{reference}: {base:.2f}' if base else 'No v0.3 measurement'
    desc = f'32K decode, tokens per second. Frozen v0.3: {baseline}. v0.5 {profile}: {rate:.2f}. '
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-labelledby="title desc">
<title id="title">Radeon Foundry · {model} · RF HIP {engine}</title>
<desc id="desc">{escape(desc + '. '.join(notes))}</desc>
<defs>
<linearGradient id="bg" x2="1" y2="1"><stop stop-color="#22262e"/><stop offset="1" stop-color="#101116"/></linearGradient>
<linearGradient id="speed"><stop stop-color="#c71935"/><stop offset="1" stop-color="#ff5159"/></linearGradient>
</defs>
<rect width="1200" height="630" fill="url(#bg)"/>
<path d="M0 0H1200V6H0Z M52 63l14-28h12L64 63Zm18 0 14-28h12L82 63Zm18 0 14-28h12l-14 28Z" fill="#ff3949"/>
<path d="M52 87H1148M52 202H1148M52 559H1148" stroke="#424651"/>
<g font-family="Arial, Liberation Sans, sans-serif">''']

    def text(x, y, label, size=20, color=WHITE, weight=400, align='start'):
        parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{align}">{escape(label)}</text>')

    text(129, 58, 'RADEON FOUNDRY', 25, WHITE, 700)
    text(1148, 57, f'v0.5     /     PERFORMANCE     {number:02}   OF   07', 18, MUTED, 700, 'end')
    text(52, 159, model, 51, WHITE, 700)
    text(1148, 137, '32K CONTEXT', 18, RED, 700, 'end')
    text(1148, 169, 'Decode · tokens/s', 24, WHITE, 700, 'end')
    for tick in range(0, 251, 50):
        x = 302 + tick * 2.8
        parts.append(f'<path d="M{x} 247v136" stroke="#393e49"/>')
        text(x, 234, str(tick), 16, MUTED, align='middle')
    for y, version, label, value, fill in [
        (278, 'v0.3  /  FROZEN', reference if base else 'No baseline', base, '#929daf'),
        (354, 'v0.5', profile, rate, 'url(#speed)'),
    ]:
        text(52, y - 5, version, 18, RED if version == 'v0.5' else MUTED, 700)
        text(52, y + 21, label, 21, WHITE, 700)
        if value is not None:
            width = value * 2.8
            parts.append(f'<path d="M302 {y-16}h{width:.2f}l-12 32H302Z" fill="{fill}"/>')
        else:
            text(322, y + 7, 'No v0.3 measurement', 20, MUTED)
        text(1148, y + 12, f'{value:.2f}' if value else 'N/A', 36, WHITE if version == 'v0.5' else MUTED, 700, 'end')
    text(52, 422, notes[0], 19, MUTED)
    parts.append('<path d="M52 455H1148V534H52Z" fill="#292c34"/><path d="M52 455v79" stroke="#ff3949" stroke-width="5"/>')
    text(73, 487, notes[1], 25, WHITE, 700)
    text(73, 516, notes[2], 18, MUTED)
    text(52, 601, f'RF HIP {engine}', 20, WHITE, 700)
    text(1148, 601, 'RX 9070 XT    /    16 GB    /    1,024 tokens per sustained reply', 18, MUTED, align='end')
    parts.append('</g></svg>')
    (OUT / f'{slug}.svg').write_text('\n'.join(parts) + '\n', encoding='utf-8')


def special(number, slug, model, engine, task, rate, rows, conditions, finding, caveat):
    parts = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-labelledby="title desc">''',
             f'<title id="title">{escape(model)} · {escape(task)} · {rate:.2f} decode tok/s</title>',
             f'<desc id="desc">{escape(conditions + ". " + finding + ". " + caveat)}</desc>',
             '''<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#22262e"/><stop offset="1" stop-color="#101116"/></linearGradient>
<linearGradient id="speed"><stop stop-color="#c71935"/><stop offset="1" stop-color="#ff5159"/></linearGradient></defs>
<rect width="1200" height="630" fill="url(#bg)"/>
<path d="M0 0H1200V6H0Z M52 63l14-28h12L64 63Zm18 0 14-28h12L82 63Zm18 0 14-28h12l-14 28Z" fill="#ff3949"/>
<path d="M52 87H1148M52 202H1148M52 559H1148M536 237V407" stroke="#424651"/>
<g font-family="Arial, Liberation Sans, sans-serif">''']

    def text(x, y, label, size, color=WHITE, weight=700, anchor='start'):
        parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(label)}</text>')

    text(129, 58, 'RADEON FOUNDRY', 25)
    text(1148, 57, f'v0.5   /   HIGH SPEED   {number:02} OF {len(SPECIAL):02}', 18, MUTED, anchor='end')
    text(52, 159, model, 49)
    text(1148, 137, '32K CONTEXT', 18, RED, anchor='end')
    text(1148, 169, task, 24, anchor='end')
    text(52, 342, f'{rate:.2f}', 125)
    text(58, 390, 'Decode tokens per second', 25, RED)
    for y, (label, value) in zip((269, 360), rows):
        text(579, y, label, 22)
        text(1148, y, f'{value:.2f} tok/s', 22, anchor='end')
        parts.append(f'<path d="M579 {y+16}h569v17H579Z" fill="#363b46"/><path d="M579 {y+16}h{569*value/250:.2f}l-8 17H579Z" fill="url(#speed)"/>')
    parts.append('<path d="M52 446H1148V534H52Z" fill="#292c34"/><path d="M52 446v88" stroke="#ff3949" stroke-width="5"/>')
    text(73, 482, finding, 26)
    text(73, 515, caveat, 19, MUTED, 400)
    text(52, 601, f'RF HIP {engine}   /   RX 9070 XT 16 GB', 19)
    text(1148, 601, conditions, 19, MUTED, 400, 'end')
    parts.append('</g></svg>')
    (OUT / f'{slug}.svg').write_text('\n'.join(parts) + '\n', encoding='utf-8')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for index, data in enumerate(MODELS, 1):
        chart(index, *data)
    for index, data in enumerate(SPECIAL, 1):
        special(index, *data)
