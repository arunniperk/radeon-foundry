"""Per-launch RX 9070 XT guard. Feed one sample every 0.15 seconds."""
from pathlib import Path

MEMINFO = Path('/proc/meminfo')


def _validate(values):
    for name, value in zip(('VRAM', 'available RAM', 'junction', 'memory temperature'), values):
        if type(value) not in (int, float) or not 0 < value < float('inf'):
            raise ValueError(f'Invalid {name} reading')


def read_sample(gpu_path, hwmon_path):
    """Read and validate telemetry; Guard.sample applies the launch limits."""
    def number(path):
        text = path.read_text().strip()
        if not text.isdecimal():
            raise ValueError(f'Invalid {path.name}')
        return int(text)

    try:
        gpu = Path(gpu_path).resolve(strict=True)
        hw = Path(hwmon_path).resolve(strict=True)
        if gpu.name != '0000:0d:00.0' or hw.parent != gpu / 'hwmon':
            raise ValueError('Expected GPU and hwmon at 0000:0d:00.0')
        lines = MEMINFO.read_text().splitlines()
        row, = (line for line in lines if line.startswith('MemAvailable:'))
        _, ram, unit = row.split()
        if unit != 'kB' or not ram.isdecimal():
            raise ValueError('Invalid MemAvailable')
        values = (number(gpu / 'mem_info_vram_used') / 1048576, int(ram) / 1024,
                  number(hw / 'temp2_input') / 1000, number(hw / 'temp3_input') / 1000)
    except (OSError, TypeError, RuntimeError, OverflowError) as exc:
        raise ValueError(f'Cannot read runtime telemetry: {exc}') from exc
    _validate(values)
    return values


class Guard:
    def __init__(self):
        self.samples = self.pressure_samples = 0
        self.peak_used_mib = self.min_available_ram_mib = None
        self.peak_junction_c = self.peak_memory_c = None
        self.caution = self.sustained_growth = False
        self._previous = None
        self._rises = 0
        self.stop_reason = None

    def sample(self, used_mib, available_ram_mib, junction_c, memory_c):
        """Return 'ok' or 'caution'. A ValueError terminates this guard's launch."""
        if self.stop_reason:
            raise ValueError(self.stop_reason)
        try:
            _validate((used_mib, available_ram_mib, junction_c, memory_c))
        except ValueError as exc:
            self.stop_reason = str(exc)
            raise
        self.samples += 1
        self.peak_used_mib = max(self.peak_used_mib or 0, used_mib)
        self.min_available_ram_mib = min(self.min_available_ram_mib or available_ram_mib,
                                         available_ram_mib)
        self.peak_junction_c = max(self.peak_junction_c or 0, junction_c)
        self.peak_memory_c = max(self.peak_memory_c or 0, memory_c)

        # Latch ten consecutive VRAM increases (1.5 s); a single load spike is insufficient.
        if self._previous is not None and used_mib > self._previous:
            self._rises += 1
        else:
            self._rises = 0
        self._previous = used_mib
        self.sustained_growth |= self._rises >= 10

        hottest = max(junction_c, memory_c)
        if used_mib >= 15000 or available_ram_mib <= 3072 or hottest >= 90:
            self.caution = True
        elif used_mib <= 14500 and available_ram_mib >= 4096 and hottest <= 85:
            self.caution = False
        self.pressure_samples += self.caution

        if used_mib > 15850:
            self.stop_reason = 'VRAM exceeds 15850 MiB'
        elif hottest >= 100:
            self.stop_reason = 'Junction or memory reached 100 C'
        elif available_ram_mib < 2048:
            self.stop_reason = 'Available host RAM below 2048 MiB'
        if self.stop_reason:
            raise ValueError(self.stop_reason)
        return 'caution' if self.caution else 'ok'

    def summary(self):
        return {key: value for key, value in vars(self).items() if not key.startswith('_')}
