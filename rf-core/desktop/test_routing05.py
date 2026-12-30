import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import routing05 as route
else:
    import routing05 as route


class RoutingTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, RF_CORE_POLICY='auto', RF_CORE_WORKLOAD='greedy-speed', clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.gpu, self.adapter = Mock(), Mock()
        modules = patch.dict(sys.modules, {'gpu_devices': self.gpu,
                            (__package__ + '.' if __package__ else '') + 'valinor05': self.adapter})
        modules.start()
        self.addCleanup(modules.stop)
        self.base = (Path.home() / 'RadeonFoundry/build/rf-final-validation',
                     ['tools/native-python/bin/python', '-B', 'ie-bench.py', '--serve', '32:6:p0.7'],
                     {'IE_INK_R17_Q4_VER': '0'}, 8097)

    def preserved(self, key=route.INKLING, window=32, used=300):
        plan, name, reason = route.select_plan(key, window, used, self.base)
        self.assertIs(plan, self.base)
        self.assertEqual(name, 'desktop')
        self.assertTrue(reason)

    def test_registry_and_evidence(self):
        core = Path(__file__).resolve().parents[1]
        self.assertEqual(set(route.EVIDENCE), set(json.loads((core/'models.json').read_text())))
        rows = json.loads((core.parent/'evidence/recheck1536.json').read_text())
        row, = [r for r in rows if r.get('repeatable')]
        self.assertEqual((row['model'], row['candidate_variant']), ('inkling', 'p65'))
        self.assertEqual(route.EVIDENCE[route.INKLING][:2],
                         (tuple(row['changes_pct']), row['matched_idle']))
        for key in set(route.EVIDENCE) - {route.INKLING} | {'unknown'}:
            self.preserved(key)
        self.adapter.cascade_plan.assert_not_called()

    def test_safe_unknown_and_chat(self):
        for policy in ('safe', 'unknown', 'experimental'):
            os.environ['RF_CORE_POLICY'] = policy
            self.preserved()
        del os.environ['RF_CORE_POLICY']
        self.preserved()
        os.environ['RF_CORE_POLICY'] = 'auto'
        del os.environ['RF_CORE_WORKLOAD']
        self.preserved()
        os.environ['RF_CORE_WORKLOAD'] = 'sampled-chat'
        self.preserved()
        self.gpu.primary.assert_not_called()

    def test_auto(self):
        self.preserved()
        os.environ['RF_INKLING_P65_TRIAL']='1'
        plan, name, _ = route.select_plan(route.INKLING, 32, 850, self.base)
        self.assertEqual(name, 'inkling-p65')
        with patch.dict(os.environ, RF_ROOT='/tmp/foundry-custom'):
            runtime=(Path('/tmp/foundry-custom/build/rf-core-runtime'), *self.base[1:])
            self.assertEqual(route.select_plan(route.INKLING,32,500,runtime)[1], 'inkling-p65')
        self.assertEqual(plan[1][-1], '32:6:p0.65')
        self.assertEqual(self.base[1][-1], '32:6:p0.7')
        self.assertEqual(plan[2:], self.base[2:])
        self.gpu.primary.side_effect = OSError()
        self.preserved()

    def test_guards(self):
        os.environ['RF_INKLING_P65_TRIAL']='1'
        for used in (0, -1, 851, float('nan'), None, True):
            self.preserved(used=used)
        for window in (64, 128, 256, 32.0):
            self.preserved(window=window)
        for gains, matched in [((2, 3), True), ((3, 2), True), ((3,), True), ((3, 3), False)]:
            with patch.dict(route.EVIDENCE, {route.INKLING: (gains, matched, 'unqualified')}):
                self.preserved()
        for spec in ('32:5:p0.7:t1:low', '32:6:p0.7:lean:rot', '32:6:p0.7:original'):
            self.base[1][-1] = spec
            self.preserved()
        self.base[1][-1] = '32:6:p0.7'
        self.base[2]['IE_INK_GLOB_KV'] = 'q4rot'
        self.preserved()
        self.gpu.primary.assert_not_called()

    def test_experimental(self):
        os.environ['RF_CORE_POLICY'] = 'experimental'
        self.preserved(route.CASCADE, 64)
        fn = self.adapter.cascade_plan
        fn.assert_not_called()
        fn.return_value = (Path('engine'), ['server'], {}, 8081)
        args = (route.CASCADE, 32, 300, self.base)
        self.assertEqual(route.select_plan(*args)[:2], (fn.return_value, 'valinor'))
        fn.assert_called_once_with(*args)
        fn.side_effect = ValueError('guard')
        self.preserved(route.CASCADE)


if __name__ == '__main__':
    unittest.main()
