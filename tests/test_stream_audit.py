import unittest
from stream_audit import audit


class Audit(unittest.TestCase):
    def test_delayed_copy(self):
        k=dict(Dispatch_Id=1,Start_Timestamp=10,End_Timestamp=20,Stream_Id='4')
        c=dict(k,Stream_Id='0',Correlation_Id='7',Direction='MEMORY_COPY_HOST_TO_DEVICE')
        a=dict(k,Function='hipMemcpyAsync',Correlation_Id='7',Start_Timestamp=1,End_Timestamp=3)
        r=audit([k],[c],1,2,[a,dict(a,Correlation_Id='8',Start_Timestamp=15,End_Timestamp=25)])
        self.assertEqual(r['stream_zero_origins'],{'hipMemcpyAsync':1})
        self.assertEqual(r['api']['hipMemcpyAsync'],dict(count=1,sum_ns=5))

    def test_clipped_window(self):
        rows=[dict(Dispatch_Id=i,Start_Timestamp=10*i,End_Timestamp=10*i+7,Stream_Id='1') for i in range(4)]
        copies=[dict(Stream_Id='0',Direction='MEMORY_COPY_HOST_TO_DEVICE',Start_Timestamp=a,End_Timestamp=b) for a,b in [(1,12),(8,10),(20,32)]]
        r=audit(rows,copies,1,3)
        self.assertEqual(r['kernels'],{'1':2})
        self.assertEqual(r['copies']['0:HOST_TO_DEVICE'],dict(count=2,sum_ns=9,max_ns=7))
        with self.assertRaises(ValueError):audit(rows,copies,8,10)
