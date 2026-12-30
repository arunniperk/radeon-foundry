"""Offline TLS relay tests. All sockets use ephemeral loopback ports."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import laptop_api as api


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.server.calls.append((self.command, self.path, body, self.headers))
        self.send_response(self.server.status)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        self.wfile.write(b'data: test\n\ndata: [DONE]\n\n')

    do_GET = do_POST = respond


class Laptop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-days', '1', '-subj', '/CN=loopback', '-addext',
                        'subjectAltName=IP:127.0.0.1', '-keyout', 'key.pem',
                        '-out', 'cert.pem'], cwd=cls.base, check=True, capture_output=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(tmp.cleanup)
        share = Path(tmp.name)
        self.agent, self.local = secrets.token_hex(32), secrets.token_hex(32)
        self.root = share/'rf-core/laptop'
        self.service = share/'rf-core/service/key'
        for folder, service, agent, local in [
                (self.root, self.service, self.agent, self.local),
                (share/'rf-laptop', share/'rf-launcher/key', 'a'*48, 'b'*48)]:
            folder.mkdir(mode=0o700, parents=True)
            service.parent.mkdir(mode=0o700, parents=True)
            for path, data in [(folder/'desktop.crt', (self.base/'cert.pem').read_bytes()),
                               (folder/'desktop.key', (self.base/'key.pem').read_bytes()),
                               (folder/'agent.key', agent.encode()), (service, local.encode())]:
                path.write_bytes(data)
                path.chmod(0o600)
        self.enterContext(patch.object(api, 'ROOT', share/'rf-laptop'))
        self.enterContext(patch.dict(os.environ, RF_CORE_STAGE='1'))

    def test_legacy_without_binding(self):
        del os.environ['RF_CORE_STAGE']
        with patch.object(api, 'Server') as factory:
            relay = api.make_server()
            factory.assert_called_once_with((api.HOST, 11439), api.Agent)
            self.assertEqual((relay.allowed, relay.upstream), (api.LAN, 11438))
            self.assertEqual(relay.auth, b'Bearer '+b'a'*48)
            self.assertEqual(relay.local, 'Bearer '+'b'*48)

    def test_closed_before_bind_even_with_legacy_files(self):
        with patch.object(api, 'Server') as factory:
            with patch.dict(os.environ, RF_CORE_STAGE='yes'), self.assertRaises(SystemExit):
                api.make_server()
            for value in ['', 'short', self.agent, self.local+'\ninvalid']:
                self.service.write_text(value)
                with self.assertRaises(SystemExit):
                    api.make_server()
            self.service.write_text(self.local)
            self.service.chmod(0o644)
            with self.assertRaises(SystemExit):
                api.make_server()
            self.service.unlink()
            with self.assertRaises(FileNotFoundError):
                api.make_server()
            self.service.symlink_to(api.ROOT.parent/'rf-launcher/key')
            with self.assertRaises(SystemExit):
                api.make_server()
            factory.assert_not_called()

    def serve(self, server):
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def test_tls(self):
        loopback = ('127.0.0.1', 0)
        mock = ThreadingHTTPServer(loopback, Upstream)
        mock.calls, mock.status = [], 200
        self.serve(mock)
        server_type = api.Server
        def ephemeral(address, handler):
            self.assertEqual(address, ('127.0.0.1', 11441))
            return server_type(loopback, handler)
        with patch.object(api, 'Server', ephemeral):
            relay = api.make_server()
        self.assertEqual(relay.upstream, 11440)
        self.assertFalse(relay.verify_request(None, (api.HOST, 1)))
        targets = []
        def connect(host, port, timeout):
            targets.append((host, port))
            return http.client.HTTPConnection(*mock.server_address, timeout=3)
        self.enterContext(patch.object(api, 'HTTPConnection', connect))
        self.serve(relay)
        tls = ssl.create_default_context(cafile=str(self.root/'desktop.crt'))
        def request(path, body=None, token=self.agent):
            client = http.client.HTTPSConnection(*relay.server_address, context=tls, timeout=3)
            try:
                client.request('GET' if body is None else 'POST', path, body,
                               {'Authorization': 'Bearer '+token, 'X-Foundry-Active-Only': '0'})
                response = client.getresponse()
                return response.status, response.read()
            finally:
                client.close()

        for token in ('', 'a'*48, self.local):
            self.assertEqual(request('/v1/models', token=token)[0], 401)
        for path in ('/load', '/stop', '/core/v1/downloads'):
            self.assertEqual(request(path, b'')[0], 404)
            self.assertEqual(request(path, b'{}')[0], 404)
        self.assertEqual(request('/core/v1/status')[0], 404)
        self.assertEqual(request('/v1/completions', b'{}')[0], 400)
        self.assertEqual(targets, [])
        payload = b'{"model":"synthetic","stream":true}'
        for path, data in [('/v1/models', None), ('/v1/chat/completions', payload),
                           ('/v1/completions', payload)]:
            self.assertEqual(request(path, data), (200, b'data: test\n\ndata: [DONE]\n\n'))
            method, route, body, headers = mock.calls[-1]
            self.assertEqual((method, route, body), ('POST' if data else 'GET', path, data or b''))
            self.assertEqual(headers.get_all('Authorization'), ['Bearer '+self.local])
            self.assertEqual(headers.get_all('X-Foundry-Active-Only'), ['1'])
        mock.status = 500
        status, body = request('/v1/models')
        self.assertEqual(status, 503)
        self.assertNotIn(b'data: test', body)
        self.assertEqual(targets, [('127.0.0.1', 11440)]*4)


if __name__ == '__main__':
    unittest.main()
