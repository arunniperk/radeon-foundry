import unittest
from kv_summary import summarize

class Matrix(unittest.TestCase):
    def setUp(self):
        r=dict(verified=True,hot=75,peak=12000,context=32768,budget=0,gpu_kv_mib=2856,elapsed=10,exact=True,STAGE_prefill_n=24052)
        mem=dict(r,budget=4096,TRACE_n_prompt=24052,STORAGE_errors=0)
        self.a=[r]+[dict(mem,context=1024*k) for k in [32,64,128,256]]
        self.b=self.a[::-1]
        self.w=[dict(r,window=True,context=1024*k) for k in [32,64,128,256,256,128,64,32]]
        self.ssd=dict(mem,STORAGE_read_bytes=5,STORAGE_written_bytes=10)
        self.d=[dict(item,full_decode=True,GEN_WALL_n=384,GEN_WALL_ms=100 if item['budget'] else 105) for item in (self.w[0],mem,mem,self.w[0])]

    def result(self):return summarize(self.a,self.b,self.w,self.ssd,self.d)

    def test_reverse_required(self):
        self.assertTrue(self.result()['repeat_gain'])
        self.d[-1]['GEN_WALL_ms']=101
        self.assertFalse(self.result()['repeat_gain'])
        self.b.reverse()
        with self.assertRaises(ValueError):self.result()

    def test_short_decode(self):
        self.d[0]['GEN_WALL_n']=383
        with self.assertRaises(ValueError):self.result()

    def test_require_spill(self):
        self.ssd['STORAGE_read_bytes']=0
        with self.assertRaises(ValueError):self.result()

    def test_recall(self):
        self.w[-1]['exact']=False
        with self.assertRaises(ValueError):self.result()
