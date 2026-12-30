"""CPU-only; never import EXL3 or load model weights."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import mistral_fast05 as fast


MODEL = 'NemoChonk-Nano-95B-A7B-EXL3-SC2.60bpw'
ENV = dict(RF_EXL_PROFILE='compact', RF_MISTRAL_FAST05='1', EXL3_MOE_CPU_SWAP='0')


def layer(i, size=100, floor=1):
    # Identical marginal probability at rank 144, different CPU tail loads.
    tail = [0.01] * (368 if i % 2 else 20)
    probs = [(10 - sum(tail) - .32) / 112] * 112 + [.01] * 32 + tail
    probs += [0.] * (512 - len(probs))
    m = SimpleNamespace(key=str(i), num_experts=512, num_experts_per_tok=10,
                        alt_residual_channel=True, cpu_split_first=None, cpu_offload=False,
                        _cpu_incompatible=lambda split: None)
    return m, 512, 368, size, probs, floor


class Placement(unittest.TestCase):
    def test_direction_limit_and_input_preservation(self):
        stock = [144, 144]
        items = [layer(0), layer(1)]
        original = [item[4][:] for item in items]
        self.assertEqual(fast._rf_exposed05(items, stock), [112, 176])
        self.assertEqual(stock, [144, 144])
        self.assertEqual([item[4] for item in items], original)

    def test_floor_and_bytes(self):
        self.assertEqual(fast._rf_exposed05([layer(0, floor=142), layer(1)], [144]*2), [142, 146])
        self.assertEqual(fast._rf_exposed05([layer(0), layer(1, size=99)], [144]*2), [144]*2)

    def test_limit_on_extra_cpu_work(self):
        a, b = layer(0), layer(1)
        a[4][:144] = [9.8 / 144] * 144
        g = fast._rf_exposed05([a, b], [144]*2)
        self.assertEqual(sum(g), 288)
        self.assertLessEqual(sum(a[4][g[0]:]) + sum(b[4][g[1]:]), 3.88 * 1.015)

    def test_refuse_unknown_revision(self):
        with self.assertRaises(ValueError):
            fast.patched(b'unreviewed')

    def test_scope(self):
        items = [layer(i) for i in range(28)]
        cfg = SimpleNamespace(directory=MODEL)
        stock = [144]*28
        with patch.dict(os.environ, {}, clear=True):
            self.assertIs(fast._rf_plan05(cfg, items, items, stock), stock)
        for change in (dict(RF_EXL_PROFILE='glimmer'), dict(EXL3_MOE_CPU_SWAP='1'),
                       dict(EXL3_MOE_CPU_SPLIT_STATS='other'), dict(EXL3_MOE_EARLY_ISSUE='0')):
            with patch.dict(os.environ, ENV | change, clear=True), self.assertRaises(ValueError):
                fast._rf_plan05(cfg, items, items, stock)
        with patch.dict(os.environ, ENV, clear=True), self.assertRaises(ValueError):
            fast._rf_plan05(cfg, items[:-1], items, stock)

    def test_local_planner(self):
        root = Path(__file__).resolve().parent.parent.parent / 'rf-proof/src'
        path = next(root.glob('exllamav3-603c31*/exllamav3/modules/block_sparse_mlp_cpu.py'), None)
        if path is None:
            self.skipTest('Private EXL3 checkout unavailable')
        source = fast.patched(path.read_bytes())
        items = [layer(i) for i in range(28)]
        stats = {m.key: p for m, _, _, _, p, _ in items}
        cfg = SimpleNamespace(directory=MODEL, infer_params=SimpleNamespace())
        ns = dict(os=os, BlockSparseMLP_CPU=SimpleNamespace, cpu_budget=lambda ip: (0, 368),
                  _expert_bytes_from_header=lambda m: 100, _load_split_stats=lambda *a, **k: stats,
                  _valid_layer_counts=lambda counts, n: counts)
        exec(source[source.index('def plan_heterogeneous_cpu_split('):source.index('def cpu_budget(')], ns)
        exec(source[source.index('def _rf_exposed05('):], ns)
        modules = [[item[0] for item in items]]
        with patch.dict(os.environ, ENV, clear=True):
            def plan():
                ns['plan_heterogeneous_cpu_split'](cfg, modules)
                return cfg.infer_params.moe_cpu_split_plan['text']
            result = plan()
            self.assertEqual(sum(result.values()), 28 * 368)
            os.environ['RF_MISTRAL_FAST05'] = '0'
            self.assertNotEqual(result, plan())
            os.environ['RF_MISTRAL_FAST05'] = '1'
            stats.clear()
            with self.assertRaises(ValueError):
                plan()


if __name__ == '__main__':
    unittest.main()
