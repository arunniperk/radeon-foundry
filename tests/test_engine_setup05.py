"""Offline engine setup tests: fake artifacts and recorded build commands only."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import engine_setup05 as setup


def artifact(path, size=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('wb') as stream:
        stream.truncate(size)  # Sparse stand-ins; no model bytes are read.
    path.chmod(0o700)


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'RadeonFoundry'
        self.models = self.root.parent/'Models'
        self.runtime = setup.runtime(self.root)
        self.release = self.root/'build/rf-release-test'
        self.messages = []
        guard = patch.object(setup, '_run')
        self.run_command = guard.start()
        self.addCleanup(guard.stop)

    def populate(self, fresh=None):
        for file in setup.NATIVE:
            artifact((fresh or self.release)/file)
        for dirs, files in setup.ENGINES.values():
            base = fresh or (self.root if setup.VAL in dirs else self.release)
            for file in files:
                artifact(base/file)

    def ensure(self):
        setup.ensure(self.root, self.messages.append)

    def prepare(self, key):
        setup.prepare(self.root, key, self.messages.append)

    def test_inspect_read_only_no_weights(self):
        rows = setup.inspect(self.root)
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(set(row) == {'name', 'ready'} and row['ready'] is False for row in rows))
        self.assertFalse(self.root.exists())
        self.populate()
        self.assertFalse(any(row['ready'] for row in setup.inspect(self.root)))
        self.ensure()
        self.assertTrue(all(row['ready'] for row in setup.inspect(self.root)))
        (self.release/setup.CAL/'bin/basalt').chmod(0o600)
        (self.release/'build/nemo-hip/bin/libggml-hip.so').unlink()
        self.assertEqual([r['name'] for r in setup.inspect(self.root) if not r['ready']],
                         ['Caldera / Basalt', 'llama.cpp'])

    def test_ready_tracks_assembled_runtime(self):
        self.populate()
        self.ensure()
        (self.runtime/setup.TABBY/'api_tokens.yml').unlink()
        (self.runtime/setup.IE).unlink()
        self.assertEqual([r['name'] for r in setup.inspect(self.root) if not r['ready']],
                         ['SaloQT / rdna4-amd-infer', 'ExLlamaV3 / TabbyAPI'])
        (self.runtime/'run.sh').unlink()
        self.assertFalse(any(row['ready'] for row in setup.inspect(self.root)))
        self.ensure()
        self.assertTrue(all(row['ready'] for row in setup.inspect(self.root)))

    def test_reuse_and_private_launchers(self):
        self.populate()
        upstream = self.release/setup.TABBY/'api_tokens.yml'
        upstream.write_text('fixture')
        self.ensure()
        token = self.runtime/setup.TABBY/'api_tokens.yml'
        self.assertFalse(token.samefile(upstream))
        self.assertEqual(token.stat().st_mode & 0o777, 0o600)
        before = token.stat().st_ino
        self.ensure()
        self.assertEqual(token.stat().st_ino, before)
        self.assertEqual(upstream.read_text(), 'fixture')
        self.assertTrue((self.runtime/'run.sh').stat().st_mode & 0o100)
        self.assertTrue((self.runtime/setup.IE).samefile(self.release/setup.IE))
        self.assertFalse(self.models.exists())
        for relative, target in setup.LINKS.items():
            self.assertEqual((self.runtime/relative).resolve(), self.models/target)
        self.run_command.assert_not_called()
        self.assertTrue(all(isinstance(m, str) for m in self.messages))

    def test_only_missing_archives_selected(self):
        self.root.mkdir()
        setup._recipes(self.root, {setup.IE})
        rows = (self.root/'engines.tsv').read_text().splitlines()
        self.assertEqual([line.split('\t')[2] for line in rows], [setup.IE])
        setup._recipes(self.root, {'src/strata-current'})
        rows = (self.root/'engines.tsv').read_text().splitlines()
        self.assertEqual(len(rows), 2)
        self.assertTrue(all('qwen38' in row.split('\t')[0] for row in rows))

    def test_single_pair_without_other_providers(self):
        for file in (*setup.NATIVE, *setup.ENGINES['Strata'][1]):
            artifact(self.release/file)
        setup.ensure(self.root, self.messages.append, {'Strata'})
        self.assertTrue((self.runtime/'build/qwen38-engine/strata').is_file())
        self.assertFalse((self.runtime/setup.CAL).is_symlink())
        self.run_command.assert_not_called()

    @patch.object(setup.shutil, 'which', return_value='available')
    @patch.object(setup.os, 'geteuid', return_value=1000)
    def test_fresh_engine_only_build_and_resume(self, *_):
        install = self.runtime/'install'

        def simulate(base, *args):
            self.assertEqual(base, install)
            if args == (setup.PY, 'fetch.py', 'all', 'engines'):
                (install/('src/valinor-'+setup.VAL_REV)).mkdir()
            if args == ('bash', 'build-glimmer'):
                self.populate(install)

        self.run_command.side_effect = simulate
        self.ensure()
        calls = [c.args[1:] for c in self.run_command.call_args_list]
        self.assertIn((setup.PY, 'fetch.py', 'all', 'engines'), calls)
        self.assertTrue(all('models' not in c and 'setup.sh' not in c and 'prepare-qwen38' not in c for c in calls))
        self.assertEqual([c[1:] for c in calls if c[0]=='bash'], [('build-llama',), ('build-llama', 'boosts'),
            ('build-caldera',), ('build-ie-eval',), ('build-valinor',), ('build-glimmer',)])
        self.assertNotIn('models/', (install/'build-ie-eval').read_text())
        self.assertNotIn('rf-release-test', (install/'build-valinor').read_text())
        self.assertNotIn('huggingface.co', (install/'engines.tsv').read_text())
        self.assertIn(setup.VAL_SHA, (install/'engines.tsv').read_text())
        self.assertFalse(self.models.exists())
        self.run_command.reset_mock()
        self.ensure()
        self.run_command.assert_not_called()

    @patch.object(setup.shutil, 'which', return_value='available')
    @patch.object(setup.os, 'geteuid', return_value=1000)
    def test_missing_native_blocks_publication_and_retry_recovers(self, *_):
        install = self.runtime/'install'
        for file in setup.ENGINES['Strata'][1]:
            artifact(install/file)
        with self.assertRaisesRegex(RuntimeError, 'Missing native Python'):
            setup.ensure(self.root, self.messages.append, {'Strata'})
        self.assertFalse((install/'.complete').exists())
        self.assertFalse(any(r['ready'] for r in setup.inspect(self.root)))
        for file in setup.NATIVE:
            artifact(install/file)
        setup.ensure(self.root, self.messages.append, {'Strata'})
        self.assertTrue((install/'.complete').exists())
        self.assertFalse(list(install.glob('.pending-*')))

    @patch.object(setup.shutil, 'which', return_value='available')
    @patch.object(setup.os, 'geteuid', return_value=1000)
    def test_failed_build_not_published(self, *_):
        self.run_command.side_effect = subprocess.CalledProcessError(2, 'fixture')
        with self.assertRaises(subprocess.CalledProcessError):
            self.ensure()
        self.assertFalse((self.runtime/'install/.complete').exists())
        self.assertFalse(any(r['ready'] for r in setup.inspect(self.root)))

    @patch.object(setup.shutil, 'disk_usage')
    def test_inkling_conversion_and_reuse(self, disk):
        disk.return_value.free = 100*1024**3
        folder = self.models/setup.INK
        folder.mkdir(parents=True)

        def simulate(base, py, script, *args):
            self.assertEqual(py, setup.PY)
            if 'dspark' in script:
                artifact(args[2], 204662656)
            else:
                self.assertEqual(args[0], folder/setup.ORIGINAL)
                self.assertIn(r'^output\.weight$=Q4_K', args)
                artifact(args[args.index('--out')+1], 12344518624)

        self.run_command.side_effect = simulate
        self.prepare('inkling-2-mini')
        self.prepare('inkling-2-mini')
        self.assertEqual(self.run_command.call_count, 2)
        self.assertTrue((folder/'Optimized/ie-fast.gguf').exists())

    @patch.object(setup.shutil, 'disk_usage')
    def test_cascade_rejects_incomplete_draft(self, disk):
        disk.return_value.free = 4*1024**3
        folder = self.models/setup.cascade.FOLDER/'DFlash2'
        folder.mkdir(parents=True)
        self.run_command.side_effect = lambda *args: artifact(args[-1])
        with self.assertRaisesRegex(RuntimeError, 'Unexpected size'):
            self.prepare(setup.cascade.ID)
        self.assertIn('--target-gguf', self.run_command.call_args.args)
        self.assertFalse((folder/'draft.gguf').exists())

    def test_qwen38_mtp_only_after_weights_and_recheck_outputs(self):
        self.populate()
        self.ensure()
        folder = self.models/setup.Q38
        folder.mkdir(parents=True)

        def simulate(base, command, script, stage, *args):
            if stage == 'fetch':
                self.assertEqual(script, setup.STRATA+'/tools/mtp_fetch.py')
                return
            self.assertEqual(script, 'prepare-qwen38')
            files = ({'pack/dense.bin':1538035200, 'pack/experts.bin':35454976000, 'pack/index.txt':1,
                      'pack/tokenizer/vocab.json':1, 'pack/tokenizer/chat_template.jinja':1} if stage == 'model' else
                     {'mtp/mtp-q2_0.gguf':889017216, 'mtp/rt/dense.bin':116099072, 'mtp/rt/experts.bin':707788800,
                      'mtp/rt/draft_vocab.bin':425196, 'mtp/rt/dense.txt':1})
            for path, size in files.items():
                artifact(folder/path, size)
            (folder/('.'+stage+'-ready')).touch()

        self.run_command.side_effect = simulate
        self.prepare('qwen38-122b')
        self.prepare('qwen38-122b')
        self.assertEqual([c.args[3] for c in self.run_command.call_args_list], ['model', 'fetch', 'mtp'])
        (folder/'pack/dense.bin').unlink()
        self.prepare('qwen38-122b')
        self.assertEqual(self.run_command.call_count, 4)

    def test_direct_models_do_not_run_converters(self):
        for key in ('qwen4-35b', 'gemma4-26b', 'muse-glimmer-30b', 'mistral5-nano-95b'):
            self.prepare(key)
        with self.assertRaises(ValueError):
            self.prepare('../outside')
        self.run_command.assert_not_called()
