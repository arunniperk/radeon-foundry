import unittest
from test_replay05 import sample
from runtime115 import Guard
from stability05 import memory_trend, summarize


def series(offsets, transient=False):
    runs=[]
    for offset in offsets:
        guard=Guard()
        for rise in ([*range(0,101,10),0] if transient else [0,20,10,10,0]):
            guard.sample(12000+offset+rise,5000,70,75)
        runs.append(dict(tokens=1024,decode=100,memory=guard.summary()))
    return runs


class StabilityTests(unittest.TestCase):
    def trial(self, rate=100, growth=False, **patch):
        row=sample()
        row.update(steady=dict(row['runtime'],sustained_growth=growth),duration=91)
        row['runs']=series([0]*5)
        row['runs'][-1]['decode']=rate
        return summarize({**row,**patch},'inkling','p65',90)

    def test_steady(self):
        self.assertTrue(self.trial()['stable'])
        self.assertFalse(self.trial(94)['stable'])
        self.assertFalse(self.trial(growth=True)['stable'])

    def test_transient_does_not_clear_veto(self):
        result=self.trial(growth=True,runs=series([0,1,0,2,0],True))
        self.assertEqual(result['memory_trend']['status'],'transient')
        self.assertTrue(result['memory_trend']['stable'])
        self.assertTrue(result['growth'])
        self.assertFalse(result['stable'])

    def test_retained_growth_without_raw_warning(self):
        for offsets in ([0,1,2,3,4],[0,2,1,3,5,4,6],[0,30,25,60,80,100]):
            result=self.trial(runs=series(offsets))
            self.assertEqual(result['memory_trend']['status'],'cross_request_growth')
            self.assertFalse(result['growth'])
            self.assertFalse(result['stable'])

    def test_incomplete_or_ambiguous(self):
        self.assertFalse(self.trial(runs=series([0]*3))['stable'])
        runs=series([0]*5)
        runs[-1]['memory']['samples']=4
        self.assertFalse(self.trial(runs=runs)['stable'])
        del runs[-1]['memory']
        self.assertFalse(self.trial(runs=runs)['stable'])
        self.assertEqual(memory_trend(series([0,0,80,0,0]))['status'],'inconclusive')
        runs=series([0]*5)
        runs[-1]['memory']['peak_used_mib']=15851
        with self.assertRaises(ValueError):self.trial(runs=runs)

    def test_invalid(self):
        for change in (dict(duration=60),dict(check=dict(finish='length',answer='112')),
                       dict(variant='greedy'),dict(runs=[])):
            with self.assertRaises(ValueError):self.trial(**change)
