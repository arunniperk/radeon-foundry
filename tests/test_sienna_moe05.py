"""Exercise the patched sweep and tick with CPU-only stubs, without importing EXL3."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import sienna_moe05 as builder


ENV = dict(RF_SIENNA_MOE05='1', RF_EXL_PROFILE='compact', EXL3_MOE_CPU_SWAP='1',
           EXL3_MOE_CPU_PROMOTE='0', EXL3_MOE_CPU_SWAP_MAX='2')


class SweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (builder.SOURCE / builder.MODULE).is_file():
            raise unittest.SkipTest('Optional local expert runtime is absent')
        cls.data = (builder.SOURCE / builder.MODULE).read_bytes()
        cls.text = builder.patched(cls.data)

    def runtime(self, env):
        context = dict(os=SimpleNamespace(environ=env, path=os.path), __file__='overlay/exllamav3/modules/cpu.py',
                       torch=SimpleNamespace(cuda=SimpleNamespace(synchronize=Mock())),
                       _STATS_SAVE_INTERVAL=4096)
        text = self.text
        exec(text[text.index('EXPERT_STATS_DIR = None'):text.index('def _expert_stats_path')], context)
        exec(text[text.index('def run_pending_swap_sweeps'):text.index('def register_split_module')], context)
        exec('class Layer:\n' + text[text.index('    def _split_swap_tick('):
                                       text.index('    def _split_sweep_layer(self')], context)
        return SimpleNamespace(**context)

    def setUp(self):
        self.rt = self.runtime(ENV)
        self.layers = [self.rt.Layer() for _ in range(4)]
        self.ip = SimpleNamespace(moe_cpu_swap_modules=self.layers)
        self.calls = []
        for i, layer in enumerate(self.layers):
            layer.device = SimpleNamespace(index=i % 2)
            layer._split_spares = 0
            layer._split_hist = Mock()
            def sweep(limit, i=i, layer=layer):
                self.calls.append((i, limit))
                layer._split_hist.mul_(0.5)
                return 1
            layer._split_sweep_layer = sweep

    def drain(self, rt=None):
        self.ip.moe_cpu_swap_pending = True
        (rt or self.rt).run_pending_swap_sweeps(self.ip)
        self.assertFalse(self.ip.moe_cpu_swap_pending)

    def test_rotation_decay_and_sync(self):
        with patch('time.perf_counter', return_value=0):
            self.drain()
            for layer in self.layers:
                layer._split_hist.mul_.assert_called_once_with(0.5)
            self.assertEqual([c.args for c in self.rt.torch.cuda.synchronize.call_args_list], [(0,), (1,)])
            self.drain()
        self.assertEqual(self.calls, [(0, 1), (1, 1), (2, 1), (3, 1)])

    def test_slow_layer_and_zero_budget(self):
        with patch('time.perf_counter', side_effect=[0, .006, .007, .008]):
            self.drain()
        self.drain(self.runtime(dict(ENV, EXL3_MOE_CPU_SWAP_MAX='0')))
        self.assertEqual(self.calls, [(0, 1)])
        self.assertEqual(self.ip._sienna_next, 1)
        self.assertTrue(all(m._split_hist.mul_.call_count == 2 for m in self.layers))

    def test_no_mid_generation_swaps(self):
        layer = self.layers[0]
        layer.config = SimpleNamespace(infer_params=self.ip)
        layer.cpu_host = SimpleNamespace(stream_min_rows=16)
        layer._split_submit_rows = 1
        layer._swap_tick_count = layer._split_step_count = 511
        layer._split_swap_tick()
        self.assertTrue(self.ip.moe_cpu_swap_pending)
        self.assertFalse(self.calls)

    def test_opt_in_and_stock_loop(self):
        for key in ENV.keys() - {'EXL3_MOE_CPU_SWAP_MAX'}:
            rt = self.runtime({k: v for k, v in ENV.items() if k != key})
            self.assertFalse(rt._sienna05)
            self.assertIsNone(rt.EXPERT_STATS_DIR)
            self.calls.clear()
            self.drain(rt)
            self.assertEqual(self.calls, [(0, 2), (1, 1)])

    def test_reject_drift_and_bad_deadline(self):
        with self.assertRaises(ValueError):
            builder.patched(self.data + b'\n')
        for value in ('nan', 'inf', '0', '-1', 'bad'):
            with self.assertRaises(ValueError):
                self.runtime(dict(ENV, RF_SIENNA_SWEEP_MS=value))


if __name__ == '__main__':
    unittest.main()
