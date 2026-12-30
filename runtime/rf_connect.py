"""RF Connect: private LAN TLS server and laptop loopback transport."""
import contextlib
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

BASE = Path(__file__).resolve().parent.parent
STATE = Path.home()/'.local/share/rf-core'
PRIVATE = [ipaddress.ip_network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]
GETS = {'/v1/models','/monitor','/status','/core/v1/status'}
POSTS = {'/load','/v1/chat/completions','/v1/completions'}

def public_error(status, raw):
    # Never forward a backend's free-form text: it can contain prompt fragments.
    message = {400:'Invalid request. Check the model context and request parameters.',
               401:'Check your RF Connect credentials.',
               403:'This device does not have permission for that action.',
               409:'Load the selected model on the desktop and retry when idle.',
               429:'Server queue full. Try again later.',
               503:'Model unavailable. Check desktop memory and model status.'}.get(status,'Request refused by RF Connect')
    code = 'rf_connect_error'
    if status == 400:
        match = re.search(rb'request \(([0-9]{1,9}) tokens\) exceeds the available context size \(([0-9]{1,9}) tokens\)',raw)
        if match or any(s in raw.lower() for s in (b'context_length_exceeded',b'exceed_context_size_error',b'maximum context length')):
            code='context_length_exceeded'
            detail = f'{int(match[1]):,} tokens requested, {int(match[2]):,} available. ' if match else ''
            message='Context length exceeded. '+detail+'Compact the chat or load a larger context on the desktop.'
    return {'error':{'message':message,'type':'invalid_request_error' if status==400 else 'rf_connect_error','code':code}}


def address(ip, port, test=False):
    ip = ipaddress.IPv4Address(ip)
    if not (any(ip in n for n in PRIVATE) or (test and ip.is_loopback)):
        raise ValueError('Use a private LAN IPv4 address')
    if not 1024 <= int(port) <= 65535:
        raise ValueError('Use a port between 1024 and 65535')
    return str(ip), int(port)


def interfaces():
    data = json.loads(subprocess.check_output(['ip','-j','-4','address','show','up']))
    return {x['local']:ipaddress.ip_network(f"{x['local']}/{x['prefixlen']}",strict=False)
            for iface in data for x in iface['addr_info']
            if any(ipaddress.ip_address(x['local']) in n for n in PRIVATE)}


def private(p):
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    if p.is_symlink() or p.stat().st_uid != os.getuid() or p.stat().st_mode & 0o077:
        raise ValueError('RF Connect needs an owner-only state directory')
    return p


def save(p, data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data.encode())
    os.replace(f.name,p)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def certificate(folder,ip):
    prefix = folder/ip
    crt,key = Path(str(prefix)+'.crt'),Path(str(prefix)+'.key')
    if not (crt.is_file() and key.is_file()):
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','365',
                '-subj','/CN=RF Connect','-addext','subjectAltName=IP:'+ip,
                '-keyout',tmp+'/key','-out',tmp+'/crt'],check=True,stderr=subprocess.PIPE)
            os.replace(tmp+'/key',key); os.replace(tmp+'/crt',crt)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(crt,key)
    return tls,crt,digest(ssl.PEM_cert_to_DER_cert(crt.read_text()))


def peer(ip,port,pin=None,*,test=False):
    ip,port=address(ip,port,test)
    # First contact retrieves only the public certificate. No HTTP data is sent.
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname=False;ctx.verify_mode=ssl.CERT_NONE
    with socket.create_connection((ip,port),timeout=5) as sock:
        with ctx.wrap_socket(sock,server_hostname=ip) as s:
            der=s.getpeercert(binary_form=True)
    fingerprint=digest(der)
    if pin is not None and not secrets.compare_digest(fingerprint,pin):
        raise ValueError('Server identity changed. Compare fingerprints and pair again.')
    return dict(name='RF Connect',ip=ip,port=port,fingerprint=fingerprint),ssl.DER_cert_to_PEM_cert(der)


def secure(config):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=config['certificate'])
    conn=http.client.HTTPSConnection(config['ip'],config['port'],context=ctx,timeout=6)
    conn.connect()
    if not secrets.compare_digest(digest(conn.sock.getpeercert(binary_form=True)),config['fingerprint']):
        conn.close();raise ValueError('Server certificate changed')
    conn.sock.settimeout(600)
    return conn


