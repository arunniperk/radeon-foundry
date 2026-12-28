import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from bolt import command, TARGET, DRAFT, PROJECTOR


class LocalBolt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/TARGET).write_bytes(b'target')

    def test_plain_requires_only_target(self):
        args = command(self.root, '0', '0')
        self.assertNotIn('--spec-type', args)
        self.assertNotIn('--mmproj', args)
        self.assertIn('127.0.0.1', args)

    def test_32k_context(self):
        with patch.dict('os.environ', BOLT_CTX='32768'):
            args=command(self.root,'0','0')
            self.assertEqual(args[args.index('-c')+1], '32768')
        with patch.dict('os.environ', BOLT_CTX='invalid'):
            with self.assertRaises(ValueError):command(self.root,'0','0')

    def test_missing_and_empty_companions(self):
        (self.root/DRAFT).touch()
        for depth, vision in [('4','0'), ('0','1')]:
            with self.assertRaises(FileNotFoundError):
                command(self.root, depth, vision)

    def test_enabled_companions(self):
        for name in (DRAFT, PROJECTOR):
            (self.root/name).write_bytes(b'companion')
        args = command(self.root, '4', '1')
        self.assertIn('draft-lilicorr', args)
        self.assertIn('--no-mmproj-offload', args)
        self.assertEqual(args[args.index('--spec-draft-n-max')+1], '4')

    def test_cpu_placement(self):
        for count in ('4','8','12'):
            args = command(self.root, '0', '0', count)
            self.assertEqual(args[args.index('--n-cpu-moe')+1], count)
        with self.assertRaises(ValueError):
            command(self.root, '0', '0', '0')

    def test_invalid_options(self):
        for depth, vision in [('6','0'), ('0','true')]:
            with self.assertRaises(ValueError):
                command(self.root, depth, vision)
