import unittest
from kvmem_probe import prompt,metrics,verified

class Probe(unittest.TestCase):
    def test_ledger(self):
        text=prompt(1200);self.assertEqual(text.count('LARCH'),1)
        self.assertEqual(text.split('LARCH')[0].count('Storage room'),600)
    def test_record(self):
        self.assertEqual(metrics('KVMEM_TRACE n_prompt=6040\nKVMEM_STAGE retrieval_ms=12.80\nKVMEM_STORAGE errors=0'),{'TRACE_n_prompt':6040,'STAGE_retrieval_ms':12.8,'STORAGE_errors':0})
    def test_requires_gpu_i_swa_and_no_disk(self):
        log='ROCm0 (AMD Radeon RX 9070 XT) (0000:0d:00.0)\nKVMem iSWA (base=slot-pool offload, swa=native window)\n budget=4096 gen_reserve=512 '
        data={'STORAGE_errors':0,'STORAGE_disk_bytes':0,'STORAGE_disk_budget':0,'STORAGE_host_bytes':1024,'TRACE_n_prompt':6052}
        self.assertTrue(verified(log,data,4096))
        self.assertFalse(verified(log.replace('iSWA','disabled'),data,4096))
        self.assertFalse(verified(log,{**data,'STORAGE_disk_bytes':1},4096))
        self.assertFalse(verified(log,{**data,'STORAGE_host_bytes':4096*1048576+1},4096))
