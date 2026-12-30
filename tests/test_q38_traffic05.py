import unittest
from pathlib import Path

import q38_traffic05 as traffic


START = ('engine started: strata --serve --native IQ2_XS/a --expert-cache auto '
         '--max-context 32768 --spec 4 --spec-min-p 0.4 --mtp rt '
         '--vram-reserve-mib 1536 --prefill 4096 --prompt-cache-every 4096\n')
HOT = START.rstrip() + ' --adapt-min-gain 3\n'
CAP = START.rstrip() + ' --adapt-swaps 48\n'
HITS = 'strata serve: decode expert cache hit rate: 80.0% (8 hits / 10 lookups)\n'
READS = ('strata serve: file tier I/O this request: the OS read 0.1 MB from storage '
         '(0 major faults) for 17.5 MB of expert reads; page cache held 0.0 MB\n')
CONTROL, SELECTIVE, LIMITED, WIDE, RECENT, MID = traffic.MODES


class TrafficTest(unittest.TestCase):
    def test_wider_and_recent(self):
        for name, flag in ((WIDE, '--adapt-swaps 144'), (RECENT, '--adapt-decay 0.55'), (MID, '--adapt-decay 0.65')):
            raw = START.rstrip() + ' ' + flag + '\n' + HITS + READS
            self.assertEqual(traffic.requests(raw, name)[0]['misses'], 2)
            with self.assertRaises(ValueError):
                traffic.requests(raw, CONTROL)

    def test_combined_request(self):
        from q38_traffic05 import delta
        row=dict(hits=4,lookups=7,misses=3,expert_read_mb=2.25)
        self.assertEqual(delta([row],[row,row,row]),dict(segments=2,hits=8,lookups=14,misses=6,expert_read_mb=4.5))
        with self.assertRaises(ValueError):delta([row],[row])
        with self.assertRaises(ValueError):delta([row],[{},row])

    def test_only_admission_changes(self):
        base = dict(QWEN38_RESERVE='1536', QWEN38_PMIN='0.4', QWEN38_CHUNK='4096',
                    QWEN38_CHECKPOINT='4096')
        cwd = Path(__file__).resolve().parents[1] / 'runtime'
        args = ['python3', 'qwen38.py', '32', '4']
        for mode, extra in [(CONTROL, ()), (SELECTIVE, ('--adapt-min-gain', '3')),
                            (LIMITED, ('--adapt-swaps', '48'))]:
            command, env = traffic.launch(cwd, args, mode)
            self.assertEqual(env, base)
            self.assertEqual(command[3:], ['32', '4'])
            self.assertIn(f"cfg['args'].extend({extra!r})\n    cfg['args_written']", command[2])
            compile(command[2], 'trial', 'exec')
        with self.assertRaises(ValueError):
            traffic.launch(cwd, args, 'fast-traffic-other')
        with self.assertRaises(ValueError):
            traffic.launch(cwd, args[:-1] + ['3'], LIMITED)

    def test_last_launch_and_logical_reads(self):
        log = HOT + HITS + START + (HITS + READS) * 2
        self.assertEqual(traffic.requests(log, CONTROL),
                         [dict(hits=8, lookups=10, misses=2, expert_read_mb=17.5)] * 2)
        for mode, command in [(SELECTIVE, HOT), (LIMITED, CAP)]:
            self.assertEqual(len(traffic.requests(command + HITS + READS, mode)), 1)

    def test_reject_fallback_and_wrong_arm(self):
        for mode, command in [(SELECTIVE, START), (LIMITED, HOT), (CONTROL, HOT),
                              (LIMITED, CAP.replace('48', '96'))]:
            with self.assertRaises(ValueError):
                traffic.requests(command + HITS + READS, mode)

    def test_reject_wrong_shape_or_unpaired_rows(self):
        for log in [START.replace('1536', '1024') + HITS + READS,
                    START.replace('--spec 4', '--spec 3') + HITS + READS,
                    START.replace('32768', '65536') + HITS + READS,
                    START + HITS + READS + HITS, START + READS, START + HITS * 2 + READS,
                    START + HITS.replace('8 hits', '12 hits') + READS]:
            with self.assertRaises(ValueError):
                traffic.requests(log, CONTROL)
