"""Private SC2.60 overlay: balance exposed CPU work once, at model load.

Use overlay(exl, folder / 'fast05') in the compact single-slot launcher.
The worker, expert permutation, routing and decode code remain stock.
"""
from hashlib import sha256
from pathlib import Path
import shutil


MODULE = Path('modules/block_sparse_mlp_cpu.py')
DIGEST = '425ee6e2203ea2decc3e9249eaae09a708e597ded81e91bc8e293f432f8e58a4'


# BEGIN injected policy
def _rf_exposed05(items, stock):
    """Trade equal-size slots between layers, keeping the stock byte budget.

    Approximate assignments in a two-row verify as Poisson with mean twice
    the tail mass. Assume attention and GPU experts hide four assignments
    (two per row). Use E[max(N-4, 0)] as a proxy for exposed work:
    selections can correlate and the overlap window varies by layer.
    """
    from math import exp, isfinite

    def cost(mass):
        mean = 2 * mass
        return mean - 4 + exp(-mean) * (4 + 3*mean + mean**2 + mean**3/6)

    gpu = list(stock)
    mass = [sum(item[4][g:]) for item, g in zip(items, gpu)]
    if any(not isfinite(x) or not 0 <= x <= 10.000001 for x in mass):
        raise ValueError('Invalid CPU routing mass')
    baseline = sum(mass)
    before = sum(map(cost, mass))
    moves = 0
    while True:
        # Each layer moves in one direction only, at most 32 slots from stock.
        # Bound the expected total CPU work even if the overlap model is wrong.
        donors, receivers = [], []
        for i, (_, n, _, size, probs, floor) in enumerate(items):
            g, x = gpu[i], mass[i]
            if max(floor, stock[i] - 32) < g <= stock[i]:
                p = probs[g - 1]
                donors.append((i, size, p, cost(x + p) - cost(x)))
            if stock[i] <= g < min(n - 1, stock[i] + 32):
                p = probs[g]
                receivers.append((i, size, p, cost(x) - cost(x - p)))
        slack = baseline * 1.015 - sum(mass)
        best = max(((gain - loss, i, j, add, sub)
                    for i, size, add, loss in donors
                    for j, other, sub, gain in receivers
                    if i != j and size == other and add - sub <= slack), default=None)
        if best is None or best[0] <= 1e-10:
            break
        _, i, j, add, sub = best
        gpu[i] -= 1
        gpu[j] += 1
        mass[i] += add
        mass[j] -= sub
        moves += 1
    after = sum(map(cost, mass))
    if (sum((g - s) * item[3] for g, s, item in zip(gpu, stock, items)) != 0
            or sum(mass) > baseline * 1.015 + 1e-9 or after > before):
        raise RuntimeError('RF_FAST05 placement invariant failed')
    print(f'RF_FAST05 moves={moves} predicted_cpu_per_token={baseline:.5f}->{sum(mass):.5f} '
          f'predicted_excess_per_verify={before:.5f}->{after:.5f}', flush=True)
    return gpu


def _rf_plan05(config, items, eligible, stock):
    import os
    env = os.environ
    if env.get('RF_MISTRAL_FAST05') != '1':
        return stock
    if (env.get('RF_EXL_PROFILE') != 'compact' or env.get('EXL3_MOE_CPU_SWAP') != '0'
            or env.get('EXL3_MOE_EARLY_ISSUE', '1') == '0'
            or env.get('EXL3_MOE_CPU_SPLIT_STATS') or env.get('RF_PIN05')
            or os.path.basename(os.path.normpath(config.directory)) != 'NemoChonk-Nano-95B-A7B-EXL3-SC2.60bpw'
            or len(items) != len(eligible) or len(items) != 28
            or any(n != 512 or m.num_experts_per_tok != 10 or not m.alt_residual_channel
                   for m, n, *_ in items)):
        raise ValueError('RF_FAST05 requires static SC2.60 and complete warm placement')
    return _rf_exposed05(items, stock)
# END injected policy


def patched(data):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError('Unreviewed EXL3 CPU split planner')
    text = data.decode()
    anchor = '    plan = {}\n    for i, (m, E, _, _, _, _) in enumerate(items):'
    if text.count(anchor) != 1:
        raise ValueError('Unexpected EXL3 planner site')
    missing = '    if len(items) < 2:\n        return'
    if text.count(missing) != 1:
        raise ValueError('Unexpected EXL3 stats fallback')
    text = text.replace(missing, '''    if len(items) < 2:
        if comp == "text" and os.environ.get("RF_MISTRAL_FAST05") == "1":
            raise ValueError("RF_FAST05 missing warm placement")
        return''')
    policy = Path(__file__).read_text().split('# BEGIN injected policy\n', 1)[1].split('# END injected policy', 1)[0]
    text = text.replace(anchor, '    if comp == "text":\n        g = _rf_plan05(config, items, eligible, g)\n' + anchor)
    text += '\n\n' + policy
    compile(text, str(MODULE), 'exec')
    return text


def overlay(exl, folder):
    source = Path(exl) / 'exllamav3'
    text = patched((source / MODULE).read_bytes())
    folder = Path(folder)
    folder.mkdir(exist_ok=False)
    target = folder / 'exllamav3'
    shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    (target / MODULE).write_text(text)
    return folder
