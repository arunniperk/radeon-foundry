import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from muse100 import qualify, CONTROLS, export


class SustainedTarget(unittest.TestCase):
    def test_readback_guard_and_cpu_fallback(self):
        import readback05 as rb
        source=rb.COPY+'\n'+rb.STAGE
        patched=rb.transform(source)
        self.assertLess(patched.index(rb.START),patched.index(rb.COPY))
        self.assertLess(patched.index('self._rf_event.synchronize()'),patched.index(rb.STAGE))
        self.assertIn('count < 32 and not torch.equal',patched)
        for invalid in (source*2,rb.COPY,rb.STAGE,patched):
            with self.assertRaises(ValueError):rb.transform(invalid)

    def test_fold_retains_multitile(self):
        from reduce05 import transform,PAGED
        raw=next((Path(__file__).resolve().parent.parent.parent/'rf-proof/src').glob('exllamav3-603c31*/'+PAGED),None)
        if not raw:self.skipTest('No local kernel source')
        text=raw.read_text()
        patched=transform(text)
        compile(patched,'test','exec')
        body=patched.split('def _decode_combine_body(',1)[1].split('    out_tile = acc /',1)[0]
        fast,slow=body.split('if num_splits <= 16:',1)[1].split('\n    else:',1)
        self.assertEqual(fast.count('m_s = tl.load'),1)
        self.assertEqual(slow.count('m_s = tl.load'),2)
        self.assertNotIn('s0',fast)

    def test_reversed_response_pairs(self):
        from muse100 import matching_responses
        a,b=({'text_digest':c*64} for c in 'ab')
        self.assertEqual(matching_responses([[a,b],[a,a],[b,b],[b,b]]),[1,2,1,0])
        for invalid in ([[{}]]*4,[[a],[a],[a],[]],[[a]]*3):
            with self.assertRaises(ValueError):matching_responses(invalid)

    def test_new_controls(self):
        for model,candidate,control in [('compact','place-balanced','place-control'),
                ('glimmer','wait-2','split-2-q4-15'),('glimmer','fold-2-2','phase-2-2'),
                ('qwen38','fast-static','fast-control')]:
            rows=self.pair()
            rows[1]['variant']=rows[2]['variant']=candidate
            with self.assertRaises(ValueError):qualify(rows,model)
            rows[0]['variant']=rows[3]['variant']=control
            self.assertTrue(qualify(rows,model)['eligible'])

    def test_handshake_requires_single_flag_and_idle_headroom(self):
        from replay05 import settings_ok
        from q38_fast05 import options
        row=dict(command=['32','4'],idle=652,options=options('fast-static'))
        self.assertTrue(settings_ok('qwen38','fast-static',row))
        self.assertFalse(settings_ok('qwen38','fast-static',dict(row,idle=653)))
        row['options']['STRATA_VERIFY_ASYNC_LAUNCH']='1'
        self.assertFalse(settings_ok('qwen38','fast-static',row))

    def test_attention_evidence_requires_two_matching_shapes(self):
        from muse100 import geometry
        a='RF_PHASE05 draft 4-2 kvh 8 programs 8 splits 16\n'*5
        b='RF_PHASE05 verify 4-2 kvh 2 programs 4 splits 16\n'*52
        self.assertEqual(geometry(a+b,'4-2'),dict(draft=[(8,16)],verify=[(4,16)]))
        for text in (a,b,a+b.replace('splits 16','splits 32'),a+b.replace('kvh 2','kvh 8'),a+a+b):
            with self.assertRaises(ValueError):geometry(text,'4-2')

    def test_phase_control_and_wide_control(self):
        for candidate,control in [('phase-8-2','phase-2-2'),('block-2-wide','mix-fixed')]:
            rows=self.pair()
            rows[1]['variant']=rows[2]['variant']=candidate
            with self.assertRaises(ValueError):qualify(rows)
            rows[0]['variant']=rows[3]['variant']=control
            self.assertTrue(qualify(rows)['eligible'])

    def test_phase_dispatch(self):
        from phase_split05 import transform, SLOT, TARGET
        from types import SimpleNamespace
        import textwrap
        for mode in ('2-2','4-2','2-4'):
            dispatch=transform(TARGET+'\n'+SLOT,mode).split('        if q_len == 16 and qh')[0]
            for draft,multiplier in zip((True,False),map(int,mode.split('-'))):
                ns=dict(self=SimpleNamespace(device=0,num_q_heads=32,head_dim=128),_get_sm_count=lambda dev:64,
                        kvh=8 if draft else 2,q_len=16,decode_split_target=lambda *args:42)
                exec(textwrap.dedent(dispatch),ns)
                self.assertEqual(ns['target'],64*multiplier)
                ns['q_len']=1
                exec(textwrap.dedent(dispatch),ns)
                self.assertEqual(ns['target'],42)
        with self.assertRaises(ValueError):transform(SLOT+TARGET,'9-2')
        with self.assertRaises(ValueError):transform(SLOT+TARGET*2,'2-2')

    def test_block_execution_required(self):
        from muse100 import verified_blocks
        marker='RF_BLOCK05 checked=32 blocks= '
        valid=marker+'32\n'+marker+'1024\n'
        self.assertEqual(verified_blocks(valid),32)
        for text in ('',marker+'32\n',valid+'RF_BLOCK05 greedy token mismatch'):
            with self.assertRaises(ValueError):verified_blocks(text)

    def test_block_width_must_match(self):
        from replay05 import settings_ok
        row=dict(command=['--serve','32:15:1024:tuned:q4'],options=dict(RF_BLOCK05='1',
                 RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2'))
        self.assertTrue(settings_ok('glimmer','block-2',row))
        self.assertFalse(settings_ok('glimmer','block-2-wide',row))
        self.assertFalse(settings_ok('glimmer','block-4',row))
        row['options']['RF_TILE05']='4-32-1'
        self.assertTrue(settings_ok('glimmer','block-2-wide',row))
        rows=self.pair()
        rows[1]['variant']=rows[2]['variant']='block-2'
        with self.assertRaises(ValueError):qualify(rows)
        rows[0]['variant']=rows[3]['variant']='split-2-q4-15'
        self.assertTrue(qualify(rows)['eligible'])

    def test_gemv_modes_are_isolated(self):
        from replay05 import settings_ok
        from muse100 import gemv_options
        for mode in ('0','1','2','split0','lds','u1','u2','u4','had0'):
            options=gemv_options(mode)
            self.assertEqual(len(options),1)
            row=dict(command=['--serve','32:15:1024:tuned:q4'],options=dict(
                RF_HEAD05='0',RF_EXL_FULL32='1',EXL3_DEC_SPLIT_MULT='2',**options))
            self.assertTrue(settings_ok('glimmer','gemv-'+mode,row))
            row['options']['EXL3_GEMV_MAX_M']='8'
            self.assertFalse(settings_ok('glimmer','gemv-'+mode,row))
        with self.assertRaises(ValueError):gemv_options('u8')

    def test_gemv_wmma_unroll(self):
        from muse100 import gemv_options
        for width in (1,2,4):
            self.assertEqual(gemv_options(f'u{width}'),{'EXL3_GEMV_WMMA_U':str(width)})

    def test_scheduling_controls(self):
        from replay05 import settings_ok
        from muse100 import iq_options
        opts=iq_options('iq-near')
        row=dict(command=['32','4'],options=opts)
        self.assertTrue(settings_ok('qwen38','iq-near',row))
        self.assertFalse(settings_ok('qwen38','iq-far',row))
        opts['STRATA_MTP_HIP_PRIO']='0'
        self.assertFalse(settings_ok('qwen38','iq-near',row))
        with self.assertRaises(ValueError):iq_options('iq-bad')

    def test_asynchronous_requires_spare_slots(self):
        from replay05 import settings_ok
        opts=dict(RF_EXL_PROFILE='compact',RF_PIN05='1',RF_EXL_FULL32='1',RF_EXL_SWAP='1',RF_EXL_SPLIT='368',
                  EXL3_MOE_CPU_PROMOTE_BUDGET='3',EXL3_MOE_CPU_PROMOTE='2',EXL3_MOE_PINNED_ARENA='1')
        row=dict(command=['--serve','32:1:1024:stock:q4'],options=opts)
        self.assertTrue(settings_ok('compact','dma-3',row))
        opts['EXL3_MOE_CPU_PROMOTE']='0'
        self.assertFalse(settings_ok('compact','dma-3',row))

    def test_exclude_only_unloaded_timeout(self):
        with TemporaryDirectory() as root:
            directory=Path(root)
            (directory/'workers.log').write_text(root+'\n')
            folder=directory/'compact-workers-8-360-0'
            folder.mkdir()
            row=dict(model='compact',variant='workers-8-360',peak=0,runs=[],error='Idle VRAM admission timeout')
            report=folder/'report.json'
            report.write_text(json.dumps(row))
            trial=export(directory,['workers'])['workers']
            self.assertEqual(trial['screen'],[])
            self.assertEqual(trial['excluded'][0]['variant'],row['variant'])
            report.write_text(json.dumps(dict(row,peak=15851)))
            with self.assertRaises(ValueError):export(directory,['workers'])

    def pair(self, model='glimmer'):
        return [dict(variant=CONTROLS[model] if i in (0,3) else 'candidate',
                     replies=16,seconds=160,pooled_tps=speed,idle=750,stable=True)
                for i,speed in enumerate((96,104,105,97))]

    def test_target_per_launch(self):
        for model in CONTROLS:
            rows=self.pair(model)
            self.assertTrue(qualify(rows,model)['eligible'])
            rows[1]['pooled_tps']=100
            self.assertFalse(qualify(rows,model)['over100'])

    def test_guard(self):
        for key,value in [('stable',False),('idle',879),('pooled_tps',98),('seconds',89)]:
            rows=self.pair()
            rows[2][key]=value
            self.assertFalse(qualify(rows)['eligible'])
        rows=self.pair()
        rows[0]['replies']=15
        with self.assertRaises(ValueError):qualify(rows)

    def test_worker_and_draft_isolation(self):
        from replay05 import settings_ok
        row=dict(command=['32','4'],options=dict(QWEN38_RESERVE='1536',QWEN38_PMIN='0.4',STRATA_SPEC_COST='1'))
        self.assertTrue(settings_ok('qwen38','draft-cost',row))
        row['options']['STRATA_MTP_SIDE_STREAM']='1'
        self.assertFalse(settings_ok('qwen38','draft-cost',row))
        row['options']=dict(RF_EXL_FULL32='1',EXL3_MOE_CPU_THREADS='6',RF_EXL_SPLIT='360',COMPACT_EXL_SPEC='32:1:1024:stock:q4')
        self.assertTrue(settings_ok('compact','workers-6-360',row))
        self.assertFalse(settings_ok('compact','workers-7-360',row))
