import unittest
from community_test import TIERS, placement, select


class CommunityTest(unittest.TestCase):
    def setUp(self):
        self.card = dict(driver='amdgpu', gfx='gfx1100', device_id='0x744c', revision='0xc8',
                         render_node='renderD128', free_vram_bytes=4 << 30)

    def test_standard(self):
        self.assertEqual(TIERS['standard'][:2], ('qwen17', 3))
        self.assertEqual(TIERS['extended'][:2], ('qwen17', 10))

    def test_experimental_requires_consent_and_single_device(self):
        self.assertEqual(select([self.card], True, 3072), self.card)
        for cards, external in [([self.card], False), ([self.card]*2, True), ([], True)]:
            with self.assertRaises(SystemExit):
                select(cards, external, 3072)

    def test_missing_metadata(self):
        for k in ('free_vram_bytes', 'gfx', 'render_node', 'driver'):
            with self.assertRaises(SystemExit):
                select([{**self.card, k:None}], True, 1024)
        with self.assertRaises(SystemExit):
            select([self.card], True, 5000)

    def test_requires_baseline_and_complete_offload(self):
        pci = '0000:01:00.0'
        log = (f'using device ROCm0 (AMD) ({pci})\noffloaded 29/29 layers to GPU\n'
               'flash_attn = disabled\nn_ubatch = 512')
        self.assertEqual(placement(log, pci), 29)
        for old, new in [('29/', '28/'), (pci, '0000:02:00.0'), ('disabled', 'enabled'),
                         ('512', '128'), ('ROCm0', 'CPU')]:
            with self.assertRaises(SystemExit):
                placement(log.replace(old, new), pci)
