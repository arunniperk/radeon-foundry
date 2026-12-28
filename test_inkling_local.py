import unittest
from inkling_local import settings, PROFILES


class InklingTest(unittest.TestCase):
    def test_isolate_server(self):
        env = {'PATH': '/usr/bin', 'RF_ENDURANCE': '1', 'IE_KV_H2D_PIPE': '0',
               'INK_CACHE_MOUNT': 'unused', 'IE_DISK_CACHE': '1', 'IE_INK_R17_Q4_VER': '1'}
        self.assertEqual(settings(env), {'PATH': '/usr/bin', 'IE_INK_R17_Q4_VER': '0'})

    def test_depth_and_placement(self):
        self.assertEqual(PROFILES['greedy'], '32:6:p0.7')
        self.assertEqual(PROFILES['p65'], '32:6:p0.65')
        self.assertEqual(PROFILES['lean'], '32:6:p0.7:rot:lean')
        self.assertEqual(PROFILES['low-vram'], '32:6:p0.7:cache:slots112:lean')
        self.assertEqual(PROFILES['sampled'], '32:5:p0.7:t1:low')