def sensors():
    board=Path('/sys/bus/pci/devices/0000:0d:00.0')
    hw=next((board/'hwmon').glob('hwmon*'),board)
    def read(path,scale=1):
        try:return round(int(path.read_text())/scale,1)
        except (OSError,ValueError):return None
    return dict(vram_mib=read(board/'mem_info_vram_used',2**20),total_mib=read(board/'mem_info_vram_total',2**20),
        temp_c=read(hw/'temp1_input',1000),watts=read(hw/'power1_average',1e6),util_pct=read(board/'gpu_busy_percent'))


class Queue:
    def __init__(self):
        self.cv=threading.Condition();self.items=[]

    @contextlib.contextmanager
    def turn(self,device):
        ticket=(device,object())
        with self.cv:
            if len(self.items)>=8 or sum(i[0]==device for i in self.items)>=2:
                raise BlockingIOError()
            self.items.append(ticket)
        try:
            with self.cv:
                if not self.cv.wait_for(lambda:self.items[0]==ticket,timeout=60):raise BlockingIOError()
            yield
        finally:
            with self.cv:
                self.items.remove(ticket);self.cv.notify_all()


class Registry:
    def __init__(self,folder):
        self.file=folder/'devices.json';self.lock=threading.RLock()
        self.devices=json.loads(self.file.read_text()) if self.file.exists() else {}
        self.code=None;self.last={};self.queue=Queue()

    def issue(self):
        with self.lock:
            self.code=f'{secrets.randbelow(10**8):08d}';self.expires=time.monotonic()+120;self.tries=5
            return self.code

    def enroll(self,name,code=None,agent=False):
        with self.lock:
            if not agent:
                if not self.code or time.monotonic()>=self.expires or self.tries<=0:raise PermissionError()
                self.tries-=1
                if not isinstance(code,str) or not secrets.compare_digest(self.code.encode(),code.encode()):raise PermissionError()
                self.code=None
            name=re.sub('[^a-zA-Z0-9 ._-]','',str(name))[:48].strip() or 'Laptop'
            key=secrets.token_hex(32);ident=secrets.token_hex(6)
            self.devices[ident]=dict(name=name,hash=digest(key.encode()),switch=False,agent=agent)
            save(self.file,json.dumps(self.devices));return key

    def auth(self,token):
        hashed=digest(token.encode())
        with self.lock:
            for ident,row in self.devices.items():
                if secrets.compare_digest(row['hash'],hashed):
                    self.last[ident]=int(time.time());return ident,row.copy()
        raise PermissionError()

    def change(self,ident,allow=None):
        with self.lock:
            if allow is None:self.devices.pop(ident,None)
            elif not self.devices[ident]['agent']:self.devices[ident]['switch']=bool(allow)
            save(self.file,json.dumps(self.devices))

    def status(self):
        with self.lock:
            return dict(devices=[dict(id=k,name=v['name'],switch=v['switch'],last=self.last.get(k,0),agent=v['agent'])
                for k,v in self.devices.items()],queue=max(0,len(self.queue.items)-1),
                pairing=bool(self.code and self.tries>0 and time.monotonic()<self.expires))


