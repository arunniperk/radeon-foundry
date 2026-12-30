import unittest
from dev_profiles import plan

class DevelopmentProfiles(unittest.TestCase):
    def test_fixed_threshold(self):
        for name in ['draft115-tile4','draft115-tile4-groups32','draft115-tile4-groups48']:
            _,cmd,env=plan('B','kernel',[name],{'profile':'B'})
            self.assertEqual(cmd[-3:],['RF_SAVED_KERNEL','draft115',name])
            self.assertEqual(env['RF_SCALE'],'115')

    def test_cache_pairs(self):
        for name in ('interval','decay','swaps'):
            _,cmd,env=plan('B','cache',[name],{'profile':'B'})
            self.assertEqual(env['RF_SCALE'],'115')
            self.assertEqual(env['RF_SAVED_KERNEL'],'draft115')
            self.assertTrue(cmd[-3].startswith('STQ_'))
            with self.assertRaises(ValueError):plan('A','cache',[name],{'profile':'A'})
    def test_saved_kernels(self):
        for name in ('tile4','groups32','groups48','draft115'):
            opts=plan('B','kernel',[name],{'profile':'B'})[2]
            self.assertEqual(opts['RF_SAVED_KERNEL'],name)
            self.assertEqual(opts['STQ_CTX'],'32768')
            self.assertEqual(opts['STQ_RESERVE'],'1536')
        for profile, name in [('A','tile4'),('B','../other')]:
            with self.assertRaises(ValueError):plan(profile,'kernel',[name],{'profile':profile})

    def test_settings(self):
        cfg={'profile':'B','qwen4':{'width':8,'reserve_mib':1536,'cost_reserve_mib':2048}}
        self.assertEqual(plan('B','cost',[],cfg)[2]['STQ_RESERVE'],'2048')
        self.assertEqual(plan('B','qwen4',[],cfg)[2]['STQ_RESERVE'],'1536')
        with self.assertRaises(ValueError):plan('A','cost',[],cfg)

    def test_context(self):
        for task in ('qwen4:8','unknown:32','gemma:32@../../A'):
            with self.assertRaises(ValueError):plan('B','context',[task],{'profile':'B'})
        self.assertEqual(plan('B','context',['gemma:32@desktop'],{'profile':'B'})[1][-1],'gemma:32@desktop')
