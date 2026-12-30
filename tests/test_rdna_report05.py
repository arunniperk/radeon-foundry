import unittest
from rdna_report05 import ORDER, summarize, reduce_run, muse_pairs
from rdna05 import once


class KernelChecks(unittest.TestCase):
    def test_muse_pool_by_tokens(self):
        rows=[dict(columns=c,decode=d,rates=[d]*n) for c,d,n in
              [(8192,100,8),(0,80,7),(0,80,7),(8192,50,4)]]
        result=muse_pairs(rows,True)
        self.assertEqual(result['shortlist'],75)
        self.assertEqual(result['delta_pct'],[25,-37.5])
        with self.assertRaises(ValueError):muse_pairs(rows)

    def test_muse_require_matching_seed(self):
        rows=[dict(columns=c,decode=90,rates=[90],heldout='sqlite') for c in (0,8192,8192,0)]
        rows[1]['seed']='a'*64
        with self.assertRaises(ValueError):muse_pairs(rows)
        rows[2]['seed']='a'*64
        self.assertEqual(muse_pairs(rows)['control'],90)

    def test_reorder(self):
        for w in (1,3,128):
            for h in (1,7,8,9,13,16,17):
                seen = set()
                for y in range(h):
                    start = y & ~7
                    height = min(8,h-start)
                    for x in range(w):
                        n = (y-start)*w+x
                        seen.add((n//height,start+n%height))
                self.assertEqual(seen,{(x,y) for x in range(w) for y in range(h)})

    def test_transform_guard(self):
        for text in ('', 'xx'):
            with self.assertRaises(ValueError): once(text,'x','y')

    def test_order_and_floor(self):
        pairs = [[dict(arm=a,binary=a,rates=[170 if a=='base' else 185]*3,
                       ledger_tokens=29180,ledger_seconds=7) for a in ORDER[::step]] for step in (1,-1)]
        self.assertTrue(summarize(pairs)['summary']['stride']['speed_screen'])
        pairs[1][-2]['rates']=[174]*3
        self.assertFalse(summarize(pairs)['summary']['stride']['speed_screen'])
        with self.assertRaises(ValueError): summarize(pairs[::-1])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            reduce_run(dict(variant='rd-kv',error='timeout',quality={'ledger':{}},runs=[]))

    def test_no_mixed_prompts(self):
        pairs = [[dict(arm=a,binary=a,rates=[180]*3,ledger_tokens=4130,ledger_seconds=2)
                  for a in ('base','kv')[::step]] for step in (1,-1)]
        for rows in pairs:
            next(r for r in rows if r['arm']=='kv')['ledger_tokens']=29180
        with self.assertRaises(ValueError):summarize(pairs)