class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,addr,*,config=None,registry=None,tls=None,network=None,local_key,core_port=11440):
        self.config=config;self.reg=registry;self.tls=tls;self.network=network;self.local_key=local_key
        self.core_port=core_port;self.closed=False
        super().__init__(addr,Handler)

    def verify_request(self,request,client):
        ip=ipaddress.ip_address(client[0])
        return ip.is_loopback if self.network is None else ip in self.network and (ip.is_loopback or any(ip in n for n in PRIVATE))

    def finish_request(self,request,client):
        request.settimeout(10)
        try:
            if self.tls:
                with self.tls.wrap_socket(request,server_side=True) as s:super().finish_request(s,client)
            else:super().finish_request(request,client)
        except OSError:pass

    def start(self):
        threading.Thread(target=self.serve_forever,daemon=True).start()

    def close(self):
        self.closed=True;self.shutdown();self.server_close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def reply(self,status,obj):
        raw=json.dumps(obj).encode()
        self.send_response(status);self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)

    def do_GET(self):self.process()
    def do_POST(self):self.process()

    def process(self):
        self.sent=False
        try:self.route()
        except PermissionError:code=401
        except BlockingIOError:code=429
        except (ValueError,TypeError,RecursionError):code=400
        except (OSError,http.client.HTTPException):code=502
        else:return
        if not self.sent:self.reply(code,{'error':'RF Connect request unavailable'})

    def route(self):
        srv=self.server;path=self.path;post=self.command=='POST';body=None
        pairing=post and path=='/pair' and srv.reg is not None
        if post:
            size=int(self.headers.get('Content-Length','0'))
            if self.headers.get('Transfer-Encoding') or not 0<size<=(1024 if pairing else 16777216):return self.reply(413,{})
            raw=self.rfile.read(size)
        if path not in (POSTS if post else GETS) and not pairing:return self.reply(404,{})
        token=self.headers.get('Authorization','')
        if not pairing:
            if not token.startswith('Bearer '):raise PermissionError()
            token=token[7:]
            if srv.reg:
                ident,device=srv.reg.auth(token)
                if device['agent'] and not path.startswith('/v1/'):return self.reply(403,{})
            elif not secrets.compare_digest(token.encode(),srv.local_key.encode()):raise PermissionError()
        if post:
            msg=json.loads(raw)
            if not isinstance(msg,dict):raise ValueError()
            if pairing:return self.reply(200,dict(token=srv.reg.enroll(msg.get('name',''),msg.get('code'))))
            if not isinstance(msg.get('model'),str):raise ValueError()
            if path.startswith('/v1/'):
                # The LAN API permits text, including tool-call transcripts, only.
                for m in msg.get('messages',[]):
                    if not isinstance(m,dict):raise ValueError()
                    text=m.get('content')
                    if isinstance(text,list):
                        if any(not isinstance(v,dict) or v.get('type')!='text' or not isinstance(v.get('text'),str) for v in text):raise ValueError()
                        m['content']=''.join(v['text'] for v in text)
                    elif text is not None and not isinstance(text,str):raise ValueError()
                if 'prompt' in msg and not isinstance(msg['prompt'],str):raise ValueError()
                allowed='model messages prompt stream stream_options max_tokens max_completion_tokens temperature top_p top_k seed stop tools tool_choice parallel_tool_calls frequency_penalty presence_penalty response_format reasoning_effort'.split()
                msg={k:msg[k] for k in allowed if k in msg}
            body=json.dumps(msg).encode()
        if srv.config:
            with contextlib.closing(secure(srv.config)) as conn:
                return self.forward(conn,body,srv.config['token'])
        with srv.reg.queue.turn(ident) if post else contextlib.nullcontext():
            _,device=srv.reg.auth(token)
            if srv.closed:raise PermissionError()
            if path=='/load':
                if not device['switch']:return self.reply(403,{})
                if type(msg.get('window'))!=int or msg['window'] not in (32,64,128,256):raise ValueError()
                body=json.dumps(dict(model=msg['model'],window=msg['window'])).encode()
            with contextlib.closing(http.client.HTTPConnection('127.0.0.1',srv.core_port,timeout=600)) as conn:
                self.forward(conn,body,srv.local_key,device,token)

    def forward(self,conn,body,key,device=None,token=None):
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}
        if device and self.path.startswith('/v1/'):headers['X-Foundry-Active-Only']='1'
        if device and device.get('agent'):headers['X-Foundry-Agent']='1'
        conn.request(self.command,self.path,body,headers);r=conn.getresponse()
        if r.status>=400:return self.reply(r.status,public_error(r.status,r.read(8192) if r.status==400 else b''))
        if device and self.path in ('/monitor','/core/v1/status','/status'):
            data=json.load(r)
            result={k:data[k] for k in ('version','active','contexts','window','route','policy','profile','usage','headroom','count','waiting','uptime','coding_limits') if k in data}
            result['reason']='';result['events']=[]
            if self.path=='/monitor':
                result.update(remote_switch=device['switch'],remote_queue=max(0,len(self.server.reg.queue.items)-1),remote_board=sensors())
                def metrics(row):
                    return {k:row[k] for k in ('model','clock','state','chunks','elapsed','ttft','output','prompt','rate','avg','wall','chunks_s','prefill') if k in row}
                result['current']=metrics(data.get('current',{}))
                result['rows']=[metrics(row) for row in data.get('rows',[])[:10]]
            return self.reply(200,result)
        self.sent=True;self.send_response(r.status)
        self.send_header('Content-Type',r.getheader('Content-Type','application/json'))
        self.send_header('Cache-Control','no-store');self.send_header('Connection','close');self.end_headers()
        while block:=r.read1(65536):
            if self.server.closed:return
            if device:self.server.reg.auth(token)
            self.wfile.write(block)


