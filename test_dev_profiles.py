import unittest
from dev_profiles import plan

class DevelopmentProfiles(unittest.TestCase):
    def test_settings(self):
        cfg={'profile':'B','qwen4':{'width':8,'reserve_mib':1536,'cost_reserve_mib':2048}}
        self.assertEqual(plan('B','cost',[],cfg)[2]['STQ_RESERVE'],'2048')
        self.assertEqual(plan('B','qwen4',[],cfg)[2]['STQ_RESERVE'],'1536')
        with self.assertRaises(ValueError):plan('A','cost',[],cfg)

    def test_context(self):
        for task in ('qwen4:8','unknown:32','gemma:32@../../A'):
            with self.assertRaises(ValueError):plan('B','context',[task],{'profile':'B'})
        self.assertEqual(plan('B','context',['gemma:32@desktop'],{'profile':'B'})[1][-1],'gemma:32@desktop')
