import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import downloads05 as downloads
import profiles05 as profiles


class Profiles(unittest.TestCase):
    def test_catalog_and_bounds(self):
        self.assertEqual(set(profiles.OPTIONS),set(downloads.PAIRS))
        for key in profiles.OPTIONS:
            options=profiles.choices(key)
            self.assertEqual([p['window'] for p in options],[32,32,32,256])
            for p in options:
                for k,idle,tight in [(256,400,False),(32,2000,False),(32,600,True)]:
                    plan=(None,['runner'],{},0)
                    self.assertFalse(profiles.adjust(key,p['id'],k,idle,plan,tight))
                    self.assertEqual(plan,(None,['runner'],{},0))

    def test_model_specific(self):
        plan=(None,['runner'],{},0)
        self.assertTrue(profiles.adjust('inkling-2-mini','speed',32,600,plan,False))
        self.assertEqual(plan[1][-1],'32:6:p0.65')
        self.assertTrue(profiles.adjust('inkling-2-mini','quality',32,600,plan,False))
        self.assertEqual(plan[1][-1],'32:0:original')
        self.assertTrue(profiles.adjust('gemma4-26b','quality',32,600,plan,False))
        self.assertEqual(plan[2]['GEMMA_BUDGET'],'4096')

    def test_no_download_when_ready_and_no_apply_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); engine=Mock(); key='qwen4-35b'
            catalog=json.loads((downloads.SOURCE/'model_catalog05.json').read_text())
            m=downloads.Manager(root,root,catalog,catalog,engine)
            engine.inspect.return_value=[dict(name=m.pairs[key][0],ready=True)]
            with patch.object(m,'info',return_value=dict(ready=True)),patch.object(m,'obtain') as obtain:
                m.run(key,'long'); obtain.assert_not_called()
            self.assertEqual(profiles.read(root),{key:'long'})
            with patch.object(m,'obtain',side_effect=ValueError('bad digest')):m.run(key,'speed')
            self.assertEqual(profiles.read(root),{key:'long'})
            self.assertRaises(ValueError,m.start,key,'unsupported')
