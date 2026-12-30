import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import release_local as release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)

    def test_version_guard(self):
        with patch.object(release, 'git', side_effect=[b'abc\n', b'0.2\n']):
            with self.assertRaisesRegex(ValueError, 'Committed VERSION'):
                release.build(self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_filter(self):
        for path in ('../evil.py', '/evil.py', 'a\\evil.py', 'build/run.py', 'src/run.py',
                     'control-center/target/generated.rs', '.env.py', 'api_tokens.yml',
                     'secrets.yaml', 'credentials.txt', 'logs/log.txt', 'a.so', 'a.gguf',
                     'a.zip', 'a.rgba', 'a.png', 'a.pem', 'a.key', 'a.pyc',
                     'assets/extra.png', 'control-center/src/extra.rgba',
                     'other/assets/social-preview.png', 'assets/card.rgba', 'rf-core/target/a.rs',
                     'rf-core/key.txt', 'rf-core/auth.yml', 'rf-core/extra.json',
                     'evidence/private/report.json', 'evidence/reference/local.json',
                     'evidence/rx9070xt/repeats/raw.txt', 'evidence/raw.md', 'private/run.py',
                     'rf-core/src/service.so', 'rf-core/desktop/id_ed25519.txt'):
            self.assertFalse(release.include(path), path)
        for path in ('control-center/src/main.rs', 'fixtures/calibration115.json',
                     'evidence/reference/runs.json', 'README.md', 'release_local.py',
                     'rf-core/desktop/foundry.py.patch', 'rf-core/desktop/monitor.py.patch',
                     'rf-core/src/service.rs', *release.REQUIRED):
            self.assertTrue(release.include(path), path)

    def test_release_inputs(self):
        self.assertEqual((release.ROOT / 'VERSION').read_text().strip(), '0.5')
        for name in ('rf-core/engines.json', 'rf-core/models.json'):
            manifest = json.loads((release.ROOT / name).read_bytes())
            self.assertIsInstance(manifest, dict)
            self.assertTrue(manifest)
        self.assertIn('control-center/src/service.rs', release.REQUIRED)
        for name in ('rf-core/desktop/test_routing05.py', 'rf-core/desktop/test_valinor05.py',
                     'rf-core/desktop/service/test_service.py', 'evidence/recheck1536.json'):
            self.assertIn(name, release.REQUIRED)

    SMOKE = b'''import unittest
from pathlib import Path
from tempfile import gettempdir
class Smoke(unittest.TestCase):
    def test_home(self):
        home = Path.home()
        self.assertEqual(home, Path(gettempdir()))
        (home / Path(__file__).stem).touch(exist_ok=False)
        Path('ran').write_text(str(home))
'''

    def test_archive_runs_all_suites_with_fresh_homes(self):
        archive = self.output / 'source.zip'
        check = self.output / 'check'
        with ZipFile(archive, 'w') as z:
            for name in release.REQUIRED | {'test_smoke.py'}:
                data = self.SMOKE if Path(name).match('test_*.py') else b''
                z.writestr(f'{release.PREFIX}/{name}', data)
        release.check_archive(archive, check)
        source = check / release.PREFIX
        for suite in (source, source / 'rf-core/desktop', source / 'rf-core/desktop/service'):
            home = Path((suite / 'ran').read_text())
            self.assertEqual(home.parent, check)
            self.assertFalse(home.exists())

    def test_embedded_credential_stops_release(self):
        tree = b'100644 blob a\trf-core/models.json\0'
        data = b'{"api_key": "' + b'x' * 24 + b'"}'
        with patch.object(release, 'git', side_effect=[tree, data]):
            with self.assertRaisesRegex(ValueError, 'Possible credential in rf-core/models.json'):
                list(release.sources('abc'))

    def test_artwork_keeps_blob_filters(self):
        tree = b'100644 blob a\tassets/radeon-foundry.png\0'
        with patch.object(release, 'git', side_effect=[tree, b'version https://git-lfs.github.com/spec/v1\n']):
            self.assertEqual(list(release.sources('abc')), [])
        marker = b'\0-----BEGIN ' + b'PRIVATE KEY-----'
        with patch.object(release, 'git', side_effect=[tree, marker]):
            with self.assertRaisesRegex(ValueError, 'Possible private key'):
                list(release.sources('abc'))

    def test_reproducible_extracted_suite(self):
        # Simulate Git objects so this test also runs in the Git-free ZIP.
        blobs = {'v': b'0.5\n', 's': b'#!/bin/sh\n', 'b': b'\0binary', 'x': b'\xff',
                 't': b'''import unittest
from pathlib import Path
class Smoke(unittest.TestCase):
    def test_source(self):
        self.assertEqual(Path('VERSION').read_text().strip(), '0.5')
        Path('ran').touch()
'''}
        tree = (b'100755 blob s\trun.sh\0' b'100644 blob v\tVERSION\0'
                b'100644 blob t\ttest_smoke.py\0' b'120000 blob link\tlink.py\0'
                b'100644 blob b\tb.py\0' b'100644 blob x\tx.txt\0')
        artwork = ('assets/radeon-foundry.png', 'assets/social-preview.png',
                   'control-center/src/card.rgba', 'control-center/src/mark.rgba')
        for name in release.REQUIRED - {'VERSION'}:
            tree += f'100644 blob {name}\t{name}\0'.encode()
            blobs[name] = (b'' if name == 'tests/__init__.py' else
                           self.SMOKE if Path(name).match('test_*.py') else b'{"example": true}')
        for name in artwork:
            tree += f'100644 blob {name}\t{name}\0'.encode()
            blobs[name] = b'\0\xff' + name.encode()

        def git(*args):
            if args == ('rev-parse', '--verify', 'HEAD^{commit}'):
                return b'abc\n'
            if args == ('ls-tree', '-rz', 'abc'):
                return tree
            self.assertEqual(args[:2], ('cat-file', 'blob'))
            return blobs['v' if args[2] == 'abc:VERSION' else args[2]]

        with patch.object(release, 'git', git):
            _, archive, checksum = release.build(self.output)
            first = archive.read_bytes()
            release.build(self.output)
        self.assertEqual(first, archive.read_bytes())
        self.assertEqual(checksum.read_bytes(),
                         f'{hashlib.sha256(first).hexdigest()}  {archive.name}\n'.encode())
        with ZipFile(archive) as z:
            self.assertEqual(z.namelist(), [f'{release.PREFIX}/{name}' for name in
                                            sorted([*release.REQUIRED, *artwork, 'run.sh', 'test_smoke.py'])])
            for name in artwork:
                self.assertEqual(z.read(f'{release.PREFIX}/{name}'), blobs[name])
            self.assertEqual(z.getinfo(f'{release.PREFIX}/run.sh').external_attr >> 16, 0o100755)
        self.assertEqual(set(self.output.iterdir()), {archive, checksum})

    def test_failed_check_leaves_no_artifacts(self):
        with patch.object(release, 'git', side_effect=[b'abc', b'0.5']), \
                patch.object(release, 'sources', return_value=[('VERSION', 0o100644, b'0.5')]):
            with self.assertRaisesRegex(ValueError, 'Missing source tests'):
                release.build(self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_missing_service_rejects_archive(self):
        files = [(name, 0o100644, b'') for name in release.REQUIRED | {'test_smoke.py'}
                 if name != 'control-center/src/service.rs']
        with patch.object(release, 'git', side_effect=[b'abc', b'0.5']), \
                patch.object(release, 'sources', return_value=files):
            with self.assertRaisesRegex(ValueError, 'Missing release inputs: control-center/src/service.rs'):
                release.build(self.output)
        self.assertEqual(list(self.output.iterdir()), [])