def qr_read(path):
    import ctypes as c
    from PIL import Image
    with Image.open(path,formats=['PNG','JPEG']) as im:
        if im.width*im.height>16000000:raise ValueError('Choose a smaller QR image')
        pixels=im.convert('L').tobytes();w,h=im.size
    z=c.CDLL('libzbar.so.0');P=c.c_void_p;I=c.c_uint
    def fn(name,result,*args):
        f=getattr(z,'zbar_'+name);f.restype=result;f.argtypes=args;return f
    scanner=fn('image_scanner_create',P)();image=fn('image_create',P)()
    if not scanner or not image:raise MemoryError()
    try:
        fn('image_set_format',None,P,c.c_ulong)(image,int.from_bytes(b'Y800','little'))
        fn('image_set_size',None,P,I,I)(image,w,h)
        fn('image_set_data',None,P,c.c_char_p,c.c_ulong,P)(image,pixels,len(pixels),None)
        if fn('scan_image',c.c_int,P,P)(scanner,image)==1:
            s=fn('image_first_symbol',P,P)(image)
            if s:return fn('symbol_get_data',c.c_char_p,P)(s).decode('ascii')
        raise ValueError('Select a clear image containing a single RF Connect QR code')
    finally:
        fn('image_destroy',None,P)(image);fn('image_scanner_destroy',None,P)(scanner)


