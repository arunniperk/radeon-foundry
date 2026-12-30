import unittest
import gemma_bridge05 as bridge


class WorkerTest(unittest.TestCase):
    def test_request(self):
        body = {'messages':[dict(role='user',content='14 × 8?')], 'max_tokens':128}
        count, payload = bridge.request(body).decode().split()
        self.assertEqual(count,'128')
        self.assertIn('14 × 8?', bytes.fromhex(payload).decode())
        for text in ('', '<turn|>', '<|think|>'):
            body['messages'][0]['content']=text
            with self.assertRaises(ValueError):bridge.request(body)

    def test_split_markers_and_unicode(self):
        text='<|channel>thought\nπ<channel|>112<turn|>'
        lines=[b'T '+bytes([i]).hex().encode()+b'\n' for i in text.encode()]+[b'DONE 50 8 0.5 stop\n']
        packets=list(bridge.packets(lines,True))
        for field,expected in [('reasoning_content','π'),('content','112')]:
            self.assertEqual(''.join(p['choices'][0]['delta'].get(field,'') for p in packets),expected)
        self.assertEqual(packets[-1]['usage']['total_tokens'],58)
        result=list(bridge.packets(lines,False))[0]
        self.assertEqual(result['choices'][0]['message']['content'],'112')

    def test_reject_truncated_worker(self):
        with self.assertRaises(RuntimeError):list(bridge.packets([b'T 31\n'],True))
        with self.assertRaises(ValueError):list(bridge.packets([b'ERROR context\n'],False))

    def test_sampling_requires_standard_route(self):
        self.assertTrue(bridge.eligible({'temperature':0}))
        for item in ({'temperature':0.2},{'n':2},{'tools':['test']},{'stop':['end']}):
            self.assertFalse(bridge.eligible(item))
