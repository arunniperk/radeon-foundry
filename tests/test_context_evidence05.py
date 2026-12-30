"""Synthetic JSONL only; no desktop service or GPU required."""
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import context_evidence05 as evidence


class ContextEvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        models = ('qwen4-35b', 'inkling-2-mini', 'gemma4-26b', 'nemotron-cascade-3-30b',
                  'qwen38-122b', 'muse-glimmer-30b', 'mistral5-nano-95b')
        self.rows = [dict(model=m, window=k, tokens=k*1024 - (256 if k > 32 and m in models[-2:] else 0),
                          ok=True, route='desktop', policy='safe', peak=15000, hot=82,
                          loaded_s=3.1, seconds=5.5, private='SECRET')
                     for k in (32, 64, 128, 256) for m in models]

    def write(self, rows, name='primary'):
        path = self.root / name
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
        return path

    def cli(self, *args, success=False):
        out = io.StringIO()
        with redirect_stdout(out):
            code = evidence.main(list(map(str, args)))
        self.assertNotIn('SECRET', out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if success else 1)
        self.assertIs(report['ok'], success)
        return report

    def test_split_matrix(self):
        report = self.cli(self.write(self.rows[7:]), self.write(self.rows[:7], 'small'), success=True)
        self.assertEqual((report['passed'], report['repeats']), (28, 0))
        self.assertEqual(report['results'][-1]['tokens'], 261888)

    def test_explicit_matching_repeat_only(self):
        repeat = dict(self.rows[0], hot=70)
        self.rows[0]['ok'] = False
        first = self.write(self.rows)
        self.cli(first)
        for rows in ([self.rows[0]], [repeat, repeat], [self.rows[1]], [dict(repeat, policy='auto')],
                     [dict(repeat, hot=100)], [repeat, self.rows[1]]):
            self.cli(first, '--repeat', self.write(rows, 'retry'))
        retry = self.write([repeat], 'retry')
        self.cli(first, retry)
        report = self.cli(first, '--repeat', retry, success=True)
        self.assertEqual(report['repeats'], 1)
        row = report['results'][0]
        self.assertTrue(row['repeated'] and row['ok'] and not row['first_ok'])
        self.assertEqual(row['hot'], 82)

    def test_invalid_attempt_cannot_be_repaired(self):
        retry = self.write([self.rows[-1]], 'retry')
        for changes in (dict(peak=15851), dict(hot=100), dict(tokens=262144),
                        dict(error='SECRET'), dict(peak=0), dict(hot=None)):
            bad = dict(self.rows[-1], ok=False, **changes)
            self.cli(self.write(self.rows[:-1] + [bad]), '--repeat', retry)

    def test_missing_duplicate_and_malformed(self):
        self.cli(self.root / 'SECRET')
        for rows in ([], self.rows[:-1], self.rows + self.rows[:1], [None]):
            self.cli(self.write(rows))
        for text in ('SECRET', '{"ok":false,"ok":true}', '[' * 2000):
            path = self.write(self.rows)
            with path.open('a') as out:
                out.write(text)
            self.cli(path)

    def test_strict_fields(self):
        for field, value in [('ok', 1), ('model', 'SECRET'), ('window', 32.0), ('tokens', 32768.0),
                             ('peak', True), ('hot', float('nan')), ('seconds', float('inf')),
                             ('loaded_s', 6), ('policy', 'SECRET'), ('route', 'valinor'),
                             ('error', 'SECRET')]:
            with self.subTest(field=field):
                self.cli(self.write([dict(self.rows[0], **{field: value})] + self.rows[1:]))


if __name__ == '__main__':
    unittest.main()
