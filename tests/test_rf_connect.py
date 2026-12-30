import http.client
import json
import ipaddress
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import rf_connect as rf


class Startup(unittest.TestCase):
    def test_public_error(self):
        raw=b'private text: request (85138 tokens) exceeds the available context size (32768 tokens)'
        error=rf.public_error(400,raw)['error']
        self.assertEqual(error['code'],'context_length_exceeded')
        self.assertIn('85,138',error['message'])
        self.assertIn('32,768',error['message'])
        self.assertNotIn('private',str(error))
        self.assertEqual(rf.public_error(400,json.dumps(error).encode())['error']['code'],error['code'])
        self.assertIn('Load',rf.public_error(409,b'')['error']['message'])

    def test_mode_and_missing_remote(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rf,'STATE',Path(tmp)):
            c=rf.Controller()
            self.assertIsNone(c.preferred())
            c.remember('local')
            self.assertEqual(rf.Controller().preferred(),'local')
            c.remember('remote')
            self.assertIsNone(c.preferred())
            c.profile.write_text('{}')
            self.assertEqual(c.preferred(),'remote')
            c.profile.unlink()
            self.assertIsNone(c.preferred())


class Core(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def exchange(self):
        if self.headers['Authorization']!='Bearer local':return self.send_error(401)
        self.server.calls.append((self.path,self.headers.get('X-Foundry-Active-Only')))
        self.server.agent=self.headers.get('X-Foundry-Agent')
        if self.command=='POST':self.server.last=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.command=='POST' and self.server.last.get('model')=='oversized':
            self.send_response(400);self.end_headers()
            self.wfile.write(b'{"error":{"message":"private prompt: request (85138 tokens) exceeds the available context size (32768 tokens)"}}')
            return
        self.send_response(200)
        if self.path=='/v1/chat/completions':
            self.send_header('Content-Type','text/event-stream');self.end_headers()
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"112"}}]}\n\ndata: [DONE]\n\n')
        else:
            self.end_headers();self.wfile.write(b'{"active":"qwen4-35b","pid":123,"events":["private"],"rows":[{"rate":178}]}')
    do_GET=do_POST=exchange


