import json
from pathlib import Path
import tempfile
import unittest

from tune import cache_choices, checked_rate, document_metrics, native_metrics, recommend, wait_for_vram


class TuneTests(unittest.TestCase):
    def test_overrides_are_model_specific(self):
        from tune import placement
        env = dict(GEMMA_RESERVE='2304', QWEN38_RESERVE='2048', HOME='/example')
        self.assertEqual(placement('gemma',env),{'GEMMA_RESERVE':'2304'})
        self.assertEqual(placement('bolt',env),{})

    def test_identity(self):
        from tune import identity
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'device').write_text('0x7550')
            (root/'mem_info_vram_total').write_text('1024')
            (root/'build').mkdir()
            with self.assertRaises(ValueError): identity('qwen38',root,root)
            engine = root/'build/qwen38-engine/strata'
            engine.parent.mkdir()
            engine.write_bytes(b'alpha')
            start = identity('qwen38',root,root)
            engine.write_bytes(b'beta')
            self.assertNotEqual(start,identity('qwen38',root,root))

    def test_power_budget(self):
        from tune import power_choice
        rows = [dict(whole_trial=dict(power_w=dict(mean=w))) for w in [180,155,160,175]]
        self.assertEqual(power_choice(rows,180,'control'),'control')
        self.assertEqual(power_choice(rows,160,'control'),'candidate')
        self.assertEqual(power_choice(rows,160,'unstable'),'unstable')
        with self.assertRaises(ValueError): power_choice(rows,159,'control')
        rows[2]['whole_trial'].clear()
        with self.assertRaises(ValueError): power_choice(rows,180,'control')

    def test_screen(self):
        from tune import stop_screen
        rows = [dict(decode_tok_s=100, seconds=12, aggregate_tps=115),
                dict(decode_tok_s=99, seconds=10, aggregate_tps=117)]
        self.assertFalse(stop_screen(rows[:1]))
        self.assertTrue(stop_screen(rows))
        self.assertFalse(stop_screen(rows, documents=True))
        self.assertFalse(stop_screen(rows, concurrent=True))
        self.assertFalse(stop_screen(rows, expert_cache=True))
        rows[1]['seconds'] = 12
        self.assertTrue(stop_screen(rows, expert_cache=True))
        rows[1]['decode_tok_s'] = 101
        self.assertFalse(stop_screen(rows, expert_cache=True))
        self.assertTrue(stop_screen(rows, documents=True))

    def test_system_reads(self):
        from tune import nvme_snapshot, read_deltas
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for device, stats in [('nvme0n1','1 2 4096'), ('nvme1n1','1 2 -1'),
                                  ('nvme2n1','1'), ('sda','1 2 1024')]:
                (root/device).mkdir()
                (root/device/'stat').write_text(stats)
            before = nvme_snapshot(root)
            self.assertEqual(before, {'nvme0n1':4096})
            self.assertEqual(read_deltas(before, {'nvme0n1':5120, 'nvme3n1':128}), {'nvme0n1':0.5})
            self.assertEqual(read_deltas(before, {'nvme0n1':0}), {})

    def test_optional_sensors(self):
        from tune import board_sensors, sample_board
        with tempfile.TemporaryDirectory() as tmp:
            gpu = Path(tmp)
            power = gpu/'hwmon/hwmon6/power1_average'
            power.parent.mkdir(parents=True)
            power.write_text('245500000')
            (gpu/'gpu_busy_percent').write_text('0')
            readings = {}
            sample_board(board_sensors(gpu), readings)
            power.write_text('4294967295')
            (gpu/'gpu_busy_percent').write_text('unknown')
            (gpu/'mem_busy_percent').write_text('101')
            sample_board(board_sensors(gpu), readings)
            self.assertEqual(readings, {'power_w': [245.5], 'gpu_busy_pct': [0]})

    def test_board_measure(self):
        import tune
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp)/'mem_info_vram_used'
            original = tune.measure
            try:
                tune.measure = lambda: (1024, 120, 'trial')
                sensor.write_text(str(15850*2**20))
                self.assertEqual(tune.board_measure(sensor.parent)[-1], 15850)
                sensor.write_text(str(15850*2**20 + 1))
                with self.assertRaisesRegex(SystemExit,'increase reserve'):
                    tune.board_measure(sensor.parent)
            finally:
                tune.measure = original

    def test_native_tuner_rejects_exl3(self):
        from tune import measure
        with self.assertRaisesRegex(ValueError, 'COMPACT_ENGINE=ncx'):
            measure('compact', {'COMPACT_ENGINE':'exl3'}, '64', None)

    def test_native_documents(self):
        samples = [dict(ok=True,wall_s=t,usage=dict(prompt_tokens=12340)) for t in (15,1,2,7)]
        self.assertEqual(native_metrics('qwen38',samples)['seconds'],9)
        self.assertEqual(native_metrics('compact',samples[:3])['seconds'],3)
        with self.assertRaises(ValueError): native_metrics('qwen38',samples[:3])
        samples[0]['ok']=False
        with self.assertRaises(ValueError): native_metrics('compact',samples[:3])

    def test_cache_tradeoff(self):
        rows = [dict(decode_tok_s=t, seconds=s) for t,s in
                [(119,55.13),(154.2,81.51),(153.9,81.52),(119,55.14)]]
        self.assertEqual(cache_choices(rows), {'Short-prompt decode':'candidate',
                                               'Long-document recall':'control'})

    def test_vram_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            gpu = Path(tmp)
            used = gpu/'mem_info_vram_used'
            used.write_text(str(1537*2**20))
            with self.assertRaisesRegex(SystemExit, '1537 MiB in use.*1536 MiB'):
                wait_for_vram(gpu, timeout=0)
            used.write_text(str(1536*2**20))
            wait_for_vram(gpu, timeout=0)

    def test_document_recall(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder/'0-64-15-512-q6'/'window.json'
            path.parent.mkdir()
            valid = dict(usage={'prompt_tokens':60584}, seconds=38.55, ok=True,
                         choices=[{'finish_reason':'stop'}], peak_mib=14427)
            path.write_text(json.dumps(valid))
            self.assertEqual(document_metrics(folder, '64:15:512:q6')['seconds'], 38.55)
            for change in [dict(usage={'prompt_tokens':1024}), dict(ok=False), dict(seconds=0),
                           dict(choices=[{'finish_reason':'length'}]), dict(peak_mib=15851)]:
                path.write_text(json.dumps({**valid, **change}))
                with self.assertRaises(ValueError):
                    document_metrics(folder, '64:15:512:q6')

    def test_incomplete(self):
        self.assertEqual(checked_rate(1024, 70), 70.0)
        for tokens, rate in [(1023, 75), (0, 10), (1024, None), (1024, float('inf')), (1024, -1)]:
            with self.assertRaises(ValueError):
                checked_rate(tokens, rate)

    def test_paired_improvement(self):
        self.assertEqual(recommend([100,104,105,101]), 'candidate')

    def test_both_pairs_required(self):
        self.assertEqual(recommend([100,104,102,101]), 'control')
        self.assertEqual(recommend([100,102,102,100]), 'control')

    def test_unstable_control_or_candidate(self):
        self.assertEqual(recommend([69.3,69.9,69.4,57.4]), 'unstable')
        self.assertEqual(recommend([100,108,120,100]), 'unstable')

    def test_invalid(self):
        for rates in ([1,2,3], [1,2,0,3], [1,2,float('nan'),3]):
            with self.assertRaises(ValueError):
                recommend(rates)
