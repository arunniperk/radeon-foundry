import unittest

from dory_report05 import summarize


class DoryEvidence(unittest.TestCase):
    def test_gpu_sweep_keeps_controls_separate(self):
        from dory_gpu05 import pick, DEFAULT
        row=dict(context=32768,loops=1,cache='per_loop',gdn=True,waves=8,graph='default',
                 kv='f16',fa='auto',rates=[100,100],total=53,offloaded=53,
                 checks={'math':dict(exact=True)},pooled_tps=100)
        test=dict(row,waves=1,pooled_tps=103)
        self.assertEqual(pick([row,test,row])[0],1)
        self.assertEqual(pick([row,test,dict(row,pooled_tps=102)]),DEFAULT+(1,False))
        with self.assertRaises(ValueError):pick([row,dict(test,gdn=False),row])

    def test_parity_and_placement(self):
        from dory_report05 import placement05
        parity=''.join(f'tokens={n} values={(n+64)*3072} max_abs=2e-7\n' for n in [1,3,17,128])
        trace='node # 76 (GATED_DELT): sample [ROCm0    ] use=2\n'*23
        self.assertEqual(placement05(parity,trace)['gpu_nodes'],23)
        for bad in (parity.replace('2e-7','nan'),parity.replace('2e-7','0.02'),parity.split('\n',1)[1]):
            with self.assertRaises(ValueError):placement05(bad,trace)
        with self.assertRaises(ValueError):placement05(parity,trace.replace('ROCm0','CPU',1))

    def test_combo(self):
        from dory_combo05 import select,STOCK
        control=dict(context=32768,loops=1,cache='per_loop',checks={'math':dict(exact=True)},
                     rates=[100,100],offloaded=53,total=53,pooled_tps=100,waves=8,graph='default',kv='f16',fa='auto')
        rows=[control,*[dict(control,waves=n,rows=2) for n in (1,2,4)],control]
        self.assertEqual(select(rows,None,dict(matches=False,gains=[8,9])),STOCK)
        rows[1]['pooled_tps']=111
        self.assertEqual(select(rows,None,dict(matches=True,gains=[8,9])),(1,'default','f16','auto',2,True))
        with self.assertRaises(ValueError):select(rows[1:],None,None)

    def test_hash_and_length_parity(self):
        import tempfile,json
        from pathlib import Path
        from dory_tune05 import compare_outputs
        with tempfile.TemporaryDirectory() as tmp:
            logs=[]
            for i in range(4):
                folder=Path(tmp)/str(i)
                folder.mkdir()
                log=folder/'run.log'
                log.write_text(str(folder)+'\n')
                logs.append(log)
                row=dict(output_hash='0'*64,prompt=100,finish='length',tokens=1024-int(i==2))
                (folder/'report.json').write_text(json.dumps(dict(adventure0=row)))
            self.assertEqual(compare_outputs(logs),dict(total=1,equal=[1,0,1,0]))
            with self.assertRaises(ValueError):compare_outputs(logs[:3])

    def test_overlay_marker(self):
        with self.assertRaises(ValueError):summarize(self.data|dict(projections=True),self.text,self.board)
        r=summarize(self.data|dict(projections=True),self.text+'\nRF_DORY_CACHE05 layers=62',self.board)
        self.assertEqual(r['projection_builds'],1)
        with self.assertRaises(ValueError):summarize(self.data|dict(ledger=self.data['math']),self.text,self.board)

    def test_sustained_pair(self):
        from dory_tune05 import choose,decision
        row=dict(waves=8,graph='default',fa='auto',kv='f16',context=32768,loops=1,
                 cache='per_loop',rates=[100]*16,seconds=170,idle=480,change_pct=-1,
                 checks={k:dict(exact=True) for k in ('math','end_math')},offloaded=53,total=53,pooled_tps=100)
        candidate=dict(row,waves=2,pooled_tps=105,rates=[105]*16)
        self.assertEqual(choose([row,candidate,row])[0],2)
        self.assertTrue(decision([row,candidate,candidate,row])['repeatable'])
        for edit in (dict(idle=900),dict(change_pct=-6),dict(pooled_tps=101)):
            self.assertFalse(decision([row,candidate,candidate|edit,row])['repeatable'])
        with self.assertRaises(ValueError):choose([row,candidate|dict(offloaded=51),row])

    def setUp(self):
        self.data = dict(loops=2,cache='per_loop',context=32768,
                         math=dict(exact=True,seconds=1,prompt=32,tokens=20,finish='stop'),
                         adventure0=dict(tokens=1024,decode=100,seconds=11),
                         adventure1=dict(tokens=1024,decode=50,seconds=21))
        self.board = dict(stop_reason=None,peak_used_mib=7800,peak_junction_c=88,peak_memory_c=90)
        self.text = "RX 9070 XT\n'dory2.num_loops' = 2\n'dory2.recurrent_kv_cache_mode' = per_loop\n" \
                    "n_layer = 76\noffloaded 77/77 layers to GPU"

    def test_pooled(self):
        result=summarize(self.data,self.text,self.board)
        stamped=self.text.replace("' = ","' = 0.00.257.356 I ")
        self.assertEqual(summarize(self.data,stamped,self.board),result)
        with self.assertRaises(ValueError):summarize(self.data,stamped.replace(' I 2',' I 22'),self.board)
        self.assertAlmostEqual(result['pooled_tps'],200/3)
        self.assertEqual(result['wall_tps'],64)
        self.assertNotIn('answer', result['checks']['math'])

    def test_mismatch(self):
        for edit in [dict(loops=1),dict(cache='last_loop'),dict(adventure0=dict(tokens=10))]:
            with self.assertRaises(ValueError):summarize(self.data|edit,self.text,self.board)
        with self.assertRaises(ValueError):summarize(self.data,self.text.replace('76','124'),self.board)
        with self.assertRaises(ValueError):summarize(self.data,self.text,self.board|dict(peak_memory_c=100))
