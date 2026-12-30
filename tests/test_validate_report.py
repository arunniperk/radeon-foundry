import json
import unittest

from validate_report import records, review, unique


class ReviewTests(unittest.TestCase):
    def setUp(self):
        (_, sha, _), = records('reference','qwen17')
        self.report = dict(protocol='rf-reference-512-v1', tier='standard', model='qwen17',
            model_sha256=sha, engine_sha256='ab'*32, external_server=True, median_decode_tps=256,
            hardware=dict(gfx='gfx1201', family='RDNA 4', device_id='0x7550', revision='0xc0',
                          vram_mib=16304, active_display=True),
            runs=[dict(layers=29,predicted_ms=2000,predicted_n=512,decode_tps=256,
                       prompt_ms=i,prompt_n=40,exact_answer=True) for i in range(1,4)])

    def test_duplicate(self):
        seen = set()
        self.assertIn('manual review',review(self.report, seen))
        self.report['hardware']['revision'] = '0xc1'
        with self.assertRaises(ValueError): review(self.report, seen)
        self.report['runs'][1] = self.report['runs'][0]
        with self.assertRaises(ValueError): review(self.report, set())

    def test_private_and_malformed(self):
        for k,v in [('model_sha256','a'*64),('engine_sha256','invalid'),('path','private'),
                    ('median_decode_tps',300),('runs',[])]:
            with self.assertRaises(ValueError): review({**self.report,k:v},set())
        with self.assertRaises(ValueError): json.loads('{"a":1,"a":2}',object_pairs_hook=unique)

    def test_measurements(self):
        old = self.report['runs'][0]
        for k,v in [('layers',14),('predicted_n',511),('predicted_ms',1900),('prompt_n',0),
                    ('decode_tps',float('nan')),('prompt_ms',True),('exact_answer',1)]:
            self.report['runs'][0] = {**old,k:v}
            with self.assertRaises(ValueError): review(self.report,set())
        self.report['runs'][0] = dict(old,exact_answer=False)
        self.assertIn('diagnostic only',review(self.report,set()))

    def test_adaptive(self):
        config = dict(device='Vulkan0',model='qwen17',context=4096,batch=2048,ubatch=128,layers=29,fa='on')
        check = dict(recall=True,prompt_tokens=2764)
        trial = dict(config=config,exact_number=True,recall=check,recall_final=check,duration_s=7,
                     completions=3,consistent=3,median_decode_tps=256,trends={},eligible=True,
                     telemetry=dict(vram_mib=dict(mean=2100,peak=2120)),
                     runs=[dict(first_text_ms=i, prompt_tps=100,decode_tps=256,consistent=True,vram_mib=2100)
                           for i in range(1,4)])
        data = dict(protocol='rf-adaptive-v1',tier='optimized',shared=False,mobile=False,status='passed',
                    model='qwen17',model_sha256=self.report['model_sha256'],hardware=self.report['hardware'],
                    requested_minutes=0,attempts=[trial],selected=config,engine_sha256={'Vulkan0':'12'*32},
                    median_decode_tps=256)
        self.assertIn('unranked',review(data,set()))
        with self.assertRaises(ValueError): review(dict(data,tier='stability',requested_minutes=15),set())
        for key,value in [('duration_s',1),('consistent',2),('eligible',False),('trends',{'private':1})]:
            with self.assertRaises(ValueError): review(dict(data,attempts=[{**trial,key:value}]),set())
