import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import speed200


class TestSpeed200(unittest.TestCase):
    def test_opt_in_scope(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', RF_CODE05='1'):
            state = Path(tmp)
            for key, (_, _, limit, _) in speed200.PRESETS.items():
                self.assertFalse(speed200.enabled(state, key, 32, 1, limit))
                (state / ('coding-' + key)).touch()
                self.assertTrue(speed200.enabled(state, key, 32, 1, limit))
                for ctx, passes, idle in [(64, 1, limit), (32, 2, limit), (32, 1, limit+1), (32, 1, 0)]:
                    self.assertFalse(speed200.enabled(state, key, ctx, passes, idle))
                with patch.dict('os.environ', RF_CODE05='0'):
                    self.assertFalse(speed200.enabled(state, key, 32, 1, limit))

    def test_desktop_default(self):
        body = dict(temperature=0.2, rf_default_temperature=True)
        speed200.configure(body)
        self.assertEqual(body, dict(temperature=0, reasoning_effort='none'))

    def test_user_override(self):
        for field in ['reasoning_effort','tools','chat_template_kwargs','enable_thinking']:
            original = {field: 'high', 'temperature': 0.2}
            body = dict(original, rf_default_temperature=False)
            speed200.configure(body)
            self.assertEqual(original, body)

    def test_private_memory_only(self):
        self.assertEqual(speed200.PRESETS['muse-glimmer-30b'][1], 'tempest-16-nvfp4-eager-vision')
        self.assertEqual(speed200.PRESETS['qwen4-35b'][1], 'tempest-8-nvfp4')

    def test_selection_preserves_other_windows(self):
        import json
        with tempfile.TemporaryDirectory() as tmp, patch.object(speed200,'plan') as plan:
            state = Path(tmp)
            prefs = state / 'windows.json'
            prefs.write_text('{"other":128}')
            plan.return_value = (tempfile.TemporaryDirectory(dir=state), None)
            speed200.select(state, ['qwen4-35b'], True)
            self.assertEqual(json.loads(prefs.read_text()), {'other':128,'qwen4-35b':32})
            self.assertTrue((state/'coding-qwen4-35b').exists())
            speed200.select(state, ['qwen4-35b'], False)
            self.assertFalse((state/'coding-qwen4-35b').exists())
