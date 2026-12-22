import unittest

from tune import checked_rate, recommend


class TuneTests(unittest.TestCase):
    def test_incomplete(self):
        self.assertEqual(checked_rate(1024, 70), 70.0)
        for tokens, rate in [(1023, 75), (0, 10), (1024, None), (1024, float('inf')), (1024, -1)]:
            with self.assertRaises(ValueError):
                checked_rate(tokens, rate)

    def test_paired_improvement(self):
        self.assertEqual(recommend([100,104,105,101]), 'candidate')

    def test_both_pairs_required(self):
        self.assertEqual(recommend([100,104,102,101]), 'control')
        self.assertEqual(recommend([100,102,102,100]), 'control')

    def test_unstable_control_or_candidate(self):
        self.assertEqual(recommend([69.3,69.9,69.4,57.4]), 'unstable')
        self.assertEqual(recommend([100,108,120,100]), 'unstable')

    def test_invalid(self):
        for rates in ([1,2,3], [1,2,0,3], [1,2,float('nan'),3]):
            with self.assertRaises(ValueError):
                recommend(rates)
