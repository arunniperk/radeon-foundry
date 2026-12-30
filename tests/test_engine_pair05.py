import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engine_pair05 import run,collect
from replay05 import settings_ok


class EnginePair(unittest.TestCase):
    def test_confirmation_must_match_screen(self):
        screen={'launches':[dict(variant=v,pooled_tps=101) for v in ['a','b','b','a']]}
        different={'launches':[dict(variant='c',pooled_tps=102)]*4}
        with TemporaryDirectory() as temp, patch('engine_pair05.paired_screen',side_effect=[screen,different]):
            with self.assertRaises(ValueError):collect(Path(temp),['interior'])

    def test_suffix_configuration(self):
        from suffix05 import configure
        config='model:\n  a: b\ndraft_model:\n  draft_mode: mtp\n'
        for width in ('0','4','8'):
            changed=configure(config,width)
            self.assertIn('  hybrid_draft_tokens: '+width+'\n',changed)
            with self.assertRaises(ValueError):configure(changed,width)
        with self.assertRaises(ValueError):configure(config,'16')

    def test_draft_only(self):
        from transition05 import transform, counters
        text='            ext.dflash2_selector_walk(\n                scores,gate)\n'
        self.assertNotIn('gate =',transform(text,'100'))
        applied=transform(text,'75')
        self.assertIn('gate = gate * 0.75',applied)
        with self.assertRaises(ValueError):transform(applied,'75')
        log='RF_TRANSITION05 75\ndraft 4/15\ndraft 890/3600\ndraft 750/3750\ndraft 27/75\n'
        self.assertEqual(counters(log,'75',1)['accept_pct'],20)
        with self.assertRaises(ValueError):counters(log,'100',1)
        with self.assertRaises(ValueError):counters(log,'75',2)

    def test_codebook_location(self):
        row=dict(command=['--serve','32:15:1024:tuned:q4'],options=dict(
            RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',RF_CB05='device'))
        self.assertTrue(settings_ok('glimmer','cb-device',row))
        self.assertFalse(settings_ok('glimmer','cb-host',row))

    def test_confirmation(self):
        for rate,count in ((100,1),(100.0001,2)):
            result={'launches':[dict(pooled_tps=v) for v in (120,rate,97,120)]}
            with TemporaryDirectory() as temp, patch('engine_pair05.subprocess.run') as launch, \
                 patch('engine_pair05.paired_screen',return_value=result):
                log=Path(temp)/'test.log'
                run(log,'glimmer','cb-host','cb-device')
                self.assertEqual(launch.call_count,count)
                for index,call in enumerate(launch.call_args_list):
                    self.assertEqual(call.args[0][-4:],['glimmer:32@cb-'+s for s in ('host','device','device','host')])
                    self.assertEqual(call.kwargs['env']['RF_MIN_REPLIES'],('5','16')[index])
                    self.assertTrue(call.kwargs['check'])
                with self.assertRaises(FileExistsError):run(log,'glimmer','cb-host','cb-device')
