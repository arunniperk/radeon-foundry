import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import upstream05 as up


A, B = 'a' * 40, 'b' * 40


def file(repo, sha=A):
    return {'url': f'https://huggingface.co/team/{repo}/resolve/{sha}/weights'}


class UpdatesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'runtime'
        self.root.mkdir()
        self.state = self.root / 'state'
        (self.root / '../VERSION').write_text('0.5')
        (self.root / 'engines.tsv').write_text(
            f'x\th\tp\thttps://codeload.github.com/org/secret/tar.gz/{A}\n'
            'y\th\tp\thttps://github.com/org/secret/releases/download/v1/linux.tar.gz\n'
            f'z\th\tp\thttps://codeload.github.com.invalid/org/private/tar.gz/{B}')
        self.catalog = {'one': {'files': [file('main'), file('main'), file('assistant')]},
                        'two': {'files': [file('main')]}, 'three': {'files': [file('missing')]}}
        source = patch.object(up, 'SOURCE', self.root)
        source.start()
        self.addCleanup(source.stop)
        network = patch.object(up, 'HTTPSConnection')
        self.https = network.start()
        self.addCleanup(network.stop)
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200

    def test_public_metadata_only(self):
        self.catalog['bad'] = {'files': [{'url': f'https://huggingface.co@evil.org/a/b/resolve/{A}/x'}]}
        self.response.read.side_effect = [json.dumps(obj) for obj in (
            {'sha': B}, {'sha': A}, {'sha': 'invalid'}, [{'sha': B}],
            {'tag_name': 'v1'}, {'tag_name': 'v0.10'})]
        updates = up.Updates(self.state, self.catalog)
        summary, models = updates._check()
        self.assertEqual(models, dict(one='changed', two='current', three='unknown', bad='unknown'))
        self.assertEqual(summary['app'], 'v0.10 available')
        self.assertEqual(summary['changed_engines'], 1)
        self.assertEqual(summary['unavailable'], 2)
        self.assertEqual([c.args[0] for c in self.https.call_args_list],
                         ['huggingface.co'] * 3 + ['api.github.com'] * 3)
        self.assertEqual([c.args for c in self.client.request.call_args_list], [
            ('GET', '/api/models/team/assistant?expand=sha'),
            ('GET', '/api/models/team/main?expand=sha'),
            ('GET', '/api/models/team/missing?expand=sha'),
            ('GET', '/repos/org/secret/commits?per_page=1'),
            ('GET', '/repos/org/secret/releases/latest'),
            ('GET', '/repos/arunniperk/radeon-foundry/releases/latest')])
        for request in self.client.request.call_args_list:
            self.assertEqual(set(request.kwargs['headers']), {'User-Agent', 'Accept'})

    def test_offline_redirect_and_malformed(self):
        self.client.request.side_effect = [TimeoutError(), None, None, None, None, None]
        self.response.status = 302
        summary, models = up.Updates(self.state, self.catalog)._check()
        self.assertEqual(summary['unavailable'], 6)
        self.assertEqual(set(models.values()), {'unknown'})
        self.response.read.assert_not_called()
        self.client.request.side_effect = None
        self.response.status = 200
        self.response.read.return_value = b'not json'
        self.assertEqual(up.Updates(self.state, self.catalog)._check()[0]['unavailable'], 6)

    @patch.object(up.threading, 'Timer')
    def test_background_cache_force_and_expiry(self, timer):
        entered, release, done = threading.Event(), threading.Event(), threading.Event()
        timer.return_value.start.side_effect = done.set

        def answer(kind, repo):
            entered.set()
            release.wait(2)
            return 'v0.5.0' if kind == 'release' else A

        with patch.object(up, '_metadata', side_effect=answer) as metadata:
            updates = up.Updates(self.state, self.catalog)
            self.assertEqual(updates.snapshot()[0]['checked_at'], 0)
            updates.start()
            self.assertTrue(entered.wait(2))
            try:
                updates.start(force=True)
                summary, models = updates.snapshot()
                self.assertTrue(summary['checking'])
                self.assertEqual(set(models.values()), {'checking'})
            finally:
                release.set()
            self.assertTrue(done.wait(2))
            self.assertEqual(metadata.call_count, 6)
            summary, models = updates.snapshot()
            self.assertFalse(summary['checking'])
            self.assertEqual(summary['app'], 'Current')
            self.assertNotIn('secret', updates._path.read_text())
            cached = up.Updates(self.state, self.catalog)
            cached.start()
            self.assertEqual(cached.snapshot(), (summary, models))
            self.assertEqual(metadata.call_count, 6)
            done.clear()
            cached.start(force=True)
            self.assertTrue(done.wait(2))
            self.assertEqual(metadata.call_count, 12)
            done.clear()
            with patch.object(up.time, 'time', return_value=cached.snapshot()[0]['checked_at'] + up.DAY):
                cached.start()
                self.assertTrue(done.wait(2))
                self.assertEqual(metadata.call_count, 18)

    def test_invalid_cache_and_changed_inventory(self):
        self.state.mkdir()
        (self.state / 'upstream05.json').write_text('broken')
        updates = up.Updates(self.state, self.catalog)
        self.assertEqual(updates.snapshot()[0]['checked_at'], 0)
        self.response.status = 403
        updates._save(*updates._check())
        self.catalog['two']['files'] = [file('main', B)]
        self.assertEqual(up.Updates(self.state, self.catalog).snapshot()[0]['checked_at'], 0)


if __name__ == '__main__':
    unittest.main()
