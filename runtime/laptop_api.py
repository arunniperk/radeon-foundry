"""Single-model TLS relay for the workstation's private LAN."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Network, IPv4Address
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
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
            if self.path not in ('/v1/chat/completions','/v1/completions'):
                size=self.headers.get('Content-Length','')
                if not self.headers.get('Transfer-Encoding') and size.isascii() and size.isdigit() and len(size)<=4 and int(size)<=4096:
                    self.rfile.read(int(size))
                return self.send_error(404)
            if self.headers.get('Transfer-Encoding'):return self.send_error(400)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=16777216:return self.send_error(413)
                data=self.rfile.read(size)
                msg=json.loads(data)
                if not isinstance(msg,dict) or not isinstance(msg.get('model'),str):return self.send_error(400)
            except (ValueError,RecursionError):return self.send_error(400)
        if not SLOT.acquire(False):return self.send_error(429)
        conn=HTTPConnection('127.0.0.1',self.server.upstream,timeout=600)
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
    def verify_request(self,request,address):return IPv4Address(address[0]) in self.allowed
    def finish_request(self,request,address):
        request.settimeout(12)
        try:
            with self.tls.wrap_socket(request,server_side=True) as sock:
                sock.settimeout(30)
                super().finish_request(sock,address)
        except OSError:pass

def check_private(path, directory=False):
    info=path.lstat()
    valid=stat.S_ISDIR(info.st_mode) if directory else (
        stat.S_ISREG(info.st_mode) and info.st_nlink==1)
    if not valid or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f'Require private staging path: {path}')


def make_server():
    mode=os.environ.get('RF_CORE_STAGE','0')
    if mode=='1':
        core=ROOT.parent/'rf-core'
        root=core/'laptop'
        service=core/'service'
        if core.is_symlink():raise SystemExit('Invalid staging root')
        for directory in (root,service):check_private(directory, directory=True)
        for path in (root/'desktop.crt',root/'desktop.key',root/'agent.key',service/'key'):
            check_private(path)
        key=(root/'agent.key').read_text('ascii').rstrip('\n')
        local=(service/'key').read_text('ascii').rstrip('\n')
        if not all(re.fullmatch(r'[A-Za-z0-9_-]{40,128}',token) for token in (key,local)) or key==local:
            raise SystemExit('Require distinct valid staging tokens')
        address=('127.0.0.1',11441)
        allowed=IPv4Network('127.0.0.1/32')
        upstream=11440
    elif mode=='0':
        root=ROOT
        key=(root/'agent.key').read_text().strip()
        if len(key)<40:raise SystemExit('Missing laptop key')
        local=(root.parent/'rf-launcher/key').read_text().strip()
        address=(HOST,11439)
        allowed=LAN
        upstream=11438
    else:
        raise SystemExit('RF_CORE_STAGE must be 0 or 1')
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(root/'desktop.crt',root/'desktop.key')
    server=Server(address,Agent)
    server.auth=('Bearer '+key).encode()
    server.local='Bearer '+local
    server.tls=tls
    server.allowed=allowed
    server.upstream=upstream
    return server


if __name__=='__main__':
    with make_server() as server:
        server.serve_forever()
