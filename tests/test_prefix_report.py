import unittest
from unittest.mock import patch
from qwen38 import config
from prefix_report import PROMPTS, summarize


class EditReport(unittest.TestCase):
    def test_prefill_independent_of_checkpoint(self):
        with patch.dict('os.environ', {'QWEN38_CHUNK':'6400','QWEN38_CHECKPOINT':'4096'}, clear=True):
            args = config(32768, 3)['args']
        self.assertEqual(args[args.index('--prefill')+1], '6400')
        self.assertEqual(args[args.index('--prompt-cache-every')+1], '4096')
        with patch.dict('os.environ', {'QWEN38_CHECKPOINT':'6400'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'checkpoint'): config(32768, 3)
        with patch.dict('os.environ', {}, clear=True):
            args = config(32768, 3)['args']
        self.assertEqual(args[args.index('--prefill')+1], 'auto')
        self.assertNotIn('--prompt-cache-every', args)

    def setUp(self):
        self.rows = [dict(key=k, question=q, ok=True, wall_s=2, usage=dict(prompt_tokens=100),
                          timings=dict(cache_n=i, prompt_n=100-i, prompt_ms=500))
                     for i, (k, q) in enumerate(PROMPTS)]

    def test_reuse(self):
        self.assertEqual(summarize([self.rows]*2)['fact_edit']['cached'], [3, 3])

    def test_stale(self):
        self.rows[-1]['ok'] = False
        with self.assertRaises(ValueError): summarize([self.rows])

    def test_counts(self):
        self.rows[0]['timings']['cache_n'] = 30
        with self.assertRaises(ValueError): summarize([self.rows])
