import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from gpu_inventory import architecture, inventory


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gpu = self.root / 'drm/card7/device'
        (self.gpu / 'drm/renderD130').mkdir(parents=True)
        (self.gpu / 'vendor').write_text('0x1002')

    def test_render_minor_and_display(self):
        node = self.root / 'kfd/kfd/topology/nodes/2'
        node.mkdir(parents=True)
        (node / 'properties').write_text('drm_render_minor 130\ngfx_target_version 120001')
        port = self.root / 'drm/card7-DP-2'
        port.mkdir()
        (port / 'enabled').write_text('enabled')
        (self.gpu / 'mem_info_vram_total').write_text('100')
        (self.gpu / 'mem_info_vram_used').write_text('40')
        card, = inventory(self.root)
        self.assertEqual((card['gfx'], card['active_display'], card['free_vram_bytes']),
                         ('gfx1201', True, 60))

    def test_unknown_and_inconsistent(self):
        (self.gpu / 'mem_info_vram_total').write_text('100')
        (self.gpu / 'mem_info_vram_used').write_text('101')
        card, = inventory(self.root)
        for key in ('gfx', 'active_display', 'free_vram_bytes'):
            self.assertIsNone(card[key])
        (self.gpu / 'vendor').write_text('0x1234')
        self.assertEqual(inventory(self.root), [])

    def test_targets(self):
        self.assertEqual([architecture(v) for v in ('100300', '110000', '120000', 'bad', '0')],
                         ['gfx1030', 'gfx1100', 'gfx1200', None, None])
