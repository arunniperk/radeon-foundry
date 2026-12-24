"""Read-only AMD DRM/KFD inventory. No driver changes or inference selection."""
import json
from pathlib import Path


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
    if not major or minor > 9 or step > 15:
        return None
    return f'gfx{major}{minor}{step:x}'


def inventory(root=Path('/sys/class')):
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
        if read(gpu / 'power/runtime_status') != 'suspended':
            total, used = [int(v) if v and v.isdecimal() else None for v in
                           (read(gpu / 'mem_info_vram_total'), read(gpu / 'mem_info_vram_used'))]
        free = total - used if total and used is not None and used <= total else None
        result.append(dict(card=card.name, pci=gpu.name, device_id=read(gpu / 'device'),
                           gfx=gfx, active_display=display, vram_bytes=total,
                           free_vram_bytes=free))
    return result


if __name__ == '__main__':
    cards = inventory()
    if not cards:
        raise SystemExit('No accessible AMD DRM cards. Check sysfs and driver access.')
    print(json.dumps(cards, indent=2))
