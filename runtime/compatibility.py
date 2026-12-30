"""Read-only planning for the seven desktop profiles. Never starts an engine."""
import argparse
import json
from pathlib import Path

from fetch import records, valid
from gpu_devices import reference
from gpu_inventory import FAMILY, inventory, read
from storage_probe import measure

ROOT = Path(__file__).resolve().parent
MIB = 1 << 20
# Desktop regression in PLAN.md. Peaks already include desktop use.
PROFILES = {
    'qwen4': ('Caldera', 32, 15490, 'STQ_RESERVE=1792'),
    'qwen38': ('Strata', 32, 15359, 'QWEN38_RESERVE=2304 DEPTH=3'),
    'compact': ('NCX', 8, 15801, 'RF_COMPACT_RESERVE=2304'),
    'inkling': ('rdna4-amd-infer', 32, 14987, 'INK_SPEC=32:5:p0.7'),
    'gemma': ('llama.cpp', 8, 15716, 'GEMMA_RESERVE=2304 UBATCH=128 GEMMA_KV=f16'),
    'glimmer': ('ExLlamaV3', 64, 15496, 'GLIMMER_SPEC=64:15:512:q6'),
    'bolt': ('llama.cpp', 8, 15815, 'BOLT_CPU_MOE=8'),
}


def catalogue():
    for row in (ROOT/'candidates.tsv').read_text().splitlines()[1:]:
        gfx, form, memory, name = row.split('\t')
        yield dict(gfx=gfx, family=FAMILY[gfx], form=form, gib=int(memory), name='RX '+name,
                   evidence='locally verified' if name == '9070 XT' else 'untested')


def ram_mib():
    for line in (read(Path('/proc/meminfo')) or '').splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) // 1024


