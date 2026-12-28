import json
import tempfile
import unittest
from pathlib import Path

from octa_report import screen


class ScreenTest(unittest.TestCase):
    def setUp(self):
        f = tempfile.TemporaryDirectory()
        self.addCleanup(f.cleanup)
        self.root = Path(f.name)
        self.write('board', peak=15850, hot=99)
        self.write('warm', valid=True)
        for name, rate in [('adventure', 100), ('sqlite', 200)]:
            self.write(name, tokens=1024, stats={'decode_tps': rate}, answer='private')

    def write(self, name, **values):
        (self.root / (name+'.json')).write_text(json.dumps(values))

    def test_weighting(self):
        row = screen(self.root, 'test')
        self.assertEqual(row['combined'], 133.33)
        self.assertIsNone(row['strict'])
        self.assertNotIn('private', json.dumps(row))

    def test_cutoff_after_decode(self):
        (self.root/'cutoff').touch()
        with self.assertRaises(ValueError):
            screen(self.root, 'test')

    def test_unsafe(self):
        for peak, hot in [(15850.1, 90), (15100, 100)]:
            self.write('board', peak=peak, hot=hot)
            with self.assertRaises(ValueError):
                screen(self.root, 'test')

    def test_short_request(self):
        self.write('sqlite', tokens=1023, stats={'decode_tps': 200})
        with self.assertRaises(ValueError):
            screen(self.root, 'test')
