import unittest
from draft_cost05 import WindowCost, transform


class DraftCostTests(unittest.TestCase):
    def test_reject_invalid_observations(self):
        c = WindowCost(15)
        for w,t in [(16,.1),(-1,.1),(3,.5),(3,0),(3,float('nan'))]:
            c.observe(w,t)
        self.assertEqual(c.samples,{})
        self.assertEqual(c.choose([.5,float('nan')]),2)
        self.assertEqual(c.rounds,0)

    def test_calibrated_window(self):
        c = WindowCost(15)
        for _ in range(32):
            w = c.choose([1.]*15)
            c.observe(w,.01+w*.001)
        self.assertEqual(set(c.samples),{1,8,11,15})
        self.assertEqual(c.choose([1.]*15),15)
        self.assertEqual(c.choose([0.]*15),1)

    def test_unknown_runtime(self):
        with self.assertRaises(ValueError):
            transform('',1.)
