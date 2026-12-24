import unittest
from unittest.mock import patch

import fetch
import reference
import reference_check


class ReferenceTests(unittest.TestCase):
    def test_isolated_downloads(self):
        for key in fetch.REFERENCES:
            (row,) = fetch.records('models', key)
            self.assertNotIn(row, list(fetch.records('models', 'all')))
            self.assertEqual(list(fetch.records('engines', key)), list(fetch.records('engines', 'gemma')))

    @patch('reference.os.access', return_value=True)
    @patch('reference.fetch.valid', return_value=True)
    @patch('reference.subprocess.check_output', return_value='ROCm0: AMD Radeon RX 9070 XT')
    def test_modes(self, listing, valid, access):
        for key in fetch.REFERENCES:
            for mode, fa in [('baseline', 'off'), ('tuned', 'on')]:
                with patch.dict('os.environ', RF_REFERENCE=mode):
                    cmd = reference.command(key)
                    for flag, expected in [('-fa', fa), ('--alias', key), ('--host', '127.0.0.1'),
                                           ('--device', 'ROCm0'), ('-c', '4096')]:
                        self.assertEqual(cmd[cmd.index(flag) + 1], expected)
        listing.return_value += '\nROCm1: second'
        with self.assertRaises(SystemExit):
            reference.command('smol')
        valid.return_value = False
        with self.assertRaisesRegex(SystemExit, 'invalid'):
            reference.command('smol')

    def test_generation_vs_exact(self):
        for text, expected in [('4', True), ('The answer is 4.', False)]:
            reply = dict(choices=[dict(message=dict(content=text), finish_reason='stop')],
                         usage=dict(completion_tokens=3))
            with patch('reference_check.request', side_effect=[dict(data=[dict(id='smol')]), reply]):
                result = reference_check.check('smol')
                self.assertTrue(result['generation'])
                self.assertEqual(result['exact_answer'], expected)
