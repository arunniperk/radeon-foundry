"""CPU-only: exercise generated bounds, dispatch and pinned patch without imports of EXL."""
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import muse_fuse05 as fuse


class MuseFuse(unittest.TestCase):
    def test_tile_partition(self):
        bounds = compile(dedent(fuse.BOUNDS), '<bounds>', 'exec')
        tl = SimpleNamespace(minimum=min, maximum=max, cdiv=lambda x, y: -(-x // y))
        seen = 0
        for width in (16, 32):
            for window in (-1, 0, 15, 2047, 2048):
                for length in (16, 17, 31, 32, 47, 48, 63, 64, 65, 255, 256, 257,
                               2047, 2048, 2049, 2063, 2064, 4097, 32767, 32768):
                    first = 0 if window < 0 else max(0, length - 16 - window) // width * width
                    for splits in (1, 3, 16):
                        span = tl.cdiv(length - first, splits * width) * width
                        for i in range(splits):
                            start = first + i * span
                            end = min(start + span, length)
                            env = dict(tl=tl, BLOCK_N=width, WINDOW_LEFT=window, q_len=16,
                                       total_k_len=length, n_start=start, n_end=end)
                            exec(bounds, env)
                            lo, hi = env['rf_lo'], env['rf_hi']
                            interior = range(lo, hi, width)
                            seen += len(interior)
                            original = list(range(start, end, width))
                            self.assertEqual(original, [*range(start, lo, width), *interior,
                                                        *range(hi, end, width)])
                            for n in interior:
                                self.assertLessEqual(n + width, end)
                                for q in range(length - 16, length):
                                    self.assertLessEqual(n + width - 1, q)
                                    if window >= 0:
                                        self.assertGreaterEqual(n, q - window)
        self.assertGreater(seen, 10000)

    def test_dispatch(self):
        stock, fast = object(), object()
        select = dedent(fuse.DISPATCH).split('\n', 1)[1]
        base = {fuse.STOCK: stock, fuse.FAST: fast, 'split_kernel': stock,
                'causal': True, 'bsz': 1, 'q_len': 16, 'qh': 32, 'kvh': 2,
                'hd': 128, 'block_n': 32, 'block_rows': 128}
        for change in ({}, {'block_n': 16}, {'causal': False}, {'bsz': 2}, {'kvh': 8},
                       {'q_len': 1}, {'block_rows': 96}, {'split_kernel': object()}):
            env = base | change
            expected = fast if not change or 'block_n' in change else env['split_kernel']
            exec(select, env)
            self.assertIs(env['split_kernel'], expected)

    def test_pinned_overlay_in_memory(self):
        root = (Path(__file__).resolve().parents[2] / 'rf-proof/src').resolve()
        exl = next(root.glob('exllamav3-603c31*'), None)
        if exl is None:
            self.skipTest('Pinned EXL checkout unavailable')
        dest = root / 'muse-fuse05-test-no-write'
        original = (exl / fuse.PAGED).read_text()
        with patch.object(fuse.shutil, 'copytree') as copy, patch.object(Path, 'write_text', autospec=True) as write:
            self.assertEqual(fuse.overlay(exl, dest), dest)
            copy.assert_called_once()
            files = dict(call.args for call in write.call_args_list)
        paged = files[dest / fuse.PAGED]
        bc = files[dest / fuse.BC]
        start = paged.index('@triton.jit\ndef ' + fuse.FAST)
        end = paged.index('\ndef decode_split_kernel_for(', start)
        self.assertEqual(paged[:start - 1] + paged[end:], original)
        kernel = paged[start:end]
        self.assertEqual(kernel.count('p = tl.where(valid,'), 2)
        self.assertEqual(kernel.count('acc7 = acc7 * alpha[:, None] + tl.dot'), 3)
        middle = kernel.split('range(rf_lo, rf_hi, BLOCK_N):')[1].split('for n0')[0]
        self.assertNotIn('mask', middle)
        self.assertNotIn('valid', middle)
        self.assertEqual(middle.count('tl.load('), 5)
        self.assertIn(fuse.DISPATCH, bc)
        self.assertIn(fuse.MARKER, bc)
        with self.assertRaises(ValueError):
            fuse.transform(paged, bc)

    def test_reject_before_copy(self):
        with patch.object(fuse.shutil, 'copytree') as copy, patch.object(Path, 'read_bytes', return_value=b'drift'):
            with self.assertRaisesRegex(ValueError, 'Unknown EXL'):
                fuse.overlay('source', 'unused-muse-fuse05')
            with self.assertRaisesRegex(ValueError, 'fresh destination'):
                fuse.overlay('source', 'source/inside')
            copy.assert_not_called()


if __name__ == '__main__':
    unittest.main()
