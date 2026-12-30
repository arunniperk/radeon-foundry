from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import webui05 as webui


class WebWindow(TestCase):
    def test_existing_service_keeps_its_own_lifecycle(self):
        with patch.object(webui, 'healthy', return_value=True), patch.object(webui.subprocess, 'call', return_value=0) as desktop:
            self.assertEqual(webui.launch(3000, ['desktop']), 0)
            self.assertEqual(desktop.call_args.kwargs['env']['RF_WEBUI_PORT'], '3000')

    def test_port_bounds(self):
        for port in [0, 80, 65536]:
            with self.assertRaises(SystemExit):
                webui.launch(port, ['desktop'])

    def test_temporary_backend_stops_and_renderer_has_no_core_credential(self):
        with TemporaryDirectory() as tmp, patch.dict(webui.os.environ, {'HOME':tmp,'RF_STATE_DIR':tmp},clear=True), \
             patch.object(webui, 'healthy', side_effect=[False,True]), patch.object(webui.socket,'socket'), \
             patch.object(webui.subprocess,'Popen') as child, patch.object(webui.subprocess,'call',return_value=0) as desktop:
            (Path(tmp)/'key').write_text('test-local-key')
            exe=Path(tmp)/'.local/share/rf-webui/bin/open-webui'
            exe.parent.mkdir(parents=True)
            exe.touch()
            child.return_value.poll.return_value=None
            self.assertEqual(webui.launch(3000,['window']),0)
            self.assertEqual(child.call_args.kwargs['env']['OPENAI_API_KEY'],'test-local-key')
            self.assertNotIn('test-local-key', desktop.call_args.kwargs['env'].values())
            child.return_value.terminate.assert_called_once()
