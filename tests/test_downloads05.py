import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

import downloads05 as d


class DownloadTests(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(tmp)
        self.engine=Mock()
        self.enterContext(patch.dict(d.PAIRS,{'example': d.PROVIDERS['caldera']}))
        self.engine.inspect.return_value=[dict(name='Caldera / Basalt',ready=True)]
        self.file=dict(size=4,sha256=hashlib.sha256(b'good').hexdigest(),path='GGUF/model',
                       url='https://huggingface.co/source/model/resolve/'+40*'a'+'/file')
        self.catalog={'example':dict(name='Example',format='GGUF',files=[self.file])}
        self.manager=self.create()
        self.path=self.root/'Models/GGUF/model'
        self.path.parent.mkdir(parents=True)
        self.curl=self.enterContext(patch.object(d.subprocess,'run'))
        self.enterContext(patch.object(d.shutil,'disk_usage',return_value=Mock(free=10**12)))

    def create(self):
        return d.Manager(self.root,self.root,self.catalog,['example'],self.engine,self.root/'Models')

    def install(self,key='example'):
        self.manager.start(key)
        self.manager.worker.join(3)
        self.assertFalse(self.manager.status()['busy'])
        return self.manager.status()['models'][0]

    def test_display_only(self):
        import engine_setup05
        self.assertEqual(set(d.DISPLAY),set(engine_setup05.ENGINES))
        self.engine.inspect.return_value=[dict(name=n,ready=True) for n in d.DISPLAY]
        self.manager.progress('Building build-llama boosts')
        self.manager.error='Incomplete build: ExLlamaV3 / TabbyAPI'
        status=self.manager.status()
        self.assertEqual([e['name'] for e in status['engines']],list(d.DISPLAY.values()))
        self.assertEqual(status['message'],'Building RF HIP Accelerated')
        self.assertEqual(status['error'],'Incomplete build: RF HIP Vector')

    def test_runtime_metadata(self):
        self.catalog['example']['format']='EXL3 2.60'
        self.assertEqual(self.manager.info('example')['format'],'2.60 bpw')
        self.assertEqual(d.display('Valinor / KVMem / EXL3'), 'RF HIP Adaptive / RF Memory / RF HIP Vector')

    def test_engine_only(self):
        self.assertFalse(self.install('engines')['ready'])
        self.engine.ensure.assert_not_called()
        self.path.write_bytes(b'good')
        self.install('engines')
        self.engine.ensure.assert_called_once()
        self.engine.prepare.assert_not_called()
        self.curl.assert_not_called()

    def test_verify_pair_and_repair_without_transfer(self):
        self.path.write_bytes(b'good')
        self.assertTrue(self.install()['ready'])
        self.engine.inspect.return_value=[]
        self.assertFalse(self.manager.info('example')['ready'])
        self.assertFalse(self.install()['ready'])
        self.assertIn('Engine verification failed',self.manager.error)
        self.engine.inspect.return_value=[dict(name='Caldera / Basalt',ready=True)]
        self.assertTrue(self.install()['ready'])
        self.curl.assert_not_called()

    def test_all_seven_pairings(self):
        import engine_setup05 as setup
        catalog=json.loads((d.SOURCE/'model_catalog05.json').read_text())
        self.assertEqual(len(catalog),7)
        for key in catalog:
            required=d.PAIRS[key]
            self.assertTrue(set(required)<=setup.ENGINES.keys())
            self.engine.inspect.return_value=[dict(name=n,ready=True) for n in required]
            manager=d.Manager(self.root,self.root,catalog,catalog,self.engine,self.root/'Models')
            with patch.object(manager,'obtain') as obtain:
                manager.run(key)
                obtain.assert_called_once_with(key)
            self.assertEqual(self.engine.ensure.call_args.args[2],set(required))
            self.assertEqual(manager.info(key)['engine'],d.DISPLAY[required[0]])
            self.assertFalse(manager.info(key,set(required[:-1]))['engine_ready'])

    def test_resume_and_cache(self):
        part=self.path.with_suffix('.part')
        part.write_bytes(b'go')
        self.assertEqual(self.manager.info('example')['missing_bytes'],2)
        def append(cmd,check):
            self.assertIn('--continue-at',cmd)
            with part.open('ab') as out:out.write(b'od')
        self.curl.side_effect=append
        self.assertTrue(self.install()['ready'])
        self.assertEqual(self.path.read_bytes(),b'good')
        self.assertTrue(self.create().info('example')['ready'])
        self.assertTrue(self.install()['ready'])
        self.curl.assert_called_once()
        self.path.write_bytes(b'fail')
        self.assertFalse(self.install()['ready'])
        self.assertIn('mismatch',self.manager.error)
        self.assertEqual(self.path.read_bytes(),b'fail')

    def test_existing_verified_without_transfer(self):
        self.path.write_bytes(b'good')
        self.assertTrue(self.install()['ready'])
        self.curl.assert_not_called()

    def test_deleted_conversion_needs_preparation_only(self):
        self.path.write_bytes(b'good')
        with patch.dict(d.PREPARED,{'example':{'draft':4}}):
            draft=self.manager.models/'draft'
            draft.write_bytes(b'file')
            self.assertTrue(self.install()['ready'])
            draft.unlink()
            self.assertFalse(self.manager.info('example')['ready'])
            self.assertEqual(self.manager.info('example')['missing_bytes'],0)
            self.curl.assert_not_called()

    def test_bad_transfer(self):
        self.curl.side_effect=lambda *a,**kw:self.path.with_suffix('.part').write_bytes(b'fail')
        self.assertFalse(self.install()['ready'])
        self.assertFalse(self.path.exists())
        self.engine.prepare.assert_not_called()

    def test_invalid_manifest(self):
        for field,value in [('path','../outside'),('path','/tmp/test'),('size',0),('url','https://example.com')]:
            with patch.dict(self.file,{field:value}),self.assertRaises(ValueError):self.create()

    def test_busy_and_invalid(self):
        self.manager.active='engines'
        self.manager.start('engines')
        with self.assertRaises(BlockingIOError):self.manager.start('example')
        with self.assertRaises(ValueError):self.manager.start('https://example.com')
