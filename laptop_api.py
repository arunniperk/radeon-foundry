"""Single-model TLS relay for the workstation's private LAN."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Network, IPv4Address
import json
from pathlib import Path
import secrets
import ssl
import threading

ROOT=Path.home()/'.local/share/rf-laptop'
LAN=IPv4Network('192.168.10.0/24')
HOST='192.168.10.9'
SLOT=threading.Lock()

class Agent(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def exchange(self):
        if not secrets.compare_digest(self.headers.get('Authorization','').encode(),self.server.auth):
            return self.send_error(401)
        if self.command=='GET':
            if self.path!='/v1/models':return self.send_error(404)
            data=None
        else:
            if self.path not in ('/v1/chat/completions','/v1/completions'):return self.send_error(404)
            if self.headers.get('Transfer-Encoding'):return self.send_error(400)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=16777216:return self.send_error(413)
                data=self.rfile.read(size)
                msg=json.loads(data)
                if not isinstance(msg,dict) or not isinstance(msg.get('model'),str):return self.send_error(400)
            except (ValueError,RecursionError):return self.send_error(400)
        if not SLOT.acquire(False):return self.send_error(429)
        conn=HTTPConnection('127.0.0.1',11438,timeout=600)
        sent=False
        try:
            conn.request(self.command,self.path,data,{'Authorization':self.server.local,
                         'X-Foundry-Active-Only':'1','Content-Type':'application/json'})
            response=conn.getresponse()
            if response.status>=500:return self.send_error(503,'Desktop inference unavailable')
            self.send_response(response.status)
            self.send_header('Content-Type',response.getheader('Content-Type','application/json'))
            self.send_header('Cache-Control','no-store')
            self.send_header('Connection','close');self.end_headers();sent=True
            while block:=response.read1(65536):self.wfile.write(block)
        except (HTTPException,OSError):
            if not sent:self.send_error(502)
        finally:
            conn.close();SLOT.release()

    do_GET=do_POST=exchange

class Server(ThreadingHTTPServer):
    def verify_request(self,request,address):return IPv4Address(address[0]) in LAN
    def finish_request(self,request,address):
        request.settimeout(12)
        try:
            with self.tls.wrap_socket(request,server_side=True) as sock:
                sock.settimeout(30)
                super().finish_request(sock,address)
        except OSError:pass

if __name__=='__main__':
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(ROOT/'desktop.crt',ROOT/'desktop.key')
    key=(ROOT/'agent.key').read_text().strip()
    if len(key)<40:raise SystemExit('Missing laptop key')
    with Server((HOST,11439),Agent) as server:
        server.auth=('Bearer '+key).encode()
        server.local='Bearer '+(ROOT.parent/'rf-launcher/key').read_text().strip()
        server.tls=tls
        server.serve_forever()
