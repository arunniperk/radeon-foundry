import unittest
import auto_resources as auto

class Automatic(unittest.TestCase):
    def plan(self,m='qwen4',used=720,ram=56000,total=16304,k=32):
        return auto.choose(m,auto.policy.capacity(m,k),dict(used=used,ram=ram,total=total),{})

    def test_contexts(self):
        for m in auto.RAM:
            for k in auto.policy.WINDOWS:
                self.assertEqual(self.plan(m,k=k)['variant'],'desktop')

    def test_pressure(self):
        for m in auto.RAM:
            with self.assertRaises(ValueError):self.plan(m,ram=8192)
            with self.assertRaises(ValueError):self.plan(m,used=2101)
            with self.assertRaises(ValueError):self.plan(m,total=8192)
        with self.assertRaises(ValueError):self.plan('bolt',used=1500,ram=19500)

    def test_placement(self):
        for used,reserve,layers in [(640,'2304','24'),(1400,'3072','30')]:
            env={};args=['--n-cpu-moe','8']
            auto.apply(self.plan(used=used),'qwen4',args,env,'')
            auto.apply(self.plan('bolt',used=used),'bolt',args,env,'')
            self.assertEqual(env['STQ_RESERVE'],reserve)
            self.assertEqual(args[-1],layers)
