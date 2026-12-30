import unittest
from context_evidence05 import MODELS
from readiness05 import attempts, launches, sustained, table, PROFILES
from unittest.mock import patch
from test_replay05 import sample
from test_stability05 import series


class CandidateTests(unittest.TestCase):
    def test_staged_clients_must_both_stream_and_unload(self):
        import json, tempfile
        from pathlib import Path
        from readiness05 import desktop_checks
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'standard.jsonl').write_text('')
            routes=folder/'routes.jsonl'
            routes.write_text('\n'.join(json.dumps(dict(model=m,route=r,window=32,tokens=32768,ok=True,
                    seconds=30,peak=14000,hot=84,policy='opt-in',private='sensitive')) for m,r in
                    [('qwen4-35b','RF HIP Direct'),('muse-glimmer-30b','RF HIP Rapid')]))
            logs=folder/'clients.log'
            def stream(name):
                return dict(client=name,answer=112,unloaded=True,peak_mib=14000,hot_c=78,private='sensitive')
            a,b=stream('control-center'),stream('design-lab')
            with patch('readiness05.launches',return_value=[]):
                for rows in ([a],[a,a],[a,dict(b,answer=0)],[a,dict(b,unloaded=False)],[a,dict(b,hot_c=100)]):
                    logs.write_text('\n'.join(map(json.dumps,rows)))
                    with self.assertRaises(ValueError):desktop_checks(folder,routes)
                logs.write_text('build output\n'+'\n'.join(map(json.dumps,[a,b])))
                self.assertNotIn('sensitive',str(desktop_checks(folder,routes)))

    def test_retries_preserved_only_idle_skips(self):
        idle=dict(model='qwen4',variant='packed115',peak=0,error='Qwen4 idle guard')
        rows=[dict(model=m) for m in [*PROFILES,'qwen38']]
        with patch('readiness05.sustained',side_effect=lambda r:r):
            self.assertEqual(attempts([idle,*rows]),(rows,1))
            with self.assertRaises(ValueError):
                attempts([idle,*[r for r in rows if r['model']!='qwen4']])
        with self.assertRaises(ValueError):
            attempts([{**idle,'peak':16000}])

    def test_no_secrets_and_no_substitution(self):
        rows=[dict(model=m, tokens=32768, window=32, loaded_s=2, seconds=5, hot=70,
                   policy='safe', route='desktop', runtime_only=True, peak=14000,
                   ok=True, private_field='sensitive') for m in MODELS]
        self.assertNotIn('sensitive',str(launches(rows)))
        for change in ({'ok':False},{'hot':100},{'runtime_only':False},{'peak':15851},
                       {'model':rows[1]['model']},{'tokens':32512},{'policy':'auto'}):
            with self.assertRaises(ValueError):
                launches([{**rows[0],**change},*rows[1:]])

    def test_sustained_requires_v03_and_board_stability(self):
        row=sample()
        row.update(steady=dict(row['runtime'],sustained_growth=False),duration=91,runs=series([0]*5))
        row['initial_coding']={'tokens':512}
        with self.assertRaises(ValueError):
            sustained(row)
        row['initial_coding']=row['warm_coding']={'tokens':1024}
        self.assertFalse(sustained(row)['sustained_pass'])
        for reply in row['runs']:
            reply.update(decode=180,client_vram_mib=12000)
        self.assertTrue(sustained(row)['sustained_pass'])
        self.assertIn('| passed |',table({'sustained':[sustained(row)]}))
        row['steady']['sustained_growth']=True
        self.assertFalse(sustained(row)['sustained_pass'])
        self.assertIn('memory warning',table({'sustained':[sustained(row)]}))
