"""Opt-in Qwen3.8 HIP experiment: cut low-value adaptive expert copies.

Wiring: in final_workstation.py's qwen38 fast- branch replace env.update(options(variant)) with
    if variant.startswith('fast-traffic-'):
        from q38_traffic05 import launch
        args, overlay = launch(cwd, args, variant)
        env.update(overlay)
        row['reserve_mib'] = 1536
    else:
        env.update(options(variant))
Keep the clean STRATA_* check, args[-1]='4', 652 MiB idle gate and reply
digests. Use qwen38:32@fast-traffic-control and qwen38:32@fast-traffic-hot
in both orders, then separately compare fast-traffic-cap against control.
Clear inherited QWEN38_* overrides before launching.
After each launch call requests(log_text, variant) on logs/qwen38-engine.log
before starting another arm. Match request indices to the benchmark, exclude
warmups and quality probes, compare summed expert_read_mb per generated token
and summed misses per lookup alongside throughput, quality and memory gates.

Installed 0.1.84 has both switches. In 0.1.85 engine/src/program/generate.cpp
the serve loop compares decayed candidate usage against victim usage plus
adapt_min_gain (default 1.5), then sorts by gain and clips to adapt_swaps
(default 96) before copying. Test doubling the margin OR halving the ceiling.
Both keep the hottest qualifying promotions. Misses may rise. Routing, weights
and top-k stay intact; CPU/GPU placement can change rounding. The startup
command confirms requested policy, not the number of completed swaps.
"""

import re

from q38_fast05 import options as baseline


_POLICIES = {
    'fast-traffic-control': (),
    'fast-traffic-hot': ('--adapt-min-gain', '3'),
    'fast-traffic-cap': ('--adapt-swaps', '48'),
    'fast-traffic-wide': ('--adapt-swaps', '144'),
    'fast-traffic-recent': ('--adapt-decay', '0.55'),
    'fast-traffic-mid': ('--adapt-decay', '0.65'),
}
MODES = tuple(_POLICIES)


def native_args(variant: str) -> tuple[str, ...]:
    if variant not in MODES:
        raise ValueError('Unknown Qwen3.8 traffic variant')
    return _POLICIES[variant]


def launch(cwd, args, variant):
    """Use the host-KV trial's in-memory launcher technique; never write source."""
    extra = native_args(variant)
    script = cwd / 'qwen38.py'
    if len(args) != 4 or not str(args[1]).endswith('qwen38.py') or list(args[2:]) != ['32', '4']:
        raise ValueError('Expected qwen38.py 32 4')
    source = script.read_text()
    anchor = "    cfg['args_written']=cfg['args'].copy()"
    if source.count(anchor) != 1 or '--adapt-' in source:
        raise ValueError('Review changed Qwen3.8 launcher')
    source = source.replace(anchor, f"    cfg['args'].extend({extra!r})\n" + anchor)
    code = f'__file__={str(script.resolve())!r}\n' + source
    return [args[0], '-c', code, *args[2:]], baseline('fast-control')


def requests(log_text: str, variant: str) -> list[dict]:
    """Read the last launch only. Expert reads include prompt work and page
    cache hits; these are neither physical disk bytes nor PCIe byte counters.
    """
    extra = native_args(variant)
    _, marker, launch = log_text.rpartition('engine started:')
    command, _, body = launch.partition('\n')
    args = command.split()
    required = {'--max-context': '32768', '--spec': '4', '--spec-min-p': '0.4',
                '--vram-reserve-mib': '1536', '--expert-cache': 'auto',
                '--prefill': '4096', '--prompt-cache-every': '4096'}
    if not marker or '--mtp' not in args or 'IQ2_XS' not in command or any(
            args.count(k) != 1 or args[args.index(k)+1:args.index(k)+2] != [v]
            for k, v in required.items()):
        raise ValueError('Unexpected Qwen3.8 launch')
    flags = [arg for arg in args if arg.startswith('--adapt-')]
    if flags != list(extra[:1]) or (extra and args[args.index(extra[0])+1:][:1] != [extra[1]]):
        raise ValueError('Unexpected adaptive placement options')

    rows = []
    pending = None
    for line in body.splitlines():
        if 'decode expert cache hit rate:' in line:
            counts = re.search(r'\((\d+) hits / (\d+) lookups\)', line)
            if pending or not counts:
                raise ValueError('Unpaired decode counters')
            hits, lookups = map(int, counts.groups())
            if not 0 <= hits <= lookups or not lookups:
                raise ValueError('Invalid decode counters')
            pending = dict(hits=hits, lookups=lookups, misses=lookups-hits)
        elif 'file tier I/O this request:' in line:
            reads = re.search(r'for (\d+(?:\.\d+)?) MB of expert reads', line)
            if not pending or not reads:
                raise ValueError('Unpaired expert reads')
            rows.append(dict(pending, expert_read_mb=float(reads[1])))
            pending = None
    if pending or not rows:
        raise ValueError('Incomplete expert traffic log')
    return rows


def snapshot(path,variant):
    return requests(path.read_text(errors='replace'),variant)


def delta(before,after):
    """A chat request may have separate thinking and final-answer segments."""
    if len(after)<=len(before) or after[:len(before)]!=before:
        raise ValueError('Missing or replaced expert counter records')
    fresh=after[len(before):]
    return dict(segments=len(fresh),**{k:sum(r[k] for r in fresh) for k in ('hits','lookups','misses','expert_read_mb')})
