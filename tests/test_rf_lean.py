import unittest
from scripts.rf_lean import configuration, endpoint


class Lean(unittest.TestCase):
    def test_address(self):
        self.assertEqual(endpoint('https://10.0.0.1:11442/v1'), ('10.0.0.1', 11442))
        for url in ['http://10.0.0.1:11442/v1', 'https://8.8.8.8:11442/v1', 'https://10.0.0.1:0/v1']:
            with self.assertRaises(ValueError):
                endpoint(url)

    def test_active_and_headroom(self):
        rows = [dict(id='gemma4-26b', loaded=False), dict(id='qwen4-35b', loaded=True, context_length=131072)]
        config = configuration(rows, 'fixture', '/fixture/agent.key')
        self.assertEqual(config['model'], 'rf-lan/qwen4-35b')
        provider = config['providers']['rf-lan']
        self.assertEqual(provider['settings']['apiKey'], '{file:/fixture/agent.key}')
        self.assertEqual(provider['models']['qwen4-35b']['limit']['input'], 122880)
        with self.assertRaises(ValueError):
            configuration(rows[:1], 'fixture', 'key')

    def test_legacy(self):
        config = configuration([dict(id='other'), dict(id='gemma4-26b')], 'fixture', 'key')
        self.assertEqual(config['model'], 'rf-lan/gemma4-26b')
