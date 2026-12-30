import unittest
from speed_gate import screen


class Gate(unittest.TestCase):
    def test_boundary(self):
        self.assertTrue(screen(100, 100, 105, 105)[3])
        self.assertFalse(screen(100, 100, 104.999, 105)[3])

    def test_combined(self):
        self.assertTrue(screen(101.28,157.23,114.87,154.70)[3])
        self.assertFalse(screen(79.45,85.9,81.6,86.6)[3])
        self.assertTrue(screen(194.71,202.87,248.16,250.21)[3])
        for x in (0, -1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):screen(x,100,110,110)
