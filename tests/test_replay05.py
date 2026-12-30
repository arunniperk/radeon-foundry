import fcntl
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import replay05 as r


class RestoredProfileTests(unittest.TestCase):
    def test_staged_qwen38_checks_original_threshold(self):
        row=dict(command=['python','qwen38.py','32','4'],idle=640,profile='Profile A',
                 options=dict(QWEN38_PMIN='0.5',QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096',QWEN38_RESERVE='1536'))
        self.assertTrue(r.settings_ok('qwen38','restored05',row))
        row['options']['QWEN38_PMIN']='0.4'
        self.assertFalse(r.settings_ok('qwen38','restored05',row))

    def test_staged_qwen4_excludes_custom_kernels(self):
        row=dict(command=['bash','run.sh','qwen4'],idle=640,profile='Profile A',
                 options=dict(STQ_CTX='32768',WIDTH='8',STQ_KV='nvfp4',STQ_PLE='direct',RF_HOT='local',
                              STQ_EVERY='1', STQ_DECAY='0.85', STQ_RESERVE='1536',DRAFTER='dflash2'))
        self.assertTrue(r.settings_ok('qwen4','restored05',row))
        row['options']['RF_SAVED_KERNEL']='draft115'
        self.assertFalse(r.settings_ok('qwen4','restored05',row))


def sample():
    return dict(model='inkling', variant='p65', k=32, ctx=32768, idle=600,
                peak=15000, hot=83, options={}, command=['serve', '32:6:p0.65'],
                runtime=dict(samples=90, stop_reason=None, peak_used_mib=15000,
                             min_available_ram_mib=4096, peak_junction_c=80, peak_memory_c=83),
                warm_coding=dict(prompt=60, tokens=1024),
                runs=[dict(prompt=60, tokens=1024, decode=rate) for rate in (100, 120)],
                check=dict(finish='stop', answer='112'))


class ReplayTests(unittest.TestCase):
    def test_version_base(self):
        for model,base in [('gemma',223.67),('cascade',None)]:
            result=r.compare(model,[dict(variant=v,prompt=10,idle=500,rates=[180,180]) for v in r.order(model)])
            self.assertEqual(result['baseline_v03_tps'],base)
            self.assertEqual(result['paired_control_tps'],180)
            if base:self.assertLess(result['vs_v03_pct'],0)
            else:self.assertIsNone(result['vs_v03_pct'])

    def test_archived_pairs(self):
        records = json.loads((r.Path(__file__).parent.parent/'evidence/replay05.json').read_text())
        self.assertEqual({item['model'] for item in records}, set(r.CANDIDATES)-{'cascade'})
        for item in records:
            with self.subTest(model=item['model']):
                self.assertEqual(item, r.compare(item['model'],item['launches']))

    @patch('replay05.subprocess.run')
    @patch('builtins.print')
    def test_preview(self, output, run):
        with patch.object(r.sys, 'argv', ['replay05.py', *r.CANDIDATES]):
            r.main()
        run.assert_not_called()
        self.assertEqual(output.call_count, 28)
        for model, b in r.CANDIDATES.items():
            self.assertEqual(r.order(model), ('desktop', b, b, 'desktop'))
        self.assertIn('cascade:32@val-capped', output.call_args_list[21].args[1])

    @patch('replay05.subprocess.run')
    def test_batch_lock(self, run):
        with tempfile.NamedTemporaryFile() as held, patch.object(r, 'WORKER', r.Path(held.name)), \
             patch.object(r.sys, 'argv', ['replay05.py', 'gemma', '--run', '.']):
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                r.main()
        run.assert_not_called()

    @patch('replay05.Path.mkdir')
    @patch('replay05.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'guard'))
    def test_nonzero_stops_batch(self, run, mkdir):
        with self.assertRaises(subprocess.CalledProcessError):
            r.replay('gemma', r.Path('.'))
        run.assert_called_once()
        self.assertTrue(run.call_args.kwargs['check'])
        self.assertEqual(run.call_args.kwargs['env']['RF_RECHECK'], '0')

    def test_launch(self):
        self.assertEqual(r.validate('inkling', 'p65', sample())['rates'], [100, 120])
        for key, value in [('stop_reason', 'guard'), ('samples', 0), ('peak_used_mib', 15851),
                           ('min_available_ram_mib', 2047), ('peak_memory_c', 100)]:
            row = sample()
            row['runtime'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.validate('inkling', 'p65', row)
        for change in [dict(error='failed'), dict(ctx=65536), dict(command=['wrong']),
                       dict(check=dict(finish='stop', answer='111')), dict(runs=[])]:
            with self.assertRaises(ValueError):
                r.validate('inkling', 'p65', {**sample(), **change})

    def test_both_directions_strict_and_matched(self):
        def score(second=103, idle=628, model='qwen4'):
            rows = [dict(variant=v, prompt=60, rates=[n, n], idle=i)
                    for v, n, i in zip(r.order(model), [100, 110, second, 100], [500, 500, 500, idle])]
            return r.compare(model, rows)['repeatable']
        self.assertTrue(score())
        self.assertFalse(score(102))
        self.assertFalse(score(idle=629))
        self.assertTrue(score(model='glimmer'))

    def test_gemma_adaptive(self):
        opts = dict(GEMMA_ENGINE='boosts-adaptive', GEMMA_RESERVE='1536', GEMMA_CTX='32768',
                    GEMMA_KV='q8_0', GEMMA_MTP='4', UBATCH='256')
        row = dict(options=opts, command=['./run.sh', 'gemma'])
        self.assertTrue(r.settings_ok('gemma', '1536', row))
        opts['GEMMA_MTP'] = '0'
        self.assertFalse(r.settings_ok('gemma', '1536', row))


if __name__ == '__main__':
    unittest.main()
