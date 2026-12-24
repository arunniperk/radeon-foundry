"""Read-only AMD DRM/KFD inventory. No driver changes or inference selection."""
import json
import subprocess
from pathlib import Path


# Exact matches only. A GFX prefix does not identify a GPU family or retail SKU.
FAMILIES = {
    'GCN / Vega': 'gfx802 gfx803 gfx805 gfx900 gfx906 gfx90c',
    'CDNA 1': 'gfx908',
    'CDNA 2': 'gfx90a',
    'CDNA 3': 'gfx942',
    'CDNA 4': 'gfx950',
    'CDNA 5 (provisional)': 'gfx1250',
    'RDNA 1': 'gfx1010 gfx1011 gfx1012',
    'RDNA 2': 'gfx1030 gfx1031 gfx1032 gfx1033 gfx1034 gfx1035 gfx1036',
    'RDNA 3': 'gfx1100 gfx1101 gfx1102 gfx1103',
    'RDNA 3.5': 'gfx1150 gfx1151 gfx1152 gfx1153',
    'RDNA 4': 'gfx1200 gfx1201',
}
FAMILY = {target: family for family, targets in FAMILIES.items() for target in targets.split()}


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def architecture(version):
    if not version or not version.isdecimal():
        return None
    major, rest = divmod(int(version), 10000)
    minor, step = divmod(rest, 100)
    if not major or minor > 15 or step > 15:
        return None
    return f'gfx{major}{minor:x}{step:x}'


def pci_label(slot):
    try:
        row = subprocess.run(['lspci', '-s', slot], capture_output=True, text=True, timeout=3, check=True)
        return row.stdout.partition(': ')[2].strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def inventory(root=Path('/sys/class'), labels=False):
    targets = {}
    for node in (root / 'kfd/kfd/topology/nodes').glob('*/properties'):
        fields = dict(pair for line in (read(node) or '').splitlines()
                      if len(pair := line.split()) == 2)
        minor = fields.get('drm_render_minor')
        if minor and minor.isdecimal() and int(minor) > 0:
            targets['renderD' + minor] = architecture(fields.get('gfx_target_version'))

    drm = root / 'drm'
    result = []
    for card in sorted(drm.glob('card[0-9]*')):
        if not card.name[4:].isdigit():
            continue
        gpu = (card / 'device').resolve()
        if read(gpu / 'vendor') != '0x1002':
            continue
        active = [read(p) for p in drm.glob(card.name + '-*/enabled')]
        display = True if 'enabled' in active else (
            False if active and all(v == 'disabled' for v in active) else None)
        nodes = list((gpu / 'drm').glob('renderD*'))
        gfx = targets.get(nodes[0].name) if len(nodes) == 1 else None
        total = used = None
        state = read(gpu / 'power/runtime_status')
        if state != 'suspended':
            total, used = [int(v) if v and v.isdecimal() else None for v in
                           (read(gpu / 'mem_info_vram_total'), read(gpu / 'mem_info_vram_used'))]
        free = total - used if total and used is not None and used <= total else None
        result.append(dict(card=card.name, pci=gpu.name, device_id=read(gpu / 'device'),
                           driver=(gpu/'driver').resolve().name if (gpu/'driver').is_symlink() else None,
                           runtime=state, render_node=nodes[0].name if len(nodes) == 1 else None,
                           pci_label=pci_label(gpu.name) if labels and state != 'suspended' else None,
                           revision=read(gpu / 'revision'),
                           gfx=gfx, family=FAMILY.get(gfx), active_display=display, vram_bytes=total,
                           free_vram_bytes=free))
    return result


if __name__ == '__main__':
    cards = inventory(labels=True)
    if not cards:
        raise SystemExit('No accessible AMD DRM cards. Check sysfs and driver access.')
    print(json.dumps(cards, indent=2))
