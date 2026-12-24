import unittest
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from gpu_inventory import FAMILY, architecture, inventory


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

    def test_cdna_and_unknown(self):
        self.assertEqual(architecture('90010'), 'gfx90a')
        self.assertEqual(architecture('90012'), 'gfx90c')
        self.assertEqual(FAMILY[architecture('120500')], 'CDNA 5 (provisional)')
        self.assertNotIn(architecture('120100'), FAMILY)
        self.assertNotIn('gfx1299', FAMILY)

    def test_family_parity(self):
        script = Path(__file__).with_name('detect-amd.sh')
        targets = list(FAMILY) + ['gfx1251','gfx1299','unknown']
        result = subprocess.check_output(['bash','-c','source "$1"; shift; for t; do family "$t"; done',
                                          'test',script,*targets],text=True)
        self.assertEqual(len(FAMILY),31)
        self.assertEqual(result.splitlines(), [FAMILY.get(t,'Unknown') for t in targets])

    def test_same_id_different_render_nodes(self):
        for index, version in [(7,120001), (8,120000)]:
            gpu = self.root / f'drm/card{index}/device'
            (gpu / f'drm/renderD{123+index}').mkdir(parents=True, exist_ok=True)
            (gpu / 'vendor').write_text('0x1002')
            (gpu / 'device').write_text('0x7550')
            (gpu / 'power').mkdir()
            (gpu / 'power/runtime_status').write_text('suspended')
            (gpu / 'mem_info_vram_total').write_text('999999999')
            node = self.root / f'kfd/kfd/topology/nodes/{index}'
            node.mkdir(parents=True)
            (node / 'properties').write_text(f'device_id 30032\ngfx_target_version {version}\ndrm_render_minor {123+index}\n')
        (self.root / 'drm/card7-DP-1').mkdir()
        cards = inventory(self.root)
        self.assertEqual([c['gfx'] for c in cards], ['gfx1201','gfx1200'])
        self.assertTrue(all(c['vram_bytes'] is None for c in cards))
        script = Path(__file__).with_name('detect-amd.sh')
        text = subprocess.check_output(['bash','-c','source "$1"; detect "$2"','test',script,self.root],text=True)
        self.assertEqual(text.count('DRM Node'),2)
        self.assertEqual(text.count('VRAM Total    : N/A'),2)
        self.assertLess(text.index('gfx1201'), text.index('gfx1200'))
