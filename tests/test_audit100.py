import json
from pathlib import Path
import unittest

from audit100 import audit, check


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((Path(__file__).parent.parent / 'evidence/target100.json').read_text())

    def test_all_three(self):
        result = audit(self.data)
        self.assertEqual(set(result), {'glimmer', 'compact', 'qwen38'})
        self.assertTrue(all(r['replies'] >= 5 * r['launches'] for r in result.values()))

    def test_bad_evidence(self):
        sample = self.data['muse']['screen'][0]
        for override in [dict(tokens_per_reply=512), dict(peak_mib=15851), dict(hot_c=100),
                         dict(stable=not sample['stable']), dict(pooled_tps=1000)]:
            with self.assertRaises(ValueError):
                check({**sample, **override})

    def test_no_false_promotion(self):
        trial = self.data['muse']
        pair = trial['confirmation']
        with self.assertRaises(ValueError):
            audit({'muse': {**trial, 'confirmation': {**pair, 'eligible': not pair['eligible']}}})
