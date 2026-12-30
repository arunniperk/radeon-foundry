import unittest
from route_replay import place, replay


class RouteTests(unittest.TestCase):
    def test_budget(self):
        sizes=[8,2]+[1]*510
        counts={0:3,1:2}
        self.assertEqual(place(counts,sizes,8,'frequency'),{0})
        self.assertEqual(place(counts,sizes,8,'reuse_per_byte'),{1})

    def test_no_lookahead(self):
        def record(ids): return '0 1 2 '+'0 '*15+ids
        lines=['1 '*512,'request',record('0'),'request',record('1 1'),record('1')]
        totals=replay(iter(lines),1)['policies']
        self.assertEqual(totals['uniform']['misses'],2)
        self.assertEqual(totals['recorded']['misses'],0)
