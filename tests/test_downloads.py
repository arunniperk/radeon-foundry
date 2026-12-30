import contextlib
import io
import unittest
from unittest.mock import patch

import downloads


class MenuTests(unittest.TestCase):
    def test_sizes_and_coverage(self):
        packs = downloads.catalog()
        files = downloads.catalog(True)
        self.assertEqual(len(packs), 15)
        self.assertEqual(len({e[1] for e in files}), 49)
        self.assertEqual(len(files), 49)
        self.assertEqual([e[0] for e in files], sorted(e[0] for e in files))
        for total, _, _, rows in packs:
            self.assertEqual(total, sum(row[0] for row in rows))
            self.assertEqual(rows, sorted(rows))
        self.assertEqual(next(p[:2] for p in packs if p[1] in downloads.NAMES), (105454432, 'smol'))

    def invoke(self, *args):
        with patch('sys.argv', ['downloads.py', *args]), patch('os.chdir'), \
                patch('os.geteuid', return_value=1000), contextlib.redirect_stdout(io.StringIO()):
            downloads.main()

    def test_plan_and_decline(self):
        with patch('fetch.download') as transfer, patch('builtins.input', return_value='') as prompt:
            self.invoke('smol', '--plan')
            self.invoke('--files', '--plan')
            prompt.assert_not_called()
            self.invoke('qwen38')
            transfer.assert_not_called()

    def test_single_file(self):
        with patch('fetch.download') as transfer, patch('builtins.input', return_value='y'):
            self.invoke('--files', '1')
            transfer.assert_called_once_with(*downloads.catalog(True)[0][3][0][1:])
