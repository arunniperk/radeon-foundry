"""Resolve the RX 9070 XT to its stable PCI device path."""
from pathlib import Path
from gpu_inventory import inventory

def devices(root=Path('/sys/class/drm')):
    return sorted((root / card['card'] / 'device').resolve()
                  for card in inventory(root.parent) if reference(card))

def reference(card):
    return (card['device_id'], card['revision'], card['gfx'], card.get('driver')) == (
        '0x7550', '0xc0', 'gfx1201', 'amdgpu')

def name(gpu):
    ident = (gpu/'device').read_text().strip()
    return 'RX 9070 XT' if ident == '0x7550' and (gpu/'revision').read_text().strip() == '0xc0' else 'AMD '+ident

def prime(gpu):
    return 'pci-'+gpu.name.replace(':','_').replace('.','_')+'!'

def status(gpu):
    try:
        state = (gpu/'power/runtime_status').read_text().strip()
        if state == 'suspended': return 'Suspended'
        sensor = next((gpu/'hwmon').glob('hwmon*/temp1_input'))
        return f'{int(sensor.read_text())/1000:.0f} °C'
    except (StopIteration, OSError, ValueError): return 'Temp unavailable'

def primary():
    cards = devices()
    if len(cards) != 1:
        raise OSError('Expected one validated RX 9070 XT (7550:c0, gfx1201). Check DRM and KFD access with python3 gpu_inventory.py.')
    return cards[0]

def hip_id():
    ident = (primary()/'unique_id').read_text().strip()
    if not ident or not int(ident, 16):
        raise OSError('No usable GPU unique ID')
    return 'GPU-'+ident

if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--hip']: print(hip_id())
    elif sys.argv[1:] == ['--prime']: print(prime(primary()))
    elif len(sys.argv) == 1: print(primary()/'mem_info_vram_used')
    else: sys.exit('Usage: gpu_devices.py [--hip | --prime]')