class Controller:
    def __init__(self,client_only=False):
        self.client_only=client_only;self.server=None;self.ad=None;self.guard=threading.RLock()
        self.folder=private(STATE/'remote');self.profile=self.folder/'connection.json'
        self.binary=os.getenv('RF_CONTROL_BINARY',str(BASE/'control-center/target/debug/radeon-control-center'))

    def addresses(self):return list(interfaces())
    def preferred(self):
        try: mode=(STATE/'startup-mode').read_text().strip()
        except OSError:return None
        if mode=='local' and not self.client_only:return mode
        if mode=='remote' and self.profile.is_file():return mode
        return None

    def remember(self,mode):
        if mode in ('local','remote') and not self.client_only:
            save(STATE/'startup-mode',mode)

    def local(self,mode='rust2'):
        if self.client_only or mode not in ('rust2','rust','lab'):raise PermissionError()
        start=os.getenv('RF_APP_START',str(BASE/'core05.sh'))
        env={k:v for k,v in os.environ.items() if not k.startswith('RF_REMOTE')}
        self.workspace=subprocess.Popen(['bash',start,mode],env=env)

    def start(self,ip,port):
        import rf_discovery
        with self.guard:
            if self.client_only or self.server:raise ValueError('Server unavailable or already active')
            ip,port=address(ip,port);network=interfaces().get(ip)
            if not network:raise ValueError('Choose a local LAN address')
            subprocess.run(['bash',BASE/'core05.sh','init'],check=True)
            self.store=private(STATE/'lan')
            lock=(self.store/'server.lock').open('a')
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close();raise ValueError('LAN Access is already running in another window.')
            self.reg=Registry(self.store)
            tls,self.crt,pin=certificate(self.store,ip)
            key=(STATE/'service/key').read_text().strip()
            self.info=dict(name=socket.gethostname().split('.')[0],ip=ip,port=port,fingerprint=pin)
            self.server=Server((ip,port),registry=self.reg,tls=tls,network=network,local_key=key)
            self.server.start()
            self.server_lock=lock
            try:self.ad=rf_discovery.advertise(self.info['name'],ip,port,pin)
            except OSError:self.ad=None
            return self.info

    def stop(self):
        with self.guard:
            if self.server:self.server.close();self.server=None
            if self.ad:self.ad.close();self.ad=None
            if getattr(self,'server_lock',None):
                (self.store/'pair.png').unlink(missing_ok=True)
                self.server_lock.close();self.server_lock=None

    def status(self):return self.reg.status() if self.server else dict(devices=[],queue=0)
    def grant(self,ident,allow):self.reg.change(ident,allow)
    def revoke(self,ident):self.reg.change(ident)

    def issue(self):
        code=self.reg.issue();info=self.info
        uri=f"rfconnect://{info['ip']}:{info['port']}?pin={info['fingerprint']}&code={code}"
        png=self.store/'pair.png'
        try:
            import qrcode
            qrcode.make(uri).save(str(png))
        except ImportError:png=None
        return dict(uri=uri,code=code,png=str(png) if png else None,expires=int(time.time())+120)

    def export(self,folder):
        if not self.server:raise ValueError('Start server first')
        p=Path(tempfile.mkdtemp(prefix='rf-agent-',dir=folder))
        url=f"https://{self.info['ip']}:{self.info['port']}/v1"
        save(p/'desktop.crt',self.crt.read_text());save(p/'base-url.txt',url)
        save(p/'agent.key',self.reg.enroll(p.name,agent=True))
        return f'{url} — {p.name}: trust desktop.crt, use agent.key as the API key. Transfer privately.'

    def discover(self):
        import rf_discovery
        return rf_discovery.discover()
    def identify(self,ip,port):return peer(ip,port)[0]
    def scan(self,path):return qr_read(path)
    def parse(self,uri):
        u=urlsplit(uri.strip());q=parse_qs(u.query)
        if u.scheme!='rfconnect' or not u.hostname or not u.port or u.username or u.path or u.fragment:raise ValueError('Invalid pairing link')
        ip,port=address(u.hostname,u.port)
        pin=q.get('pin',[''])[0];code=q.get('code',[''])[0]
        if not re.fullmatch('[0-9a-f]{64}',pin) or not re.fullmatch('[0-9]{8}',code):raise ValueError('Invalid pairing link')
        return dict(name='RF Connect',ip=ip,port=port,fingerprint=pin,code=code)

    def pair(self,ip,port,fingerprint,code,name):
        config,cert=peer(ip,port,fingerprint);config.update(certificate=cert)
        with contextlib.closing(secure(config)) as conn:
            conn.request('POST','/pair',json.dumps(dict(name=name,code=code)),{'Content-Type':'application/json'})
            r=conn.getresponse()
            if r.status!=200:raise ValueError('Pairing rejected. Check the code or generate a new one.')
            config['token']=json.load(r)['token']
        save(self.profile,json.dumps(config))

    def saved(self):
        if not self.profile.exists():return None
        data=json.loads(self.profile.read_text())
        return {k:data[k] for k in ('name','ip','port','fingerprint')}
    def forget(self):self.profile.unlink(missing_ok=True)

    def check(self):
        config=json.loads(self.profile.read_text())
        address(config['ip'],config['port'])
        with contextlib.closing(secure(config)) as conn:
            conn.sock.settimeout(8)
            conn.request('GET','/monitor',headers={'Authorization':'Bearer '+config['token']})
            response=conn.getresponse()
            if response.status==401:raise ValueError('Device access expired or revoked. Pair again.')
            if response.status!=200:raise ValueError('Server reached. RF Core is unavailable.')
            data=json.load(response)
        board=data.get('remote_board') or {}
        line=['Identity verified',data.get('active') or 'No model loaded']
        used,total=board.get('vram_mib'),board.get('total_mib')
        if used is not None and total is not None:line.append(f'{max(0,total-used)/1024:.2f} GiB VRAM free')
        line.append('Switching allowed' if data.get('remote_switch') else 'Desktop controls models')
        return '  ·  '.join(line)

    def remote(self):
        if not self.profile.exists():raise ValueError('Pair this device first')
        self.workspace=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--relay'])

    def relay(self):
        config=json.loads(self.profile.read_text());address(config['ip'],config['port'])
        key=self.folder/'key'
        if not key.exists():
            try:
                with key.open('x') as f:f.write(secrets.token_hex(32))
            except FileExistsError:pass
        server=Server(('127.0.0.1',0),config=config,local_key=key.read_text().strip());server.start()
        env=dict(os.environ,RF_CORE_STAGE='1',RF_REMOTE='1',RF_REMOTE_HOST=config['ip'],RF_REMOTE_PORT=str(server.server_port))
        try:subprocess.run([self.binary,'--v2'],env=env,check=True)
        finally:server.close()


if __name__=='__main__':
    os.umask(0o077)
    controller=Controller('--client' in sys.argv)
    automatic=not any(arg in sys.argv for arg in ('--settings','--choose','--client','--relay')) and not any(os.getenv(k) for k in ('RF_PREVIEW','RF_CONNECT_PREVIEW','RF_PREVIEW_MODE'))
    if '--relay' in sys.argv or (automatic and controller.preferred()=='remote'):controller.relay()
    elif automatic and controller.preferred()=='local':
        controller.local()
        sys.exit(controller.workspace.wait())
    else:
        import rf_panel
        try:rf_panel.run(controller,client_only=controller.client_only)
        finally:controller.stop()
        if hasattr(controller,'workspace'):sys.exit(controller.workspace.wait())
