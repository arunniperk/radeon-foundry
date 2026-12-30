from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import tempest05 as t


class Tempest(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/'run'
        self.folder.mkdir()
        self.profiles=self.root/'Profiles'
        for p in [self.root/'build/rf-final-validation/models'/t.QWEN,
                  self.root/'Models/Muse-Glimmer-1.5-30B/Tempest'/t.MUSE]:
            p.parent.mkdir(parents=True)
            p.touch()

    def plan(self,m,v):
        with patch.object(Path,'home',return_value=self.root):
            args,env=t.launch(self.profiles,self.folder,m,32,v,'hot')
        row=dict(command=args,options=env,reserve_mib=1536)
        self.assertTrue(t.verified(m,v,row))
        return row

    def test_qwen(self):
        v='tempest-8-nvfp4-vision'
        row=self.plan('qwen4',v)
        self.assertNotIn('--kv-disk',row['command'])
        row['command'].extend(['--spec','4'])
        self.assertFalse(t.verified('qwen4',v,row))

    def test_no_spill_by_default(self):
        with self.assertRaisesRegex(ValueError,'quarantined'):
            self.plan('glimmer','tempest-16-nvfp4')
        for kv in ('nvfp4','int8'):
            variant='tempest-16-'+kv+'-eager'
            row=self.plan('glimmer',variant)
            self.assertNotIn('--kv-disk',row['command'])
            self.assertEqual(row['options']['BASALT_KV_LAZY_VMM'],'0')
            self.assertTrue(row['command'][row['command'].index('--engine-bin')+1].endswith('/flat/tempest'))
            self.assertEqual(row['options']['BASALT_KV_COW'],'0')
            row['options']['BASALT_KV_COW']='1'
            self.assertFalse(t.verified('glimmer',variant,row))

    def test_vision_requires_private_flat_storage(self):
        v='tempest-16-nvfp4-eager-vision'
        row=self.plan('glimmer',v)
        self.assertIn('dynamic',row['command'])
        del row['options']['BASALT_KV_COW']
        self.assertFalse(t.verified('glimmer',v,row))
        with self.assertRaises(ValueError):self.plan('glimmer','tempest-16-nvfp4-vision')
        with self.assertRaises(ValueError):self.plan('glimmer','tempest-16-nvfp4-graph')

    def test_disk(self):
        row=self.plan('qwen4','tempest-8-q4_0-disk2')
        self.assertEqual((self.folder/'kv-scratch').stat().st_mode&0o777,0o700)
        self.assertIn('20480',row['command'])

    def test_rejections(self):
        for model,v in [('qwen4','tempest-8-nvfp4-disk1'),('qwen4','tempest-9-q4_0-disk1'),
                        ('glimmer','tempest-16-q4_0'),('glimmer','tempest-16-nvfp4-disk1')]:
            with self.assertRaises(ValueError):self.plan(model,v)

    def test_draft_scale(self):
        v='tempest-8-nvfp4-t115'
        row=self.plan('qwen4',v)
        self.assertNotIn('--relaxed-drafting',row['command'])
        row['options']['RF_THRESHOLD05']='85'
        self.assertFalse(t.verified('qwen4',v,row))
        with self.assertRaises(ValueError):self.plan('glimmer',v)

    def test_selector_source_guard(self):
        from tempest_threshold05 import transform
        with self.assertRaises(ValueError):transform('unknown')

    def test_draft_counts(self):
        def row(n,k):return {'draft':dict(draft_n=n,draft_n_accepted=k)}
        self.assertEqual(t.draft_counts([row(30,10),row(50,44)]),dict(offered=80,accepted=54))
        self.assertIsNone(t.draft_counts([row(30,10),{'draft':{}}]))
        with self.assertRaises(ValueError):t.draft_counts([row(4,5)])

    def test_flat_build_disables_both_hip_paths(self):
        from tempest_threshold05 import flat_only
        source='bool supported() { return true; }\nbool cow_supported() { return true; }\n'
        with self.assertRaises(ValueError):flat_only(source)
        result=flat_only(source*2)
        self.assertEqual(result.count('return false;'),2)
        self.assertTrue(result.endswith(source))

    def test_tuning_keeps_verification(self):
        for option,(flag,value) in t.TUNING.items():
            row=self.plan('qwen4','tempest-7-nvfp4-'+option)
            args=row['command']
            self.assertEqual(args[args.index(flag)+1],value)
            self.assertNotIn('--relaxed-drafting',args)

    def test_muse_code_workloads_separate(self):
        from muse_code05 import run
        def reply(text,n):
            answer=text.split('\n')[-1] if n==2048 else '391' if n==128 else 'def f(): pass'
            return dict(tokens=n,decode=150 if n==320 else 600,wall=140,visible=answer)
        row=dict(ctx=262144,variant='tempest-16-nvfp4-eager-vision',runs=[],warm={'visible':'private'})
        with patch('muse_code05.native_log',return_value='context 262144 x 1 sessions, nvfp4 KV'):
            run(row,reply,self.folder)
        self.assertEqual(row['decode'],150)
        self.assertTrue(all(r['exact'] for r in row['runs'][-2:]))
        self.assertTrue(all('visible' not in r for r in [row['warm'],*row['runs']]))
        self.assertEqual(sum(r['task']=='coding' for r in row['runs']),6)

    def test_no_context_fallback(self):
        from muse_code05 import run
        with patch('muse_code05.native_log',return_value='context 32768 x 1 sessions, nvfp4 KV'):
            with self.assertRaisesRegex(ValueError,'layout'):
                run(dict(ctx=262144,variant='tempest-16-nvfp4-eager-vision'),None,self.folder)
