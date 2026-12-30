import unittest
from diet05 import SERVERS, command, flash_command
from pathlib import Path
from tempfile import TemporaryDirectory


class DietPlan(unittest.TestCase):
    def test_isolation(self):
        for backend in SERVERS:
            for kv in ('q4','q8','vision'):
                args=command('trial',f'k384-{backend}-21-{kv}')
                self.assertEqual(args[args.index('-c')+1],'32768')
                self.assertEqual(args[args.index('--fit-target')+1],'1536')
                self.assertEqual(args[args.index('-ctv')+1],'q8_0' if kv=='q8' or (backend.startswith('r691') and kv=='vision') else 'q4_0')
                if backend.startswith('r691'):
                    self.assertEqual(args[args.index('-ctk')+1],args[args.index('-ctv')+1])
                self.assertEqual('--no-mmproj-offload' in args,kv=='vision')
                self.assertIn('Diet',args[args.index('-m')+1])

    def test_unknown_split(self):
        with self.assertRaises(ValueError):command('trial','k384-stock-0-q4')

    def test_replay_requires_cache_limits(self):
        from replay05 import settings_ok
        name='k384-r691-25-q8'
        row=dict(command=command('test',name),options={'MOE_EXPERT_CACHE_RESERVE_MIB':'1536','MOE_EXPERT_CACHE_MIB':'0'})
        self.assertTrue(settings_ok('compact',name,row))
        row['options'].clear()
        self.assertFalse(settings_ok('compact',name,row))

    def test_replay_checks_layer_order(self):
        from replay05 import settings_ok
        name='k384-r691first-25-q8'
        row=dict(command=command('test',name),options={'MOE_EXPERT_CACHE_RESERVE_MIB':'1536','MOE_EXPERT_CACHE_MIB':'0'})
        self.assertFalse(settings_ok('compact',name,row))
        row['options']['LLAMA_HOST_EXPERTS_FROM_END']='0'
        self.assertTrue(settings_ok('compact',name,row))

    def test_flash_next(self):
        with TemporaryDirectory() as d:
            folder=Path(d)/'Models/Qwen3.8-Flash-Next-122B/IQ2_XS'
            folder.mkdir(parents=True)
            (folder/'model-00001-of-00002.gguf').touch()
            for mode in ('plain','mtp'):
                args=flash_command('trial','r691-'+mode,Path(d))
                self.assertEqual('-md' in args,mode=='mtp')
                self.assertEqual(args[args.index('-c')+1],'32768')
                self.assertEqual(args[args.index('--fit-target')+1],'1536')
                self.assertEqual(args[args.index('--limit-host-experts')+1],'26')
