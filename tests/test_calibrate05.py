import json
from pathlib import Path
import tempfile
import unittest

from calibrate05 import calibrate


class Calibration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = dict(model='inkling', hardware='rx9070xt-16gb', workload='greedy-speed', control='greedy')
        self.paths = []
        for i, variant in enumerate(('greedy', 'p65', 'p65', 'greedy')):
            path = self.root / f'inkling-32-{variant}-{i}' / 'report.json'
            path.parent.mkdir()
            self.paths.append(path)

    def evaluate(self, rates=(200, 206, 208, 200), index=1, **patch):
        for i, (path, rate) in enumerate(zip(self.paths, rates)):
            row = dict(model='inkling', variant=path.parent.name.split('-')[2], ctx=32768, k=32,
                       idle=300, peak=15000, hot=88, command=['private'], options={'private': 'private'},
                       check=dict(answer='112.', finish='stop'), decode=999,
                       runs=[dict(tokens=1024, prompt=60, finish='length', decode=rate, answer='private')]*2)
            if index == i:
                row.update(patch)
            path.write_text(json.dumps(row))
        return calibrate(self.root, **self.args)

    def test_strict_both_orders(self):
        result = self.evaluate(idle=428)
        self.assertEqual(result['recommended'], 'p65')
        self.assertEqual(result['gains_pct'], [3, 4])
        self.assertNotIn('private', json.dumps(result))
        for rates in [(100, 102, 110, 100), (100, 120, 102, 100), (100, 110, 99, 100)]:
            self.assertEqual(self.evaluate(rates)['recommended'], 'greedy')
        self.args['control'] = 'p65'
        self.assertEqual(self.evaluate((220, 200, 200, 220))['recommended'], 'greedy')

    def test_floor_applies_in_both_orders(self):
        result=self.evaluate((150, 180, 168.83, 150))
        self.assertEqual(result['reasons'], ['below_v03'])
        self.assertEqual(result['recommended'], 'greedy')
        self.assertEqual(self.evaluate((150,180,168.84,150))['recommended'],'p65')

    def test_extra_warmup_must_match(self):
        self.evaluate()
        for path in self.paths:
            row=json.loads(path.read_text())
            row['warm_coding']=row['initial_coding']=row['runs'][0]
            path.write_text(json.dumps(row))
        result=calibrate(self.root, **self.args)
        self.assertEqual(result['coding_warmups'], 2)
        self.assertEqual(result['candidate_launch_tps'], [206,208])
        del row['initial_coding']
        path.write_text(json.dumps(row))
        with self.assertRaises(ValueError):calibrate(self.root, **self.args)

    def test_unstable(self):
        self.assertEqual(self.evaluate(idle=428.1)['reasons'], ['idle_spread'])
        self.assertEqual(self.evaluate((200, 240, 240, 212))['reasons'], ['control_drift'])

    def test_load_growth_and_steady_growth(self):
        self.evaluate()
        rt=dict(samples=200, peak_used_mib=15000, peak_memory_c=88,
                peak_junction_c=72, stop_reason=None, sustained_growth=True)
        for path in self.paths:
            row=json.loads(path.read_text())
            row.update(runtime=rt, steady=dict(rt, samples=100, sustained_growth=False))
            path.write_text(json.dumps(row))
        self.assertEqual(calibrate(self.root, **self.args)['recommended'], 'p65')
        row['steady']['sustained_growth']=True
        path.write_text(json.dumps(row))
        self.assertEqual(calibrate(self.root, **self.args)['reasons'], ['sustained_growth'])
        del row['steady']
        path.write_text(json.dumps(row))
        with self.assertRaises(ValueError):calibrate(self.root, **self.args)

    def test_reject_incomplete_or_unsafe(self):
        run = dict(tokens=1024, prompt=60, finish='length', decode=110)
        for patch in (dict(k=64), dict(ctx=16384), dict(error='private'), dict(variant='greedy'),
                      dict(model='other'), dict(workload='chat'), dict(hardware='other'),
                      dict(command=['other']), dict(options={}), dict(peak=15851), dict(peak=None),
                      dict(hot=100), dict(hot=float('nan')), dict(idle=-1), dict(runs=[run]),
                      dict(check=dict(answer='111', finish='stop')), dict(check=dict(answer='112', finish='length')),
                      dict(runs=[run, dict(run, tokens=1023)]), dict(runs=[run, dict(run, prompt=61)]),
                      dict(runs=[run, dict(run, decode=float('inf'))])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.evaluate(**patch)

    def test_missing_launch(self):
        with self.assertRaises(ValueError):
            self.evaluate((100, 103, 103))

    def test_local_inkling_when_available(self):
        folder = Path(__file__).resolve().parents[3] / 'Profiles/B/valinor'
        log = folder / 'inkling-pair.log'
        if not log.is_file():
            self.skipTest('Private replay unavailable')
        batch = folder / Path(log.read_text().splitlines()[0]).name
        if not batch.is_dir():
            self.skipTest('Private reports unavailable')
        result = calibrate(batch, **self.args)
        self.assertEqual(result['recommended'], 'p65')
        self.assertEqual([round(g, 2) for g in result['gains_pct']], [10.58, 9.05])


if __name__ == '__main__':
    unittest.main()