def public_report(card):
    """Keep the bus address, product serial, current use and user paths private."""
    size = card['vram_bytes']
    return dict(gfx=card['gfx'], family=FAMILY.get(card['gfx']), device_id=card['device_id'], revision=card['revision'],
                vram_mib=size // MIB if size else None, active_display=card['active_display'])


def mobile_policy(ac, watts, budget):
    if not ac:
        return 'Defer mobile testing until external power is connected.'
    if not budget or not watts or not 0 < watts <= budget:
        return 'Defer: missing power limit, unavailable board power or over budget.'
    return 'Within reported board budget; validate sustained power and thermals under load.'


def plan(card, model, available, backend='auto', mobile=False):
    engine, ctx, peak, settings = PROFILES[model]
    result = dict(model=model, evidence='untested', backend=None, command=None)
    if mobile:
        return dict(result, reason='Mobile validation only: use AC power, log board watts and temperatures; no approved mobile build.')
    if not reference(card):
        return dict(result, reason='No validated build for this PCI revision and KFD target. Collect a device report first.')
    if backend not in ('auto', 'hip'):
        return dict(result, reason='No validated Vulkan build for this profile.')
    result.update(evidence='locally verified', backend='hip', engine=engine, context_k=ctx,
                  reference_peak_mib=peak, reference_guard_margin_mib=15850-peak)
    total, free = card['vram_bytes'], card['free_vram_bytes']
    if not total or free is None or total < 16000*MIB or free < 15000*MIB:
        return dict(result, reason='Unknown or low free VRAM. Close other GPU workloads and retry.')
    # Conservative planning thresholds, not minimum supported RAM measurements.
    floor = {'compact': 40, 'qwen38': 48}.get(model, 16)
    if available is None or available < floor*1024:
        return dict(result, reason=f'Below estimated {floor} GiB available RAM budget or missing counters.')
    if model == 'compact':
        result['placement'] = 'Automatic RAM pinning; 28/24/16 GiB caps trade throughput for memory.'
    if model == 'qwen38':
        result['placement'] = 'Host-backed experts with automatic GPU cache.'
    return dict(result, command=f'{settings} ./run.sh {model}',
                caution='Reference peak within 256 MiB of desktop guard.' if peak > 15594 else None)


def compare_storage(local, staged):
    if local.stat().st_dev == staged.stat().st_dev:
        raise ValueError('Expected separate filesystems')
    samples = []
    for size, random in [(65536, True), (1048576, False)]:
        for label, path in [('local', local), ('staged', staged), ('staged', staged), ('local', local)]:
            row = measure(path, 'direct', size, 1, random)
            row.pop('file')
            samples.append(dict(location=label, **row))
    wins = all(samples[b]['MiB_s'] > 1.05*samples[a]['MiB_s'] and
               samples[b]['p95_us'] <= samples[a]['p95_us'] for a,b in [(0,1),(3,2),(4,5),(7,6)])
    return dict(samples=samples, next_step='Test staged model in inference' if wins else 'Keep local storage')


def probe(model, mount, root):
    suffix = {'compact': '-Compact.strata', 'qwen4': '.basalt'}[model]
    relative, digest = next((p,d) for p,d,_ in records('models',model) if p.name.endswith(suffix))
    if not mount.is_absolute() or mount == Path('/') or not mount.is_mount() or mount.resolve() != mount:
        raise ValueError('Supply an absolute dedicated mount point')
    local, staged = root/relative, mount/'radeon-foundry'/relative
    if not staged.resolve().is_relative_to(mount) or not all(p.is_file() and valid(p,digest) for p in (local, staged)):
        raise ValueError('Both copies must match the same pinned model. No staging performed.')
    return compare_storage(local, staged)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=['all', *PROFILES], nargs='?', default='all')
    view = parser.add_mutually_exclusive_group()
    view.add_argument('--catalogue', action='store_true')
    view.add_argument('--report', action='store_true', help='Hardware-only report for community review')
    parser.add_argument('--backend', choices=['auto','hip','vulkan'], default='auto')
    parser.add_argument('--mobile', action='store_true')
    parser.add_argument('--budget-watts', type=int, help='Mobile validation budget; does not set power limits')
    view.add_argument('--probe', type=Path, metavar='MOUNT')
    parser.add_argument('--installation', type=Path, default=ROOT, help='Model root for --probe only')
    args = parser.parse_args()
    if args.catalogue:
        print(json.dumps(list(catalogue()), indent=2))
        return
    cards = inventory()
    if args.report:
        print(json.dumps([public_report(c) for c in cards], indent=2))
        return
    if args.mobile:
        power = Path('/sys/class/power_supply')
        ac = any(read(p/'type') == 'Mains' and read(p/'online') == '1' for p in power.glob('*'))
        for card in cards:
            sensors = (Path('/sys/class/drm')/card['card']/'device/hwmon').glob('hwmon*/power1_average')
            sensor = next(sensors, None)
            raw = read(sensor) if sensor else None
            watts = int(raw)/1e6 if raw and raw.isdecimal() else None
            card['power_check'] = mobile_policy(ac, watts, args.budget_watts)
            card['board_watts_snapshot'] = watts
        print(json.dumps(dict(cards=cards, reason='No approved mobile build; diagnostics only.'), indent=2))
        raise SystemExit(2)
    if args.budget_watts is not None:
        parser.error('--budget-watts requires --mobile')
    candidates = [card for card in cards if reference(card)]
    if len(candidates) != 1:
        parser.error('Need one RX 9070 XT (7550:c0, gfx1201). See gpu_inventory.py and --catalogue.')
    card, available = candidates[0], ram_mib()
    rows = [plan(card, m, available, args.backend, args.mobile) for m in PROFILES if args.model in ('all', m)]
    report = dict(gpu=card, available_ram_mib=available, profiles=rows)
    if args.probe:
        if args.model not in ('qwen4','compact') or not rows[0]['command']:
            parser.error('Use --probe with one eligible qwen4 or compact profile')
        try:
            report['storage'] = probe(args.model, args.probe, args.installation)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    print(json.dumps(report, indent=2))
    if not all(row['command'] for row in rows):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
