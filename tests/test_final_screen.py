import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import final_screen as screen


def launch(variant, speed):
    return dict(model='bolt', k=32, ctx=32768, variant=variant, idle=700,
                peak=15850, hot=99, check={'answer': '112'},
                runs=[dict(tokens=1024, decode=speed) for _ in range(2)],
                command=['/private/server', '--n-cpu-moe', '8',
                         '--spec-draft-n-max', variant[-1]])


class ScreenTest(unittest.TestCase):
    def test_candidate_overrides(self):
        row = launch('8-4', 80)
        self.assertEqual(screen.verify('bolt','8-4-p15',row),'mismatch')
        row['command'] += ['--spec-draft-p-min','0.15']
        self.assertEqual(screen.verify('bolt','8-4-p15',row),'verified')
        row['command'] = ['32:6:p0.7']
        self.assertEqual(screen.verify('inkling','r17',row),'mismatch')
        row['options'] = {'IE_INK_R17_Q4_VER':'1'}
        self.assertEqual(screen.verify('inkling','r17',row),'verified')

    def setUp(self):
        self.rows = [launch('8-4', 50), launch('8-3', 52),
                     launch('8-3', 53), launch('8-4', 51)]

    def screen(self):
        files = {Path(f'/private/bolt-32-{r["variant"]}-{i}/report.json'): json.dumps(r)
                 for i, r in enumerate(self.rows, 8)}

        def open_mock(path, *args, **kwargs):
            if path.name == 'bolt.log':
                return io.StringIO('/private\nignored')
            if path in files:
                return io.StringIO(files[path])
            raise FileNotFoundError('/private')

        with patch.object(Path, 'open', open_mock), patch.object(Path, 'glob', return_value=sorted(files)):
            output = screen.summarize('/private')
        self.assertNotIn('/private', json.dumps(output, allow_nan=False))
        self.assertFalse(output['promote_default'])
        self.assertEqual(output['series']['compact']['status'], 'incomplete')
        return output['series']['bolt']

    def test_numeric_order_and_comparisons(self):
        del self.rows[0]['hot']
        result = self.screen()
        self.assertEqual([r['index'] for r in result['trials']], [8, 9, 10, 11])
        self.assertTrue(result['retain'])
        self.assertEqual(result['vs_a_pct'][0], 4)
        self.assertAlmostEqual(result['vs_a_pct'][1], 200/51)
        self.assertLess(max(result['vs_experimental_pct']), 0)

    def test_strict_and_repeated(self):
        self.rows[1] = launch('8-3', 51)
        self.assertFalse(self.screen()['retain'])
        self.rows[1] = launch('8-3', 51.00001)
        self.assertTrue(self.screen()['retain'])
        self.rows[2] = launch('8-3', 52)
        self.assertFalse(self.screen()['retain'])

    def test_harmonic_rate(self):
        self.rows[1]['runs'][0]['decode'] = 156
        self.assertEqual(self.screen()['trials'][1]['decode'], 78)

    def test_reject_invalid_launch(self):
        for change in (dict(k=64), dict(ctx=32767), dict(hot=100), dict(idle=0),
                       dict(idle=1351), dict(peak=15851), dict(error='/private'),
                       dict(check={'answer': '1120'}), dict(variant='/private'),
                       dict(command=['--n-cpu-moe', '7']), dict(runs=None),
                       dict(runs=[dict(tokens=1023, decode=52)]*2),
                       dict(runs=[dict(tokens=1024, decode=float('nan'))]*2)):
            with self.subTest(change=change):
                self.rows[1] = dict(launch('8-3', 52), **change)
                self.assertEqual(self.screen()['status'], 'invalid')

    def test_wrong_order_or_missing(self):
        self.rows.reverse()
        self.rows[2], self.rows[3] = self.rows[3], self.rows[2]
        self.assertEqual(self.screen()['status'], 'invalid')
        self.rows.pop()
        self.assertEqual(self.screen()['status'], 'incomplete')

    def test_launcher_settings(self):
        for model, variant, args, opts in (
            ('compact', '0-344-stock', [], dict(RF_EXL_SPLIT='344', COMPACT_EXL_SPEC='32:0:1024:stock:q4')),
            ('qwen38', '3-2304-0.4', ['32', '3'], dict(QWEN38_PMIN='0.4', QWEN38_RESERVE='2304')),
            ('glimmer', '15-dynamic', [], dict(GLIMMER_SPEC='32:15:1024:dynamic:q4')),
            ('inkling', 'greedy', ['--serve', '32:6:p0.7'], {}),
        ):
            with self.subTest(model=model):
                row = dict(command=args, options=opts)
                self.assertEqual(screen.verify(model, variant, row), 'verified')
                if args:
                    args[-1] = 'wrong'
                else:
                    opts[next(iter(opts))] = 'wrong'
                self.assertEqual(screen.verify(model, variant, row), 'mismatch')


if __name__ == '__main__':
    unittest.main()
