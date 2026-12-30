import json
from pathlib import Path
import tempfile
import unittest

import combo_report
import dense_report
from dev_profiles import plan


class ComboTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def pair(self, name, reverse=False):
        kernel = name.startswith('draft')
        mode = 'kernel' if kernel else 'cache'
        settings = {'profile': 'B'}
        _, cmd, opts = plan('B', mode, [name], settings)
        keys = tuple(cmd[-2:])
        if reverse:
            cmd[-2:] = keys[::-1]
        stem = name if kernel else 'cache115-' + name
        path = self.root/(stem + ('-reverse' if reverse else '-pair' if kernel else '') + '.log')
        dest = path.with_suffix('')
        dest.mkdir()
        self.dest = dest
        meta = dict(profile='B', settings=settings, command=cmd, options=opts, output=str(dest))
        (dest/'exit-code').write_text('0\n')
        lines = [str(dest)]
        for i, value in enumerate(cmd[-2:]):
            trial = value == keys[1]
            rows = [dict(task=str(j), check=True, tokens=1024, response={'content': 'private'})
                    for j in range(9)]
            rows[5].update(task='sqlite', decode_tok_s=102.001 if trial else 100)
            rows[8].update(task='adventure', decode_tok_s=102 if trial else 100)
            if trial:
                rows[2]['response']['content'] = 'different'
            result = dest/f'{i}.json'
            result.write_text(json.dumps(dict(results=rows)))
            (dest/f'{i}-sensors.json').write_text('[[200,60,70,80]]')
            lines.append(f"{value} {rows[8]['decode_tok_s']} {rows[5]['decode_tok_s']} 10 15000 {result}")
            with (dest/f"draft-115-{value if kernel else 'draft115'}.txt").open('a') as f:
                f.write('select 115 64 1 128\ncommit 64 128 100\n')
        run = dest/'run.log'
        run.write_text('\n'.join(lines))
        summary = dense_report.report(run, keys)
        path.write_text(json.dumps(meta, indent=2) + '\n' + json.dumps(summary, indent=2))
        return path

    def test_controls_and_strict_task_cutoff(self):
        for name, control in [('draft115-tile4', 'draft115'), ('draft115-tile4-groups32', 'draft115'),
                              ('draft115-tile4-groups48', 'draft115'), ('interval', '1'),
                              ('decay', '0.85'), ('swaps', 'auto'), ('rows','1048576'),
                              ('ram','direct'), ('drive','system')]:
            for reverse in (False, True):
                with self.subTest(name=name, reverse=reverse):
                    result = combo_report.report(self.pair(name, reverse))
                    self.assertEqual(result['control'], control)
                    self.assertEqual(result['keep'], ['sqlite'])
                    self.assertEqual(result['pooled']['control'], 100)
                    self.assertTrue(result['output_changed'])
                    self.assertEqual(result['different_answers'], ['2'])
                    self.assertNotIn('private', json.dumps(result))

    def test_missing_second_launch_or_wrong_scale(self):
        path = self.pair('decay')
        for data in ('select 115 64 1 100\n', 'select 100 64 1 100\n' * 2):
            (self.dest/'draft-115-draft115.txt').write_text(data)
            with self.assertRaises(ValueError):
                combo_report.report(path)

    def test_invalid_saved_run(self):
        path = self.pair('draft115-tile4', True)
        (self.dest/'0-sensors.json').write_text('[[200,60,100,80]]')
        with self.assertRaises(ValueError):
            combo_report.report(path)

    def test_reject_incomplete_counters(self):
        path=self.root/'counter.txt'
        for rest in ['', 'commit 128 190 140', 'commit 64 128 100\ncommit 128 190 90',
                     'commit 64 128 100\nselect 115 128 0 256']:
            path.write_text('select 115 64 1 128\n'+rest)
            with self.assertRaises(ValueError):combo_report.telemetry(path,1)

    def test_invalid_input(self):
        path = self.pair('swaps')
        text = path.read_text()
        for bad in (text.replace('"auto"', '"1"'), text.replace('"control": 100', '"control": 99'),
                    text[:-1], text + '\n{}'):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                combo_report.report(path)


if __name__ == '__main__':
    unittest.main()