@unittest.skipUnless(shutil.which('openssl'),'TLS fixture needs openssl')
class Connect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.base=Path(cls.tmp.name);cls.ip='127.0.0.1'
        cls.tls,cls.cert,cls.pin=rf.certificate(cls.base,cls.ip)
        cls.core=ThreadingHTTPServer((cls.ip,0),Core);cls.core.calls=[]
        threading.Thread(target=cls.core.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.core.server_close);cls.addClassCleanup(cls.core.shutdown)

    def setUp(self):
        folder=Path(tempfile.mkdtemp(dir=self.base));self.reg=rf.Registry(folder)
        self.server=rf.Server((self.ip,0),registry=self.reg,tls=self.tls,local_key='local',
            network=ipaddress.ip_network('127.0.0.0/8'),core_port=self.core.server_port)
        self.server.start();self.addCleanup(self.server.close)
        self.port=self.server.server_port
        self.cfg,crt=rf.peer(self.ip,self.port,self.pin,test=True);self.cfg['certificate']=crt

    def request(self,path,key='',obj=None,proxy=None):
        c=http.client.HTTPConnection(*proxy.server_address) if proxy else rf.secure(self.cfg)
        try:
            c.request('GET' if obj is None else 'POST',path,None if obj is None else json.dumps(obj),{'Authorization':'Bearer '+key})
            r=c.getresponse();return r.status,r.read()
        finally:c.close()

    def test_pair_proxy_stream_revoke(self):
        payload={'code':self.reg.issue(),'name':'Laptop'}
        status,raw=self.request('/pair',obj=payload);self.assertEqual(status,200)
        key=json.loads(raw)['token'];self.assertEqual(self.request('/pair',obj=payload)[0],401)
        self.assertEqual(self.request('/monitor','wrong')[0],401)
        self.assertEqual(self.request('/stop',key,{})[0],404)
        self.assertEqual(self.request('/core/v1/downloads',key)[0],404)
        proxy=rf.Server((self.ip,0),config=dict(self.cfg,token=key),local_key='client');proxy.start();self.addCleanup(proxy.close)
        self.assertEqual(self.request('/monitor',proxy=proxy)[0],401)
        d=json.loads(self.request('/monitor','client',proxy=proxy)[1]);self.assertFalse(d['remote_switch']);self.assertNotIn('pid',d)
        self.assertEqual(d['rows'][0]['rate'],178);self.assertIn('remote_board',d);self.assertEqual(d['events'],[])
        load={'model':'qwen4-35b','window':32,'extra':True}
        self.assertEqual(self.request('/load',key,load)[0],403)
        ident=self.reg.status()['devices'][0]['id'];self.reg.change(ident,True)
        self.assertEqual(self.request('/load','client',load,proxy)[0],200)
        self.assertEqual(self.core.last,dict(model='qwen4-35b',window=32))
        status,body=self.request('/v1/chat/completions','client',{'model':'qwen4-35b'},proxy)
        self.assertEqual(status,200);self.assertIn(b'[DONE]',body);self.assertIn(b'112',body)
        self.assertEqual(self.core.calls[-1][1],'1');self.reg.change(ident)
        self.assertIsNone(self.core.agent)
        self.assertEqual(self.request('/monitor','client',proxy=proxy)[0],401)

    def test_expired_and_locked(self):
        code=self.reg.issue();self.reg.expires=0
        with self.assertRaises(PermissionError):self.reg.enroll('x',code)
        code=self.reg.issue()
        for _ in range(5):
            with self.assertRaises(PermissionError):self.reg.enroll('x','wrong')
        with self.assertRaises(PermissionError):self.reg.enroll('x',code)

    def test_pin(self):
        with self.assertRaises(ValueError):rf.peer(self.ip,self.port,'0'*64,test=True)
        with self.assertRaises(ValueError):rf.secure(dict(self.cfg,fingerprint='0'*64))
        for ip in ('8.8.8.8','0.0.0.0','127.0.0.1','169.254.1.2'):
            with self.assertRaises(ValueError):rf.address(ip,11442)

    def test_agents(self):
        key=self.reg.enroll('test',agent=True);self.assertEqual(self.request('/v1/models',key)[0],200)
        status,body=self.request('/v1/chat/completions',key,{'model':'oversized'})
        self.assertEqual(status,400)
        self.assertEqual(self.core.agent,'1')
        self.assertEqual(json.loads(body)['error']['code'],'context_length_exceeded')
        self.assertIn(b'85,138',body);self.assertNotIn(b'private prompt',body)
        self.assertEqual(self.request('/monitor',key)[0],403)
        self.assertEqual(self.request('/load',key,{'model':'x'})[0],403)

    def test_qr(self):
        with patch.object(rf,'STATE',self.base):ctrl=rf.Controller()
        ctrl.reg=self.reg;ctrl.info=dict(ip='192.168.10.9',port=11442,fingerprint=self.pin);ctrl.store=self.base
        item=ctrl.issue();parsed=ctrl.parse(item['uri']);self.assertEqual(parsed['code'],item['code'])
        if not item['png']:self.skipTest('QR encoder unavailable')
        try:self.assertEqual(rf.qr_read(item['png']),item['uri'])
        except (OSError,ImportError):self.skipTest('QR decoder unavailable')

    def test_queue(self):
        order=[];q=rf.Queue()
        def worker(i):
            with q.turn(i):order.append(i)
        with q.turn('a'):
            t=threading.Thread(target=worker,args=('b',));t.start()
            with q.cv:q.cv.wait_for(lambda:len(q.items)==2,1)
            self.assertFalse(order)
        t.join(2);self.assertEqual(order,['b']);self.assertFalse(q.items)
