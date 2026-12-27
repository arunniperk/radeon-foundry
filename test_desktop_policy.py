import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path
import desktop_policy as p

def trial(rate=178,**kw):
    return dict(dict(model='qwen4',variant='packed',ctx=32768,idle=600,peak=15600,
                     check={'answer':'112'},runs=[dict(tokens=1024,decode=rate)]*2),**kw)

class Policy(unittest.TestCase):
    def test_replay_boundary(self):
        profile=dict(variant='packed',threshold=174.07*1.05,rate=184,limit=700)
        def replay(rate,**kw):return p.confirmed(profile,trial(rate,variant='selected',model='qwen4',selected='packed',**kw))
        self.assertTrue(replay(184))
        self.assertFalse(replay(182.772,decode=182.77))
        self.assertFalse(replay(185,peak=15723))
        self.assertFalse(replay(185,ctx=32512))
    def test_stale_table(self):
        bad=dict(variant='packed',experimental=174.07,launches=2,threshold=160,rate=180,limit=700)
        self.assertEqual(p.select({'qwen4':[bad]},'qwen4',32768,500),'desktop')
    def test_experimental_comparison(self):
        self.assertFalse(p.compare('qwen4',179.05,172.70)['speed_pass'])
        self.assertFalse(p.compare('bolt',88,86)['speed_pass'])
        self.assertTrue(p.compare('bolt',88,82)['speed_pass'])
    def test_native_profiles(self):
        args=['qwen38.py','32','3'];env={}
        p.apply('4-2304-0.5','qwen38',args,env,'')
        self.assertEqual(args[-2:],['32','4']);self.assertEqual(env['QWEN38_RESERVE'],'2304')
        with self.assertRaises(ValueError):p.apply('4-1536-0.5','qwen38',args,env,'')
        p.apply('15-adaptive','glimmer',[],env,'')
        self.assertEqual(env['GLIMMER_SPEC'],'32:15:1024:adaptive:q4')
    def test_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertFalse(p.cache_args('bolt',True,root))
            with patch.object(Path,'is_mount',return_value=True):
                self.assertFalse(p.cache_args('inkling',True,root))
                self.assertFalse(p.cache_args('bolt',False,root))
                self.assertIn('--cache-disk',p.cache_args('bolt',True,root))
                (root/'rf-private-bolt-kv').chmod(0o755)
                self.assertFalse(p.cache_args('bolt',True,root))
    def test_floor(self):
        for m in ('compact','glimmer','gemma'):
            self.assertEqual(p.capacity(m,32),32768)
            with self.assertRaises(ValueError):p.capacity(m,8)
        self.assertEqual(p.capacity('compact',256),261888)
    def test_records(self):
        for r in (trial(140),trial(check={'answer':'122'}),trial(peak=15851),trial(error='failure'),trial(runs=[])):
            self.assertFalse(p.calibrate([trial(),trial(),r]))
        self.assertFalse(p.calibrate([trial(),trial(ctx=32512)]))
    def test_pressure(self):
        controls=[trial(150,variant='desktop'),trial(151,variant='desktop')]
        self.assertFalse(p.calibrate(controls+[trial(),trial(177)]))
        t=p.calibrate(controls+[trial(190),trial(189),trial(185,variant='balanced',peak=15100),trial(184,variant='balanced',peak=15100)])
        for idle,expected in [(500,'packed'),(800,'balanced'),(1450,'desktop')]:
            self.assertEqual(p.select(t,'qwen4',32768,idle),expected)
        self.assertEqual(p.select(t,'qwen4',65536,500),'desktop')
    def test_unstable_control(self):
        self.assertFalse(p.calibrate([trial(180,variant='desktop'),trial(150,variant='desktop'),trial(),trial()]))
    def test_fixed_window(self):
        args=['-c','32768','--n-cpu-moe','24','--spec-draft-n-max','4']
        p.apply('8-5','bolt',args,{},'')
        self.assertEqual(args[1::2],['32768','8','5'])
