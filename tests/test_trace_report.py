import tempfile
import unittest
from pathlib import Path
from trace_report import summarize


class ReportTests(unittest.TestCase):
    def test_separate_grids_and_nearest_rank(self):
        with tempfile.TemporaryDirectory() as root:
            trace = Path(root)/'1_kernel_trace.csv'
            trace.write_text('Kernel_Name,Start_Timestamp,End_Timestamp,Workgroup_Size_X,Grid_Size_X,Grid_Size_Y,VGPR_Count,LDS_Block_Size,Scratch_Size\n'
                             + ''.join(f'pair,0,{i},32,64,2,16,0,0\n' for i in range(1,21))
                             + 'pair,0,1,32,64,3,16,0,0\n')
            report = summarize(trace)
            first, second = report['kernels']
            self.assertEqual(report['families'], [dict(name='pair', calls=21, variants=2, ns=211, share_pct=100)])
            self.assertEqual((first['p50_ns'],first['p95_ns']), (10,19))
            self.assertEqual((first['max_ns'], first['max_dispatch_index']), (20,19))
            self.assertEqual(second['grid'], (64,3,1))

    def test_overlap_and_marker(self):
        with tempfile.TemporaryDirectory() as root:
            trace = Path(root)/'1_kernel_trace.csv'
            trace.write_text('Kernel_Name,Start_Timestamp,End_Timestamp,Workgroup_Size_X,Grid_Size_X,VGPR_Count,LDS_Block_Size,Scratch_Size\n'
                             'startup,0,80,32,64,16,0,0\n"pair<4,0>",100,120,128,256,136,20,0\n'
                             'other,110,130,32,32,8,0,0\n')
            self.assertIsNone(summarize(trace)['copies'])
            with self.assertRaises(ValueError):
                summarize(trace, 'absent')
            (Path(root)/'1_memory_copy_trace.csv').write_text('Direction,Start_Timestamp,End_Timestamp\nH2D,1,10\nD2H,104,110\n')
            report = summarize(trace, 'pair')
            window = summarize(trace, first=1, stop=2)
            self.assertEqual(window['dispatch_count'], 1)
            self.assertEqual(window['kernels'][0]['max_dispatch_index'], 1)
            self.assertEqual(window['kernel_union_ns'], 20)
            with self.assertRaises(ValueError):
                summarize(trace, first=1, stop=1)
            self.assertEqual(report['kernel_union_ns'], 30)
            self.assertEqual(report['copy_kernel_overlap_ns'], 6)
            self.assertEqual(report['copies'], {'D2H': {'calls': 1, 'ns': 6}})
            self.assertEqual(report['kernels'][0]['share_pct'], 50)
            self.assertGreater(report['summed_kernel_ms'], report['span_ms'])
