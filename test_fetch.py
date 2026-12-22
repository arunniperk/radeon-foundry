"""Offline checks for manifest selection and recovery after interruption."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fetch


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.digest = hashlib.sha256(b'example').hexdigest()

    def test_manifests(self):
        for kind in ('models', 'engines'):
            entries = list(fetch.records(kind, 'all'))
            self.assertEqual(len(entries), len({path for path, _, _ in entries}))
            selected = set()
            for model in fetch.MODELS:
                rows = list(fetch.records(kind, model))
                self.assertTrue(rows, model)
                selected.update(rows)
            self.assertEqual(selected, set(entries))

    @patch('fetch.subprocess.run')
    def test_finished_partial_file(self, run):
        part = self.root / 'model.part'
        dest = self.root / 'model'
        part.write_bytes(b'example')
        for _ in range(2):
            fetch.download(dest, self.digest, 'unused')
        self.assertTrue(fetch.valid(dest, self.digest))
        self.assertFalse(part.exists())
        run.assert_not_called()

    @patch('fetch.subprocess.run')
    def test_protect_existing_file(self, run):
        dest = self.root / 'model'
        dest.write_bytes(b'other')
        with self.assertRaises(SystemExit):
            fetch.download(dest, self.digest, 'unused')
        self.assertEqual(dest.read_bytes(), b'other')
        run.assert_not_called()

    def test_resume_after_unpack(self):
        dest = self.root / 'Strata-test'
        dest.mkdir()
        (dest / '.foundry-source').write_text(self.digest)
        link = self.root / 'strata-current'
        for _ in range(2):
            fetch.unpack(None, dest, self.digest)
        self.assertEqual(link.resolve(), dest.resolve())
        link.unlink()
        link.symlink_to('other')
        with self.assertRaises(SystemExit):
            fetch.unpack(None, dest, self.digest)
        self.assertEqual(link.readlink(), Path('other'))
