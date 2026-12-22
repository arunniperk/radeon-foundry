"""Run with python3 -m unittest test_offload; no model or extra disk required."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import offload


class OffloadTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.mount = self.root / 'drive'
        self.mount.mkdir()
        self.local = self.root / 'models' / 'model.basalt'
        self.local.parent.mkdir()
        self.local.write_bytes(b'fixture')
        self.digest = hashlib.sha256(b'fixture').hexdigest()
        self.entries = [(self.local.relative_to(self.root), self.digest, '')]
        self.enterContext(patch.object(offload, 'ROOT', self.root))
        self.enterContext(patch.object(offload, 'records', return_value=self.entries))
        self.enterContext(patch.object(Path, 'is_mount', lambda p: p == self.mount))

    def test_repeat_and_corruption(self):
        dest = offload.select(self.mount, stage=True)
        inode = dest.stat().st_ino
        self.assertEqual(offload.select(self.mount, stage=True).stat().st_ino, inode)
        self.assertEqual(offload.select(self.mount).read_bytes(), b'fixture')
        dest.write_bytes(b'changed')
        for options in ({}, {'stage': True}, {'fallback': True}):
            with self.assertRaises(ValueError):
                offload.select(self.mount, **options)
        self.assertEqual(dest.read_bytes(), b'changed')
        self.assertEqual(self.local.read_bytes(), b'fixture')

    def test_missing(self):
        for mount in (self.mount, self.root / 'missing'):
            with self.assertRaises(ValueError):
                offload.select(mount)
            self.assertEqual(offload.select(mount, fallback=True), self.local)

    def test_corrupt_source(self):
        self.local.write_bytes(b'incomplete')
        with self.assertRaises(ValueError):
            offload.select(self.mount, stage=True)
        self.assertFalse(any(p.is_file() for p in self.mount.rglob('*')))

    def test_compact_target_only(self):
        pack = Path('models/compact/model-Compact.strata')
        (self.root / pack).parent.mkdir()
        (self.root / pack).write_bytes(b'fixture')
        self.entries[:] = [(pack, self.digest, ''), (Path('models/compact/model-DMTP5.strata'), self.digest, '')]
        dest = offload.select(self.mount, stage=True, model='compact')
        self.assertEqual(dest, self.mount / 'radeon-foundry' / pack)
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_escape(self):
        (self.mount / 'radeon-foundry').symlink_to(self.root)
        with self.assertRaises(ValueError):
            offload.select(self.mount, stage=True)
