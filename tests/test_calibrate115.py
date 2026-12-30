import json
import unittest

from calibrate115 import BASE, PROFILE, WORKLOADS, choose
from speed_gate import screen
from pathlib import Path


def rates(pair, adventure, sqlite):
    for task, rate in zip(('adventure', 'sqlite'), (adventure, sqlite)):
        pair['tasks'][task] = dict(control=100, candidate=rate, gain_pct=round(rate-100, 4))
    a, b, gain, _ = screen(100, 100, adventure, sqlite)
    pair['pooled'] = dict(control=round(a, 2), candidate=round(b, 2), gain_pct=round(gain, 2))


class Calibration(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent.parent/'fixtures/calibration115.json').read_text())
        self.ram = self.data['ple115-ram']['pairs']

    def test_saved_profile(self):
        for task in WORKLOADS:
            result = choose(self.data, 32768, 700, task)
            self.assertEqual(result['selected'], 'fixed115')
            self.assertEqual(result['settings'], BASE)
            self.assertEqual(BASE['STQ_PLE'], 'direct')
            self.assertEqual(BASE['RF_SCALE'], '115')
            history = result['gains_pct']
            self.assertGreater(history['adventure']['draft115-tile4-groups32']['forward'], 5)
            self.assertLess(history['pooled']['ple115-ram']['reverse'], 0)
            json.dumps(result, allow_nan=False)

    def test_same_task_and_strict_threshold(self):
        rates(self.ram[0], 110, 90)
        rates(self.ram[1], 90, 110)
        self.data['ple115-ram']['confirmed'] = list(WORKLOADS)
        for task in WORKLOADS:
            self.assertEqual(choose(self.data, 24576, 700, task)['selected'], 'fixed115')
        for rate, expected in [(102, 'fixed115'), (102.00001, 'ple115-ram')]:
            rates(self.ram[1], rate, 90)
            self.assertEqual(choose(self.data, 24576, 700, 'adventure')['selected'], expected)
        self.assertEqual(choose(self.data, 24575, 700, 'adventure')['selected'], 'fixed115')

    def test_best_worst_order_only(self):
        for pair, rate in zip(self.ram, (130, 103)):
            rates(pair, rate, rate)
        for pair in self.data['ple115-rows']['pairs']:
            rates(pair, 104, 104)
        result = choose(self.data, 32768, 700)
        self.assertEqual(result['settings'], dict(BASE, STQ_ROWS='4194304'))

    def test_both_arms_and_answers(self):
        for pair in self.ram:
            rates(pair, 110, 110)
        self.assertEqual(choose(self.data, 32768, 700)['selected'], 'ple115-ram')
        for obj, key, value in [(self.ram[0]['arms'][0], 'peak_mib', 15851),
                                (self.ram[1]['arms'][0], 'hot_c', 100),
                                (self.ram[1], 'different_answers', ['exact'])]:
            old = obj[key]
            obj[key] = value
            self.assertEqual(choose(self.data, 32768, 700)['selected'], 'fixed115')
            obj[key] = old

    def test_invalid_inputs(self):
        for args in [(0, 700), (32768, 1101), (32768, True), (32768, 700, 'other')]:
            with self.assertRaises(ValueError):
                choose(self.data, *args)
        for obj, key, value in [(self.ram[1], 'reverse', False), (self.ram[0], 'scale', 100),
                                (self.ram[0], 'key', 'UNKNOWN'), (self.ram[0], 'arms', []),
                                (self.ram[0]['arms'][0], 'hot_c', float('nan')),
                                (self.ram[0]['pooled'], 'candidate', 500)]:
            old = obj[key]
            obj[key] = value
            with self.assertRaises(ValueError):
                choose(self.data, 32768, 700)
            obj[key] = old


if __name__ == '__main__':
    unittest.main()
