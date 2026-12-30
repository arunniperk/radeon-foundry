import json
from pathlib import Path
import tempfile
import unittest

import runtime115 as runtime


class PolicyTests(unittest.TestCase):
    def test_reply_boundaries(self):
        memory = runtime.ReplyMemory()
        def sample(used):
            return used, 5000, 70, 75
        memory.begin(lambda: sample(9000))
        old = memory.current()
        for used in range(9001, 9011):
            memory.observe(old, sample(used))
        first = memory.finish(lambda: sample(8999))
        self.assertTrue(first['sustained_growth'])
        self.assertEqual(first['samples'], 12)
        self.assertEqual(first['min_used_mib'], 8999)
        memory.begin(lambda: sample(9000))
        memory.observe(old, sample(9900))
        second = memory.finish(lambda: sample(9001))
        self.assertEqual(second['samples'], 2)
        self.assertFalse(second['sustained_growth'])
        self.assertEqual(second['peak_used_mib'], 9001)
        self.assertRaises(ValueError, memory.begin, lambda: sample(15851))
        memory.begin(lambda: sample(9000))
        self.assertRaises(ValueError, memory.finish, lambda: sample(15851))

    def test_limits(self):
        self.assertEqual(runtime.Guard().sample(15850, 2048, 99.999, 99.999), 'caution')
        for index, bad in enumerate((15850.001, 2047.999, 100, 100)):
            for value in (bad, None, '1', True, 0, -1, float('nan'), float('inf')):
                guard = runtime.Guard()
                values = [8000, 8192, 60, 70]
                values[index] = value
                with self.subTest(index=index, value=value):
                    self.assertRaises(ValueError, guard.sample, *values)
                    self.assertRaises(ValueError, guard.sample, 8000, 8192, 60, 70)
                    json.dumps(guard.summary(), allow_nan=False)

    def test_hysteresis(self):
        for index, warning in enumerate((15000, 3072, 90, 90)):
            guard = runtime.Guard()
            values = [14700, 3500, 88, 88]
            self.assertEqual(guard.sample(*values), 'ok')
            high = values.copy()
            high[index] = warning
            self.assertEqual(guard.sample(*high), 'caution')
            self.assertEqual(guard.sample(*values), 'caution')
            self.assertEqual(guard.sample(14500, 4096, 85, 85), 'ok')
            self.assertEqual(guard.summary()['pressure_samples'], 2)

    def test_growth_and_extrema(self):
        guard = runtime.Guard()
        for used in [10, 12000, 100] * 10:
            guard.sample(used, 5000, 75, 68)
        self.assertFalse(guard.summary()['sustained_growth'])
        for used in range(101, 111):
            guard.sample(used, 4400, 70, 77)
        self.assertRaises(ValueError, guard.sample, 90, 2000, 70, 60)
        result = guard.summary()
        self.assertTrue(result['sustained_growth'])
        self.assertEqual(result['largest_rise_mib'], 10)
        self.assertEqual(result['start_used_mib'], 10)
        self.assertEqual(result['last_used_mib'], 90)
        self.assertEqual(result['samples'], 41)
        self.assertEqual(result['peak_used_mib'], 12000)
        self.assertEqual(result['min_available_ram_mib'], 2000)
        self.assertEqual(result['peak_junction_c'], 75)
        self.assertEqual(result['peak_memory_c'], 77)

    def test_synthetic_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gpu = root / '0000:0d:00.0'
            hw = gpu / 'hwmon/hwmon7'
            hw.mkdir(parents=True)
            self.addCleanup(setattr, runtime, 'MEMINFO', runtime.MEMINFO)
            runtime.MEMINFO = root / 'meminfo'
            runtime.MEMINFO.write_text('MemAvailable: 4194304 kB\n')
            (gpu / 'mem_info_vram_used').write_text('1572864')
            (hw / 'temp2_input').write_text('70500')
            read = runtime.read_sample
            self.assertRaises(ValueError, read, gpu, hw)
            (hw / 'temp3_input').write_text('72000')
            self.assertEqual(read(gpu, hw), (1.5, 4096, 70.5, 72))
            self.assertRaises(ValueError, read, gpu, root)
            self.assertRaises(ValueError, read, root, hw)
            for text in ('', 'MemAvailable: 99999 MB', 'MemAvailable: ? kB'):
                runtime.MEMINFO.write_text(text)
                self.assertRaises(ValueError, read, gpu, hw)


if __name__ == '__main__':
    unittest.main()
