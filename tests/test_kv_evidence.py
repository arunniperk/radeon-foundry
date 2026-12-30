import json
from pathlib import Path
import unittest
from kv_evidence import measurement, paired_decode


class Evidence(unittest.TestCase):
    def test_workstation_results(self):
        rows=json.loads((Path(__file__).parent.parent/'evidence/kv-screen.json').read_text())
        for model,expected in [('inkling',7.18),('qwen38',1.50)]:
            paired=paired_decode([r for r in rows if r['model']==model and 'decode_ms' in r])
            self.assertAlmostEqual(paired['pooled_pct'],expected,places=2)
        self.assertEqual(len(rows),42)
        self.assertEqual(sorted((r['model'],r['budget']) for r in rows if r['exact'] is False),
                         [('bolt',4096),('bolt',8192)])
        self.assertTrue(all(r['peak_mib']<=15850 and r['hottest_c']<100 for r in rows))

    def test_miss_is_reported(self):
        row = measurement(dict(verified=True, status=0, model='bolt', budget=4096,
            STAGE_prefill_n=19244, peak_used_mib=7619, peak_memory_c=72, peak_junction_c=64,
            exact=False,elapsed=64.69,answer='ALPHA'))
        self.assertFalse(row['exact'])
        self.assertNotIn('answer',row)

    def test_no_runtime_or_text_export(self):
        data = dict(ctx=32768,model='qwen4',variant='kv-host',peak=15000,hot=80,
                    options={'key':'private'},quality={'ledger':dict(prompt=29000,seconds=5,
                    tokens=100,exact=True,answer='private')})
        self.assertNotIn('private',str(measurement(data)))
        for key,value in [('peak',15851),('hot',100),('ctx',8192)]:
            with self.assertRaises(ValueError):measurement({**data,key:value})

    def test_crash_excluded(self):
        with self.assertRaises(ValueError):measurement(dict(completed=False,status=-11))

    def test_decode_excludes_first_token(self):
        rows=[dict(engine='poly',model='inkling',prompt=6050,budget=b,generated=192,decode_ms=t)
              for b,t in [(0,2000),(4096,1000),(4096,3000),(0,2000)]]
        result=paired_decode(rows)
        self.assertEqual(result['native'],95.5)
        self.assertEqual(result['pooled_pct'],0)
        self.assertLess(result['pairs_pct'][1],0)
        for change in [dict(prompt=6000),dict(generated=191),dict(budget=0),dict(decode_ms=0)]:
            with self.assertRaises(ValueError):paired_decode([rows[0],{**rows[1],**change},*rows[2:]])
