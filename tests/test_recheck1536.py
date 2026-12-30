import unittest
from recheck1536 import compare, launch, sustained


class Recheck(unittest.TestCase):
    def row(self,variant='packed',speed=100):
        opts=dict(STQ_RESERVE='1536',STQ_PLE='direct',STQ_KV='nvfp4',WIDTH='8')
        if variant=='packed115':opts.update(RF_SCALE='115',RF_SAVED_KERNEL='draft115')
        return dict(model='qwen4',variant=variant,command=[],options=opts,ctx=32768,
                    check={'answer':'112'},peak=15500,hot=90,idle=450,
                    runs=[dict(tokens=1024,decode=speed,prompt=62)]*3)

    def test_wrong_reserve_and_unsafe_trial(self):
        row=self.row()
        for change in [dict(options={**row['options'],'STQ_RESERVE':'2304'}),dict(peak=15851),
                       dict(warm_coding={'tokens':512}),
                       dict(hot=100),dict(check={'answer':'wrong'}),dict(runs=row['runs'][:2])]:
            with self.assertRaises(ValueError):launch({**row,**change})

    def test_paired_improvement(self):
        a,b=launch(self.row()),launch(self.row('packed115',105))
        self.assertTrue(compare([a,b,b,a])['repeatable'])
        reverse=compare([b,a,a,b],reverse=True)
        self.assertEqual(reverse['candidate_variant'],'packed115')
        self.assertEqual(reverse['launches'],[b,a,a,b])
        self.assertTrue(reverse['repeatable'])
        self.assertFalse(compare([a,b,b,{**a,'idle':800}])['repeatable'])
        self.assertFalse(compare([a,b,b,{**a,'rates':[104]*3}])['repeatable'])
        with self.assertRaises(ValueError):compare([a,b,a,b])
        with self.assertRaises(ValueError):compare([a,b,b,{**a,'coding_warmup':True}])

    def test_incomplete_timing_is_not_a_gain(self):
        row=self.row()
        for runs in ([], [dict(tokens=1024,decode=None,prompt=62)]*3,
                     [dict(tokens=1024,decode=180,prompt=32000)]*3):
            with self.assertRaises(ValueError):
                launch({**row,'runs':runs,'warm_coding':dict(tokens=1024,prompt=62)})

    def test_exactly_two_percent_is_not_above_two_percent(self):
        a,b=launch(self.row()),launch(self.row('packed115',102))
        self.assertFalse(compare([a,b,b,a])['repeatable'])

    def test_sustain_rejects_incomplete_last_reply(self):
        row=self.row('p65')
        row.update(model='inkling',command=['server','32:6:p0.65'],duration=95,
                   runtime=dict(stop_reason=None,sustained_growth=False,caution=True))
        row['check']['finish']='stop'
        row['runs']=[dict(row['runs'][0],wall=95) for _ in range(16)]
        self.assertEqual(sustained(row)['decode'],100)
        row['runs'][-1]['tokens']=234
        with self.assertRaises(ValueError):sustained(row)

    def test_kernel_identity_and_warm_prompt(self):
        r=self.row('packed115')
        r['variant']='tile32'
        with self.assertRaises(ValueError):launch(r)
        r['options']['RF_SAVED_KERNEL']='draft115-tile4-groups32'
        r['warm_coding']=dict(tokens=1024,prompt=61)
        with self.assertRaises(ValueError):launch(r)
        r['warm_coding']['prompt']=62
        self.assertTrue(launch(r)['coding_warmup'])
