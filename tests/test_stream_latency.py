import unittest
from stream_latency import observe


class ArrivalTests(unittest.TestCase):
    def test_role_and_usage_do_not_count(self):
        events = [b'data: {"choices":[{"delta":{"role":"assistant"}}]}',
                  b'data: {"choices":[{"delta":{"reasoning_content":"abc"}}]}',
                  b'data: {"choices":[{"delta":{"content":"K235"},"finish_reason":"stop"}]}',
                  b'data: {"choices":[]}', b'data: [DONE]']
        report, answer = observe(events, 10, iter([11, 11.25]).__next__)
        self.assertEqual(answer, 'K235')
        self.assertEqual(report['first_chunk_ms'], 1000)
        self.assertEqual(report['second_gap_ms'], 250)
        self.assertEqual(report['chunks'], 2)

    def test_incomplete_stream(self):
        with self.assertRaises(ValueError):
            observe([b'data: [DONE]'], 0)
