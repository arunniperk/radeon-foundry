"""Read Linux amdgpu counters without changing clocks, fans or power settings."""
from pathlib import Path
import re
import statistics
import threading
import time

from gpu_inventory import read

MIB = 1 << 20
LIMITS = {'edge': 85, 'junction': 98, 'mem': 96}


class SafetyStop(RuntimeError):
    pass


def number(path, divisor=1):
    value = read(path)
    if value and value.isdecimal():
        return int(value) / divisor


def battery_only(root=Path('/sys/class/power_supply')):
    supplies = list(root.glob('*'))
    battery = any(read(p/'type') == 'Battery' and read(p/'scope') != 'Device' for p in supplies)
    return battery and not any(read(p/'online') == '1' and read(p/'type') != 'Battery' for p in supplies)


class Board:
    def __init__(self, card, root=Path('/sys/class/drm')):
        self.device = root/card['card']/'device'
        self.hw = next((self.device/'hwmon').glob('hwmon*'), None)
        self.temps = {}
        self.total = card['vram_bytes']/MIB
        self.ceiling = min(self.total-max(256, self.total*.03), 15850 if card['device_id']=='0x7550' else self.total)
        if self.hw:
            for path in self.hw.glob('temp*_input'):
                prefix = path.name.split('_')[0]
                label = read(self.hw/(prefix+'_label')) or prefix
                if label not in LIMITS:
                    label = prefix
                crit = number(self.hw/(prefix+'_crit'), 1000)
                limit = min(LIMITS.get(label, 85), crit-5 if crit else 100)
                self.temps[label] = (path, limit)

    def sample(self):
        row = {'time':time.monotonic(), 'vram_mib':number(self.device/'mem_info_vram_used', MIB)}
        if row['vram_mib'] is None or row['vram_mib'] >= self.ceiling:
            raise SafetyStop('Board memory guard reached or VRAM sensor lost')
        if battery_only():
            raise SafetyStop('Connect external power before testing')
        if not self.temps:
            raise SafetyStop('No readable GPU temperature sensors')
        for label, (path, limit) in self.temps.items():
            value = number(path, 1000)
            if value is None or value >= limit or value <= 0:
                raise SafetyStop(f'{label} temperature unavailable or at {limit:g} °C guard')
            row[label+'_c'] = value
        for key, file in [('gpu_pct','gpu_busy_percent'), ('memory_pct','mem_busy_percent')]:
            val = number(self.device/file)
            if val is not None and val <= 100:
                row[key] = val
        watts = number(self.hw/'power1_average', 1e6) or number(self.hw/'power1_input', 1e6)
        if watts and watts < 2000:
            row['watts'] = watts
        match = re.search(r'(\d+)\s*Mhz\s*\*', read(self.device/'pp_dpm_sclk') or '', re.I)
        if match:
            row['clock_mhz'] = int(match[1])
        return row


def summarize(samples, tokens):
    metrics = {}
    for key in set().union(*(r.keys() for r in samples)) - {'time'}:
        values = [r[key] for r in samples if key in r]
        metrics[key] = dict(mean=round(statistics.mean(values), 2), peak=round(max(values), 2))
    if len(samples)>1 and all('watts' in r for r in samples):
        joules = sum((a['watts']+b['watts'])*.5*(b['time']-a['time']) for a,b in zip(samples,samples[1:]))
        if joules > 0:
            metrics.update(board_joules=round(joules,2), output_tokens_per_joule=round(tokens/joules,3))
    return metrics


class Watch:
    def __init__(self, board, proc):
        self.board, self.proc = board, proc
        self.samples = []
        self.done = threading.Event()
        self.failure = None

    def monitor(self):
        try:
            while not self.done.wait(.25):
                self.samples.append(self.board.sample())
        except Exception as exc:
            self.failure = SafetyStop(str(exc))
            self.proc.kill()

    def __enter__(self):
        self.samples.append(self.board.sample())
        self.worker = threading.Thread(target=self.monitor, daemon=True)
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.done.set()
        self.worker.join()
        if self.failure:
            raise self.failure
        self.samples.append(self.board.sample())
