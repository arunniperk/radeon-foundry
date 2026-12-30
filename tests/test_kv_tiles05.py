import math
from pathlib import Path
import unittest

import kv_tiles05 as kv


class TilesTest(unittest.TestCase):
    def test_reject_drift(self):
        with self.assertRaises(ValueError):
            kv.generate(b'changed source')

    def test_local_patch(self):
        target = Path(__file__).resolve().parents[3] / 'src' / ('caldera-' + kv.REV) / kv.TARGET
        if not target.exists():
            self.skipTest('pinned local Caldera checkout unavailable')
        diff = kv.generate(target.read_bytes())
        self.assertEqual(diff.count('+    for (int c = 0; c < active_chunks; ++c)'), 2)
        self.assertEqual(diff.count('+    int active_chunks = n_chunks;'), 1)
        self.assertIn('blockIdx.y * kStepCount + kStepWidth', diff)
        self.assertIn('attn_gated, xq, steps);', diff)
        self.assertEqual(sum(line.startswith('-') for line in diff.splitlines()), 5)

    def test_sparse_merge(self):
        # Model a single dimension. Include missing pages inside the active span,
        # empty queries, partial tiles and two KV heads with different offsets.
        for cap in (1, 64, 65, 191, 257, 4096):
            stride = (cap + 63) // 64
            for width in sorted({0, 1, 63, 64, 65, 129, cap - 1, cap}):
                if width > cap:
                    continue
                active = min(stride, 1 + (width - 1) // 64) if width else 0
                slots = [None if c * 64 >= width or c % 3 == 1 else (c - head, 2 + head + c)
                         for head in range(2) for c in range(stride)]

                def merge(head, count):
                    rows = [r for r in slots[head * stride:head * stride + count] if r]
                    if not rows:
                        return 0.0
                    peak = max(m for m, _ in rows)
                    weights = [math.exp(m - peak) for m, _ in rows]
                    return sum(w * v for w, (_, v) in zip(weights, rows)) / sum(weights)

                self.assertEqual(active, sum(c * 64 < width for c in range(stride)))
                for head in range(2):
                    self.assertEqual(merge(head, stride), merge(head, active))


if __name__ == '__main__':
    unittest.main()
