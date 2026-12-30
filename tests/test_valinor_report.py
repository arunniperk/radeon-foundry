import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from valinor_report import summarize


class Evidence(unittest.TestCase):
    def test_quality_is_private_and_separate_from_speed(self):
        with TemporaryDirectory() as d:
            folder=Path(d)/'ctx-2'/'model-0'
            folder.mkdir(parents=True)
            log=Path(d)/'quality.log'
            log.write_text(str(folder.parent))
            record=dict(model='cascade',variant='native',ctx=32768,peak=13300,hot=80,runs=[],
                        quality={k:dict(prompt=29000,exact=k!='code',finish='stop',answer='private')
                                 for k in ['trace','code','order','number','ledger']})
            (folder/'report.json').write_text(json.dumps(record))
            row=summarize(log)['launches'][0]
            self.assertTrue(row['complete'])
            self.assertFalse(row['quality']['code']['exact'])
            self.assertNotIn('private',json.dumps(row))
            self.assertNotIn('tps',row)

    def test_soak_needs_elapsed_time(self):
        with TemporaryDirectory() as d:
            folder=Path(d)/'ctx-3'/'model-0'
            folder.mkdir(parents=True)
            log=Path(d)/'sample-soak.log'
            log.write_text(str(folder.parent))
            for duration,expected in [(119,False),(120,True),(601,False)]:
                record=dict(model='cascade',variant='native',ctx=32768,peak=13300,hot=80,duration=duration,
                            check=dict(answer='112'),runs=[dict(prompt=63,tokens=1024,decode=80)]*10)
                (folder/'report.json').write_text(json.dumps(record))
                self.assertEqual(summarize(log)['launches'][0]['valid'],expected)

    def test_excludes_failed_load(self):
        saved=json.loads((Path(__file__).parent.parent/'evidence/valinor-initial.json').read_text())
        self.assertEqual(sum(e['launches'][0]['valid'] for e in saved),4)
        self.assertIsNone(next(e['launches'][0]['tps'] for e in saved if e['label'].startswith('inkling:')))

    def test_native_pair_and_truncated_response(self):
        with TemporaryDirectory() as d:
            log=Path(d)/'test.log'
            directory=Path(d)/'ctx-1'
            log.write_text(str(directory)+'\n')
            for i,mode in enumerate(('a','b','b','a')):
                report=directory/f'model-{i}'/'report.json'
                report.parent.mkdir(parents=True)
                record=dict(model='compact',variant=mode,ctx=32768,idle=730,peak=14000,hot=90,
                            check=dict(answer='112'),runs=[dict(decode=80 if mode=='a' else 84,
                                                              tokens=1024,prompt=56)]*3)
                report.write_text(json.dumps(record))
            result=summarize(log)
            self.assertTrue(result['matched'])
            self.assertFalse(any(e['direct'] for e in result['launches']))
            self.assertAlmostEqual(result['paired_pct'][1],5)
            record['runs'][0]['tokens']=1023
            report.write_text(json.dumps(record))
            self.assertNotIn('paired_pct',summarize(log))
