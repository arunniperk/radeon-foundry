import unittest

from q38_fast05 import MODES, options


class Qwen38FastTests(unittest.TestCase):
    def test_isolated_arms(self):
        base = dict(QWEN38_RESERVE='1536', QWEN38_PMIN='0.4',
                    QWEN38_CHUNK='4096', QWEN38_CHECKPOINT='4096')
        flags = {
            'fast-doorbell': 'STRATA_DOORBELL_STORE',
            'fast-coherent': 'STRATA_VERIFY_COHERENT',
            'fast-async': 'STRATA_VERIFY_ASYNC_LAUNCH',
            'fast-static': 'STRATA_POOL_STATIC',
        }
        self.assertEqual(MODES[0], 'fast-control')
        self.assertCountEqual(MODES, ['fast-control', *flags])
        self.assertEqual(options('fast-control'), base)
        for mode, flag in flags.items():
            with self.subTest(mode=mode):
                self.assertEqual(options(mode), {**base, flag: '1'})

    def test_launch_mutation_does_not_leak(self):
        for mode in MODES:
            env = options(mode)
            env.clear()
            self.assertEqual(options(mode)['QWEN38_RESERVE'], '1536')

    def test_reject_unknown_and_combined_modes(self):
        for mode in ('', None, 'control', 'fast-static+fast-async', 'fast-async ',
                     'STRATA_ROUTE_PRIOR=1', 'fast-control-1280'):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                options(mode)
