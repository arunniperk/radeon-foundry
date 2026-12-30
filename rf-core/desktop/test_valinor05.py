import io
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import valinor05 as v
else:
    import valinor05 as v


class CascadeTests(unittest.TestCase):
    def setUp(self):
        self.devices = Mock()
        self.enterContext(patch.dict('sys.modules', gpu_devices=self.devices))
        self.verify = self.enterContext(patch.object(v, '_verify'))
        self.access = self.enterContext(patch.object(v.os, 'access', return_value=True))
        self.args = ['build/nemo-hip/bin/llama-server', '-m', str(v.TARGET), '--alias', v.KEY,
                     '--host', '127.0.0.1', '--port', '8081', '-c', '32768',
                     '--fit-target', '1536', '--n-cpu-moe', '16']
        self.base = (v.Path('/baseline'), self.args, {'LD_LIBRARY_PATH': 'native', 'OTHER': 'ignored'}, 8081)

    def test_measured_route(self):
        original = self.args.copy()
        cwd, args, env, port = v.cascade_plan(v.KEY, 32, 305, self.base)
        self.devices.primary.assert_called_once_with()
        self.assertEqual((cwd, port), (v.ENGINE, 8081))
        self.assertEqual(args, ['hip/bin/llama-server', '-m', str(v.TARGET), '--alias', v.KEY,
                                '--host', '127.0.0.1', '--port', '8081', '-np', '1', '-t', '8',
                                '-c', '32768', '--fit-target', '1536', '--jinja', '-b', '512',
                                '-ub', '256', '--moe-tail-skip', '0', '--cache-ram', '0',
                                '-md', str(v.DRAFT), '--spec-type', 'draft-dflash', '--spec-draft-n-max', '7'])
        self.assertEqual(env, dict(LLAMA_TP='0', LLAMA_PLE_RAM='0', GGML_CUDA_MOE_CACHE_RESERVE_MB='1536',
                                   LLAMA_DFLASH_WEIGHT_Q4='1', LLAMA_DFLASH_HEAD_Q4='1',
                                   GGML_CUDA_MOE_CACHE_BUDGET_MB='9728'))
        self.assertEqual(original, self.args)
        self.assertEqual(self.verify.call_count, len(v.BIN_HASHES) + 2)
        self.assertEqual([c.args[0] for c in self.verify.call_args_list[-2:]], [v.DRAFT, v.TARGET])

    def test_unsupported(self):
        for used in (None, True, -1, 0, float('nan'), float('inf'), 800.01):
            with self.subTest(used=used), self.assertRaisesRegex(ValueError, 'VRAM'):
                v.cascade_plan(v.KEY, 32, used, self.base)
        for key, k in [('other', 32), (v.KEY, 16), (v.KEY, 64), (v.KEY, 32.0)]:
            with self.assertRaisesRegex(ValueError, '32K'):
                v.cascade_plan(key, k, 300, self.base)
        for bad in ('32768', '1536', str(v.TARGET), '127.0.0.1'):
            args = ['wrong' if arg == bad else arg for arg in self.args]
            with self.assertRaisesRegex(ValueError, 'baseline'):
                v.cascade_plan(v.KEY, 32, 300, (v.ENGINE, args, {}, 8081))
        self.devices.primary.assert_not_called()

    def test_missing_gpu_or_artifacts(self):
        self.devices.primary.side_effect = OSError()
        with self.assertRaisesRegex(ValueError, 'gfx1201'):
            v.cascade_plan(v.KEY, 32, 300, self.base)
        self.devices.primary.side_effect = None
        self.access.return_value = False
        with self.assertRaisesRegex(ValueError, 'executable'):
            v.cascade_plan(v.KEY, 32, 300, self.base)
        self.access.return_value = True
        self.verify.side_effect = OSError()
        with self.assertRaisesRegex(ValueError, 'artifacts'):
            v.cascade_plan(v.KEY, 32, 300, self.base)


class DigestTests(unittest.TestCase):
    def test_size_and_digest(self):
        path = Mock()
        path.stat.return_value.st_size = 3
        path.open.side_effect = lambda mode: io.BytesIO(b'abc')
        digest = 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
        v._verify(path, digest, 3)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            v._verify(path, '0' * 64, 3)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            v._verify(path, digest, 4)


if __name__ == '__main__':
    unittest.main()
