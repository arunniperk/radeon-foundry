"""Loopback tests with a temporary workspace, synthetic telemetry and no engine."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch


class ServiceTest(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        use = stack.enter_context
        root = Path(use(tempfile.TemporaryDirectory()))
        (root / 'build').mkdir()
        token = secrets.token_hex(16)
        (root / 'key').write_text(token)
        self.headers = {'Authorization': 'Bearer ' + token}
        use(patch.dict(os.environ, RF_ROOT=str(root), RF_STATE_DIR=str(root)))
        os.environ.pop('RF_AUTO_RESOURCES', None)
        os.environ.pop('RF_CORE_POLICY', None)
        gpu = root / '0000:0d:00.0'
        (gpu / 'hwmon/hwmon0').mkdir(parents=True)
        modules = {name: Mock() for name in ('gpu_devices', 'qwen4_local', 'inkling_local',
                   'desktop_policy', 'cascade', 'auto_resources', 'routing05', 'runtime115')}
        modules['gpu_devices'].primary.return_value = gpu
        modules['gpu_devices'].hip_id.return_value = '0'
        modules['cascade'].ID = 'stub'
        modules['cascade'].NAME = 'Test model'
        modules['desktop_policy'].capacity.side_effect = lambda model, k: k * 1024
        modules['desktop_policy'].cache_args.return_value = []
        modules['inkling_local'].PROFILES = {'greedy': 'stub'}
        modules['auto_resources'].choose.return_value = {'label': 'baseline'}
        modules['auto_resources'].IDLE = {'gemma':1800}
        use(patch.dict(sys.modules, modules))
        use(patch.object(sys, 'path', sys.path.copy()))
        spec = importlib.util.spec_from_file_location('staged', Path(__file__).with_name('foundry.py'))
        f = self.f = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(f)
        f.pool = f.Pool()
        f.pool.used = lambda: 750
        self.connect = f.connect
        server = use(f.ThreadingHTTPServer(('127.0.0.1', 0), f.Handler))
        self.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        stack.callback(lambda: f.pool.fd and f.pool.fd.close())
        self.load = dict(model='gemma4-26b', window=32, idle_only=True)

    def test_qwen_profile_a_admission(self):
        f=self.f
        plan=(f.RUNTIME,['python','qwen38.py','32','3'],{},8081)
        for window,used,tight in ((64,400,False),(32,653,False),(32,400,True)):
            self.assertIsNone(f.restore_qwen('qwen38-122b',window,used,plan,tight))
        self.assertEqual(plan[1][-1],'3')
        self.assertIn('Profile A',f.restore_qwen('qwen38-122b',32,652,plan))
        self.assertEqual(plan[1][-1],'4')
        self.assertEqual(plan[2],dict(QWEN38_RESERVE='1536',QWEN38_PMIN='0.5',
                                      QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096'))

    def test_qwen4_requires_local_profile(self):
        f=self.f
        plan=(f.RUNTIME,['./run.sh','qwen4'],{'WIDTH':'6'},8081)
        restore=lambda used:f.restore_qwen('qwen4-35b',32,used,plan)
        self.assertIsNone(restore(400))
        path=f.FINAL/'logs/hot-1798023568420009953/expert.bin'
        path.parent.mkdir(parents=True);path.write_bytes(b'fixture')
        f.qwen4_local.verify.side_effect=ValueError
        self.assertIsNone(restore(400))
        f.qwen4_local.verify.side_effect=None
        self.assertIsNone(restore(801))
        self.assertEqual(plan[2],{'WIDTH':'6'})
        self.assertIn('Profile A',restore(800))
        self.assertEqual(plan[2]['WIDTH'],'8')
        self.assertEqual(plan[2]['RF_HOT'],str(path))
        self.assertEqual(plan[2]['STQ_DECAY'],'0.85')
        self.assertEqual(plan[2]['STQ_RESERVE'],'1536')
        self.assertEqual(plan[2]['STQ_KV'],'nvfp4')

    def request(self, data=None, auth=True):
        path = '/core/v1/status' if data is None else '/load'
        with self.connect(self.port, 'GET' if data is None else 'POST', path,
                          None if data is None else json.dumps(data), self.headers if auth else {}, 2) as r:
            return r.status, json.load(r)

    def test_catalog_reports_loaded_model_and_window(self):
        f=self.f
        for key in (None,'gemma4-26b','qwen4-35b'):
            f.pool.key='exited-worker' if key is None else key
            f.pool.ready=(Mock(poll=lambda:1 if key is None else None),{'active':f.pool.key})
            with self.connect(self.port,'GET','/v1/models',None,self.headers,2) as r:
                self.assertEqual(r.status,200)
                rows=json.load(r)['data']
            self.assertEqual([m['id'] for m in rows if m['loaded']], [key] if key else [])
            self.assertEqual({m['id']:m['context_length'] for m in rows},{k:v[2] for k,v in f.MODELS.items()})

    def test_download_catalog(self):
        f=self.f
        f.installer=Mock()
        f.installer.status.return_value={'busy':False}
        for body,auth,code in [(None,False,401),(None,True,200),({'id':'engines'},False,401),
                              ({'id':'other'},True,400),({'id':'engines','url':'extra'},True,400),
                              ({'id':'engines'},True,200)]:
            with self.connect(self.port,'GET' if body is None else 'POST','/core/v1/downloads',
                              None if body is None else json.dumps(body),self.headers if auth else {},2) as r:
                self.assertEqual(r.status,code)
                r.read()
        f.installer.start.assert_called_once_with('engines')

    def test_profile_selection(self):
        f = self.f
        f.installer = Mock()
        f.installer.status.return_value = {'busy': False}
        f.installer.start.side_effect = f.apply_profile
        key = 'qwen4-35b'
        for value, code in [('invalid', 400), ([], 400), ('long', 200), ('quality', 200)]:
            with self.connect(self.port, 'POST', '/core/v1/downloads',
                              json.dumps({'id': key, 'profile': value}), self.headers, 2) as r:
                self.assertEqual(r.status, code)
                r.read()
            if code == 200:
                self.assertEqual(f.preference(key), value)
                self.assertEqual(json.loads(f.PREFS.read_text())[key], 256 if value == 'long' else 32)
        self.assertEqual(f.installer.start.call_count, 2)

    def test_auth_and_conflicts(self):
        f = self.f
        self.assertEqual(self.request(auth=False)[0], 401)
        self.assertEqual(self.request(self.load, auth=False)[0], 401)
        self.assertEqual(self.request(dict(self.load, idle_only='true'))[0], 400)
        with f.pool.lock:
            self.assertEqual(self.request(self.load)[0], 409)
            self.assertIsNone(self.request()[1]['active'])
        f.pool.key = 'qwen4-35b'
        f.pool.proc = Mock()
        f.pool.proc.poll.return_value = None
        f.pool.stop = Mock()
        f.pool.start = Mock()
        self.assertEqual(self.request(self.load)[0], 409)
        f.pool.stop.assert_not_called()
        f.pool.start.assert_not_called()
        self.assertFalse(f.PREFS.exists())
        self.assertEqual(self.request({'model': self.load['model']})[0], 200)
        f.pool.start.assert_called_once_with(self.load['model'])

    def test_removed_passes(self):
        for count in [2,3,True]:
            self.assertEqual(self.request(dict(model='qwen4-35b',window=32,loop_passes=count,idle_only=True))[0],400)

    def test_standard_override_is_load_scoped(self):
        f=self.f
        key='qwen4-35b'
        f.change(key,32)
        (f.STATE/('coding-'+key)).touch()
        payload=dict(model=key,window=32,standard=True,idle_only=True)
        with self.connect(self.port,'GET','/monitor',None,self.headers,2) as r:
            self.assertEqual(json.load(r)['coding_limits'],{key:800})
        f.pool.start=Mock()
        for invalid in [dict(window=64),dict(idle_only=False),dict(loop_passes=2),dict(standard='yes'),dict(model='gemma4-26b')]:
            self.assertEqual(self.request(payload|invalid)[0],400)
        self.assertEqual(self.request(payload)[0],200)
        f.pool.start.assert_called_once_with(key,standard=True)
        self.assertTrue(f.speed200.selected(f.STATE,key,32,1))
        f.pool.key=key; f.pool.coding=Mock()
        self.assertEqual(self.request(payload)[0],409)

    def test_rejected_admission_rolls_back(self):
        f = self.f
        key = self.load['model']
        before = f.MODELS[key]
        f.auto_resources.choose.side_effect = ValueError('Insufficient RAM')
        with patch.object(f.subprocess, 'Popen') as launch:
            self.assertEqual(self.request(self.load)[0], 503)
            launch.assert_not_called()
        self.assertEqual(f.MODELS[key], before)
        self.assertFalse(f.PREFS.exists())
        self.assertIsNone(f.pool.fd)
        self.assertIsNone(self.request()[1]['active'])

    def test_selected_plan(self):
        f = self.f
        f.select_plan.side_effect = lambda key, k, used, plan: (
            (plan[0], ['stub-engine'], {}, 0), 'chosen', 'measured')
        f.pool.watch = Mock()
        response = io.BytesIO(b'{"data":[{"id":"stub"}]}')
        response.status = 200
        f.connect = Mock(return_value=response)
        with patch.object(f.subprocess, 'Popen') as launch:
            launch.return_value.poll.return_value = None
            self.assertEqual(self.request(self.load)[0], 200)
            self.assertEqual(launch.call_args.args[0], ['stub-engine'])
            self.assertEqual(f.select_plan.call_args.args[:3], ('gemma4-26b', 32, 750))
            f.auto_resources.choose.assert_called_once()
            self.assertEqual(self.request(self.load)[0], 200)
            f.select_plan.assert_called_once()
            self.assertEqual(self.request(dict(self.load,window=64))[0],409)
            self.assertEqual(self.request(), (200, dict(version=1, active='gemma4-26b',
                             window=32, policy='safe', route='chosen', reason='measured')))
            self.assertEqual(json.loads(f.PREFS.read_text())['gemma4-26b'], 32)
            self.assertTrue((f.STATE / 'engine.log').exists())
            launch.return_value.poll.return_value = 1
            self.assertIsNone(self.request()[1]['active'])

    def test_runtime_and_custom_library(self):
        f=self.f
        for folder in (f.ROOT, f.FINAL, f.RUNTIME):
            folder.mkdir(parents=True)
            (folder/'run.sh').touch()
            (folder/'ie-bench.py').touch()
        f.cascade.FOLDER='fixture'
        for key in f.MODELS:
            cwd,_,options,_=f.baseline(key,500)
            self.assertEqual(cwd,f.RUNTIME)
            if key=='mistral5-nano-95b':
                self.assertEqual(Path(options['RF_EXL_MOUNT']), f.BASE.parent/'Models/Mistral-5-Nano-95B/EXL3')
        self.assertEqual(f.cascade.command.call_args.args[-1], f.BASE.parent/'Models/fixture')

    def test_host_guard(self):
        f = self.f
        proc = Mock(pid=123)
        proc.poll.side_effect = [None, 1]
        f.read_sample.return_value = (800, 1024, 45, 45)
        f.Guard.return_value.sample.side_effect = ValueError('Low RAM')
        with patch.object(f.os, 'killpg') as kill:
            f.pool.watch(proc)
            kill.assert_called_once_with(proc.pid, f.signal.SIGKILL)
        f.qwen4_local.check.assert_called_once_with(f.pool.gpu, f.pool.hw, 15850)
        f.Guard.return_value.sample.assert_called_once_with(800, 1024, 45, 45)
        self.assertEqual(f.pool.reason, 'Low RAM')


if __name__ == '__main__':
    unittest.main()
