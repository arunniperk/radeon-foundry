import unittest

from community_report import report


class ReportTests(unittest.TestCase):
    def test_allowlist(self):
        result = report({'bolt': {'decode_tok_s': 62.267, 'board_peak_mib': 15815,
                                 'source': '/home/private', 'whole_trial': {
                                     'launch_overrides': {'private': 'private'},
                                     'power_w': {'mean': 119.26}}},
                         'inkling': {'error': 'private'}})
        self.assertNotIn('private', result)
        self.assertIn('bolt | 62.27 | 15815 | 119.3', result)
        self.assertIn('inkling | Failed', result)

    def test_missing_power(self):
        self.assertIn('100.00 | 15000 | —', report({
            'qwen4': {'decode_tok_s': 100, 'board_peak_mib': 15000}}))

    def test_reject_invalid_metrics(self):
        for value in [False, -1, 0, 'private', float('nan'), float('inf')]:
            with self.assertRaises(ValueError):
                report({'gemma': {'decode_tok_s': value, 'board_peak_mib': 13000}})
        with self.assertRaises(ValueError):
            report({'unknown': {'error': 'private'}})
