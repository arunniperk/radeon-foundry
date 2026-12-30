import unittest
from unittest.mock import Mock, patch

from check_targets import TARGETS, arguments
from compatibility import (MIB, PROFILES, ROOT, catalogue, compare_storage,
                           mobile_policy, plan, public_report)

CARD = dict(device_id='0x7550', revision='0xc0', gfx='gfx1201', driver='amdgpu', active_display=True,
            vram_bytes=16304*MIB, free_vram_bytes=15400*MIB, pci='private')


class PlannerTests(unittest.TestCase):
    def test_catalogue(self):
        rows = list(catalogue())
        self.assertEqual(len(set((r['name'], r['gib']) for r in rows)), 43)
        self.assertEqual(sum(r['form']=='mobile' for r in rows), 14)
        self.assertEqual(sum(r['evidence']=='locally verified' for r in rows), 1)
        self.assertTrue(all(r['gfx'] in TARGETS for r in rows))

    def test_reference(self):
        for model in PROFILES:
            result = plan(CARD, model, 58000)
            self.assertTrue(result['command'].endswith('./run.sh '+model))
            self.assertEqual(result['backend'], 'hip')
            self.assertIsNone(plan(CARD, model, 58000, 'vulkan')['command'])
            self.assertIsNone(plan(CARD, model, 58000, mobile=True)['command'])

    def test_refusals(self):
        for change in [dict(revision='0xc2'), dict(revision='0xc3'), dict(revision=None),
                       dict(driver=None), dict(gfx='gfx1100'), dict(gfx=None), dict(free_vram_bytes=12000*MIB),
                       dict(free_vram_bytes=None), dict(vram_bytes=8*1024*MIB)]:
            self.assertIsNone(plan(dict(CARD, **change),'gemma',58000)['command'])
        self.assertIsNone(plan(CARD,'qwen38',32000)['command'])
        self.assertIsNone(plan(CARD,'compact',None)['command'])

    def test_sanitized(self):
        self.assertEqual(set(public_report(CARD)), {'gfx','family','device_id','revision','vram_mib','active_display'})

    def test_mobile(self):
        for args in [(False,10,50), (True,None,50), (True,30,None), (True,51,50)]:
            self.assertIn('Defer',mobile_policy(*args))
        self.assertIn('Within', mobile_policy(True,49,50))

    def test_objects_isolated(self):
        line = 'clang++ --offload-arch=gfx1201 -MT live -MF live.d -o live -c mmvq.cu'
        for target in TARGETS:
            args = arguments(line, target, ROOT)
            self.assertIn('--offload-arch='+target, args)
            self.assertNotIn('live',args)
            self.assertNotIn('live.d',args)

    def test_storage(self):
        a,b = Mock(),Mock()
        a.stat.return_value.st_dev = 1
        b.stat.return_value.st_dev = 2
        with patch('compatibility.measure',side_effect=lambda p,*_: dict(file='private',MiB_s=110 if p is b else 100,p95_us=10)):
            data = compare_storage(a,b)
            self.assertIn('Test staged',data['next_step'])
            self.assertNotIn('private',str(data))
        with patch('compatibility.measure',side_effect=lambda p,*_: dict(file='private',MiB_s=120 if p is b else 100,p95_us=20 if p is b else 10)):
            self.assertEqual(compare_storage(a,b)['next_step'],'Keep local storage')
        with self.assertRaises(ValueError):
            compare_storage(a,a)
