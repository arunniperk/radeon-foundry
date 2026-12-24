import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from adaptive import profiles, smaller, verify
from board_watch import Board, Watch, SafetyStop, summarize, MIB
from stability import trends, AllocationFailure, probe
from adaptive_run import attempt, eligible


def card(free=12000):
    return dict(vram_bytes=16304*MIB,free_vram_bytes=free*MIB,gfx='gfx1201',card='card1',
                pci='0000:01:00.0',device_id='0x7550')


class AdaptiveTests(unittest.TestCase):
    def test_memory(self):
        for free,key in [(12000,'qwen17'),(2400,'qwen05'),(1600,'smol')]:
            self.assertEqual(profiles(card(free))[0]['model'],key)
        with self.assertRaises(ValueError): profiles(card(1050))
        with self.assertRaises(ValueError): profiles(card(),shared=True,ram=500)
        p=profiles(card(1600),'qwen17',ram=5000)[0]
        self.assertLess(p['layers'],29)
        self.assertLess(smaller(p,5000)['layers'],p['layers'])
        self.assertIsNone(smaller(p,500))

    def test_mobile(self):
        p=profiles(card(),shared=True,mobile=True,ram=8000)[0]
        self.assertEqual((p['model'],p['context'],p['ubatch']),('qwen05',2048,128))

    def test_guard(self):
        with TemporaryDirectory() as root, patch('board_watch.battery_only',return_value=False):
            gpu=Path(root)/'card1/device'
            hw=gpu/'hwmon/hwmon0'; hw.mkdir(parents=True)
            mem=gpu/'mem_info_vram_used'; mem.write_text(str(MIB*500))
            (hw/'temp1_label').write_text('junction')
            temp=hw/'temp1_input'; temp.write_text('70000')
            board=Board(card(),Path(root)); self.assertEqual(board.sample()['junction_c'],70)
            proc=Mock()
            with self.assertRaises(SafetyStop):
                with Watch(board,proc) as watch:
                    temp.write_text('99000'); watch.worker.join(2)
            proc.kill.assert_called_once()
            temp.unlink()
            with self.assertRaises(SafetyStop): board.sample()
            mem.write_text(str(MIB*15900))
            with self.assertRaises(SafetyStop): board.sample()

    def test_energy(self):
        self.assertEqual(summarize([dict(time=1,watts=50),dict(time=3,watts=150)],400)['output_tokens_per_joule'],2)
        self.assertNotIn('board_joules',summarize([dict(time=1)],100))

    def test_trend(self):
        rows=[dict(decode_tps=200-i*10,vram_mib=1000+i*60,clock_mhz=2000-i*100,junction_c=92) for i in range(8)]
        for name in ('possible_leak','slowdown','possible_throttling'):
            self.assertTrue(trends(rows)[name])
        self.assertEqual(trends(rows[:3]),{})

    def test_mismatch(self):
        with self.assertRaises(RuntimeError):verify('using device Vulkan0 (0000:01:00.0)',card(),dict(profiles(card())[0],device='ROCm0'))

    def test_recovery(self):
        config=dict(profiles(card())[0],device='ROCm0')
        for error in (TimeoutError,RuntimeError,AllocationFailure):
            report={'attempts':[]}
            with patch('adaptive_run.ram_mib',return_value=6000), patch('adaptive_run.measure',side_effect=error) as run:
                attempt(card(),None,None,config,Path('.'),report,900)
                self.assertEqual(run.call_count,2)
                self.assertEqual(run.call_args.args[-1],900)
                self.assertEqual(report['attempts'][-1]['config']['layers'],14 if error is AllocationFailure else 29)

    def test_no_retry_on_guard(self):
        with patch('adaptive_run.measure',side_effect=SafetyStop) as run:
            with self.assertRaises(SafetyStop):
                attempt(card(),None,None,{},Path('.'),{'attempts':[]},0)
            run.assert_called_once()

    def test_recall_length(self):
        for tokens,expected in [(12,False),(2700,True),(5000,False)]:
            answer=dict(usage=dict(prompt_tokens=tokens),choices=[dict(message=dict(content='73921'))])
            with patch('stability.request',return_value=answer):
                self.assertEqual(probe('qwen17',4096)['recall'],expected)

    def test_scoring(self):
        row=dict(exact_number=True,recall=dict(recall=True),recall_final=dict(recall=True),
                 consistent=4,completions=4,trends={})
        self.assertTrue(eligible(row))
        for change in (dict(exact_number=False),dict(consistent=3),dict(recall_final=dict(recall=False)),
                       dict(trends=dict(possible_leak=True))):
            self.assertFalse(eligible({**row,**change}))

    def test_architecture(self):
        for gfx in ['gfx1030','gfx1100','gfx1151','gfx1200','gfx1201','gfx1250']:
            self.assertEqual(len(profiles(dict(card(),gfx=gfx))),2 if gfx in ('gfx1100','gfx1151','gfx1200','gfx1201') else 1)
