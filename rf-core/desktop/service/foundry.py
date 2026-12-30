import os, sys, signal, time, subprocess, json, http.client, socket, threading, fcntl, contextlib
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE=Path(__file__).resolve().parent
BASE=Path(os.getenv('RF_ROOT',Path.home()/'RadeonFoundry')).expanduser().resolve()
STATE=Path(os.getenv('RF_STATE_DIR',Path.home()/'.local/share/rf-core/service')).expanduser().resolve()
B=BASE/'build'
DEV=B/'rf-v03'
FINAL=B/'rf-final-validation'
ROOT=B/'rf-proof'
RUNTIME=B/'rf-core-runtime'
sys.path[:0]=[str(HERE),str(HERE.parents[2]/'runtime')]
sys.path.insert(0,str(HERE.parent))
from gpu_devices import primary,hip_id
import qwen4_local,inkling_local,desktop_policy
import cascade
from runtime115 import Guard,read_sample
if os.getenv('RF_AUTO_RESOURCES','1')=='1':
    import auto_resources
else:auto_resources=None
from telemetry import Meter,Stream,PoolBusy
from routing05 import select_plan
import downloads05
import profiles05
import gemma_bridge05 as bridge
import speed200
setup_lock=threading.Lock()
installer=None
def downloads():
    global installer
    with setup_lock:
        if installer is None:
            from upstream05 import Updates
            installer=downloads05.create(BASE,STATE,MODELS)
            installer.apply_profile=apply_profile
            installer.updates=Updates(STATE,installer.catalog)
            if os.getenv('RF_UPDATE_CHECKS','1')=='1':installer.updates.start()
        return installer
meter=Meter()

KEY=(STATE/'key').read_text().strip()
if not KEY:raise RuntimeError('Empty service key')
PORT=11440
UI='http://127.0.0.1:3000/'
MODELS={
 'qwen4-35b':('Qwen4 35B A3B','qwen4',262144,'STQ · NVFP4 · DFlash2'),
 'inkling-2-mini':('Inkling 2 Mini','inkling',262144,'IQ3 · rotated KV · DSpark-6'),
 'gemma4-26b':('Gemma 4 26B A4B','gemma',262144,'QAT · Q8 KV · HIP'),
 cascade.ID:(cascade.NAME,'cascade',32768,'IQ4_XS · Q8 KV · HIP'),
 'qwen38-122b':('Qwen3.8 Flash Next 122B','qwen38',262144,'IQ2_XS · MTP'),
 'muse-glimmer-30b':('Muse Glimmer 1.5 30B','glimmer',261888,'EXL3 · Q4 KV · DFlash2-15'),
 'mistral5-nano-95b':('Mistral 5 Nano 95B','compact',261888,'EXL3 · Q4 KV')}

LABELS=json.loads((STATE/'rf-variants.json').read_text()) if (STATE/'rf-variants.json').is_file() else {}
PREFS=STATE/'windows.json'
def windows(key):return (32,64,128,256)
capacity=desktop_policy.capacity
CALIBRATION=DEV/'desktop-rx9070xt.json'
TABLE=json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else {}
def change(key,k):
    if type(k)!=int or k not in windows(key):raise ValueError('Unsupported context')
    name,m,_,desc=MODELS[key]
    MODELS[key]=(name,m,capacity(m,k),desc)
if PREFS.is_file():
    for key,k in json.loads(PREFS.read_text()).items():
        if key in MODELS and k in windows(key):change(key,k)

def preference(key):
    return profiles05.read(STATE).get(key,'speed' if speed200.selected(STATE,key,32,1) else '')

def apply_profile(key,profile):
    if not pool.lock.acquire(False):raise RuntimeError('Wait for the active request to finish')
    try:
        if pool.key==key:raise RuntimeError('Unload this model first')
        before=MODELS[key]
        try:
            change(key,256 if profile=='long' else 32)
            tmp=PREFS.with_suffix('.tmp')
            tmp.write_text(json.dumps({k:round(v[2]/1024) for k,v in MODELS.items()}))
            profiles05.save(STATE,key,profile)
            tmp.replace(PREFS)
        except Exception:
            MODELS[key]=before
            raise
    finally:pool.lock.release()

def fast_worker(key):
    return key==bridge.KEY and MODELS[key][2]==32768 and (preference(key)=='speed' or
           (not preference(key) and os.getenv('RF_GEMMA_FAST')=='1'))

def baseline(key,used):
    m=MODELS[key][1]
    ctx=str(MODELS[key][2])
    prepared=(RUNTIME/'run.sh').is_file()
    cwd=RUNTIME if prepared or not (ROOT/'run.sh').is_file() else ROOT
    args=['./run.sh',m]
    opts={}
    port=8081
    if m=='qwen4':
        cwd=RUNTIME if prepared or not (FINAL/'run.sh').is_file() else FINAL
        opts=qwen4_local.settings(cwd==RUNTIME or not qwen4_local.PROFILE.exists(),{})
        opts.update(STQ_CTX=ctx,STQ_RESERVE='2304' if used<1500 else '3072',WIDTH='6',STQ_KV='nvfp4',STQ_PLE='direct')
    elif m=='inkling':
        cwd=RUNTIME if prepared or not (FINAL/'ie-bench.py').is_file() else FINAL
        port=8097
        opts=inkling_local.settings({})
        args=['tools/native-python/bin/python','-B','ie-bench.py','--serve',f'{int(ctx)//1024}:6:p0.7:lean'+(':rot' if ctx=='32768' else '')]
    elif m=='gemma':
        opts=dict(GEMMA_ENGINE='boosts',GEMMA_MTP='0',GEMMA_CTX=ctx,GEMMA_KV='q8_0',UBATCH='128',GEMMA_RESERVE='2304' if used<1450 else '3072')
    elif m=='qwen38':
        args=['tools/native-python/bin/python','qwen38.py',str(int(ctx)//1024),'3']
        opts=dict(QWEN38_PMIN='0.5',QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096',QWEN38_RESERVE='2304')
    elif m=='compact':
        port=8096
        opts=dict(COMPACT_ENGINE='exl3',RF_EXL_MOUNT=str(BASE.parent/'Models/Mistral-5-Nano-95B/EXL3'),RF_ROOT=str(BASE),COMPACT_EXL_SPEC='256:0:1024:stock:q4')
    elif m=='glimmer':
        port=8096
        opts=dict(GLIMMER_SPEC='256:15:1024:tuned:q4')
    elif m=='cascade':
        args=cascade.command(ctx,used,BASE.parent/'Models'/cascade.FOLDER)
        opts=dict(LD_LIBRARY_PATH=str(cwd/'build/nemo-hip/bin'))
    else: cwd=DEV
    if port==8096:
        opts['RF_EXL_FULL32']='1'
        flag='COMPACT_EXL_SPEC' if m=='compact' else 'GLIMMER_SPEC'
        opts[flag]=str(round(int(ctx)/1024))+':'+opts[flag].split(':',1)[1]
    return cwd,args,opts,port

def restore_qwen(key,window,idle,plan,tight=False):
    """Use the measured Profile A setup only at its original capacity."""
    if window!=32 or tight or not 0<idle<=(652 if key=='qwen38-122b' else 800):
        return None
    cwd,args,opts,port=plan
    if key=='qwen38-122b':
        args[-1]='4'
        opts.update(QWEN38_PMIN='0.5',QWEN38_CHUNK='4096',QWEN38_CHECKPOINT='4096',QWEN38_RESERVE='1536')
        return 'Profile A · MTP-4 · 4K checkpoints'
    if key=='qwen4-35b':
        path=BASE/'build/rf-final-validation/logs/hot-1798023568420009953/expert.bin'
        if not path.is_file() or path.is_symlink():return None
        try:qwen4_local.verify(path,'574b5998834e8821a5e411b4e0d6bcb10ba8cd279afd92af3a0e68e8e5276a8f')
        except (OSError,ValueError):return None
        opts.update(RF_HOT=str(path),STQ_RESERVE='1536',WIDTH='8',DRAFTER='dflash2',
                    STQ_EVERY='1',STQ_DECAY='0.85',STQ_KV='nvfp4',STQ_PLE='direct')
        return 'Profile A · DFlash2-8 · NVFP4'
    return None

def profile(key,used):
    _,model,ctx,_=MODELS[key]
    return desktop_policy.select(TABLE,model,ctx,used)

def plan(key,used):
    cwd,args,opts,port=baseline(key,used)
    desktop_policy.apply(profile(key,used),MODELS[key][1],args,opts,inkling_local.PROFILES['greedy'])
    args.extend(desktop_policy.cache_args(MODELS[key][1],(STATE/'enable-bolt-cache').is_file()))
    return cwd,args,opts,port

@contextlib.contextmanager
def connect(port,method,path,data=None,headers=None,timeout=5):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        conn.request(method,path,data,{'Connection':'close',**(headers or {})})
        with conn.getresponse() as response: yield response
    finally: conn.close()

class Pool:
    def __init__(self):
        self.lock=threading.Lock()
        self.key=self.proc=self.fd=None
        self.coding=None
        self.passes=1
        self.gpu=primary()
        if self.gpu.name!='0000:0d:00.0': raise RuntimeError('Unexpected GPU')
        self.hw=next(self.gpu.glob('hwmon/hwmon*'))
        self.used=lambda:int((self.gpu/'mem_info_vram_used').read_text())/1048576
        self.reason=''
        self.ready=None
        self.idle=time.monotonic()

    def status(self):
        # Publish one snapshot so status stays responsive during streaming.
        ready=self.ready
        if ready and ready[0].poll() is None:
            return ready[1].copy()
        return dict(version=1,active=None,route='idle',reason=self.reason,window=0,policy=os.getenv('RF_CORE_POLICY','safe'))

    def stop(self):
        self.ready=None
        if self.key:meter.note('Released  '+self.key)
        if self.proc:
            with contextlib.suppress(ProcessLookupError): os.killpg(self.proc.pid,signal.SIGTERM)
            with contextlib.suppress(subprocess.TimeoutExpired): self.proc.wait(8)
            with contextlib.suppress(ProcessLookupError): os.killpg(self.proc.pid,signal.SIGKILL)
            self.proc.wait()
        if self.proc:
            for pipe in (self.proc.stdin,self.proc.stdout):
                if pipe:pipe.close()
        self.proc=self.key=None
        if self.coding:
            self.coding.cleanup()
            self.coding=None
        self.passes=1
        if self.fd: self.fd.close();self.fd=None

    def watch(self,p):
        guard=Guard()
        self.samples=guard
        while p.poll() is None:
            try:
                qwen4_local.check(self.gpu,self.hw,15850)
                guard.sample(*read_sample(self.gpu,self.hw))
            except Exception as e:
                self.reason=str(e)
                meter.note('Runtime guard stopped the engine')
                with contextlib.suppress(ProcessLookupError): os.killpg(p.pid,signal.SIGKILL)
                return
            time.sleep(.1)

    def start(self,key,*,greedy=None,passes=None,standard=False):
        fast=fast_worker(key) and greedy is not False
        if self.key==key and self.proc.poll() is None:
            if passes is not None and passes!=self.passes:raise PoolBusy('Unload before switching passes')
            if greedy is None or fast==(self.port==0) or (fast and self.fast_unavailable):return
        self.stop()
        self.fast_unavailable=False
        self.reason=''
        self.fd=(B/'rf-gpu.lock').open('a')
        try:
            fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            limit=getattr(auto_resources,'IDLE',{}).get(MODELS[key][1],2100)
            for _ in range(120):
                if self.used()<limit:break
                time.sleep(.25)
            qwen4_local.check(self.gpu,self.hw,2100 if MODELS[key][2]>4096 else 12000)
            idle=self.used()
            if fast:
                worker=bridge.plan(BASE,idle)
                if worker:
                    args,opts=worker
                    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),ROCR_VISIBLE_DEVICES=hip_id(),**opts)
                    with (STATE/'engine.log').open('w') as log:
                        self.proc=subprocess.Popen(args,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,start_new_session=True)
                    proc=self.proc
                    threading.Thread(target=self.watch,args=(proc,),daemon=True).start()
                    import select
                    if not select.select([proc.stdout],[],[],180)[0] or proc.stdout.readline()!=b'READY\n':
                        raise RuntimeError(self.reason or 'Greedy worker startup failed')
                    self.passes=passes or 1
                    self.key=self.alias=key;self.port=0;self.selected=bridge.ROUTE
                    self.ready=(proc,dict(version=1,active=key,route=self.selected,reason='32K greedy text',window=32,policy='opt-in'))
                    meter.note('Ready  '+self.selected)
                    return
                self.fast_unavailable=True
            if auto_resources:
                _,model,ctx,_=MODELS[key]
                decision=auto_resources.choose(model,ctx,auto_resources.snapshot(),TABLE)
                if (model=='inkling' and ctx==32768 and idle<=800 and
                    os.getenv('RF_CORE_WORKLOAD')=='greedy-speed' and os.getenv('RF_CORE_POLICY')=='auto'
                    and not decision.get('budget',{}).get('tight',True)):
                    decision.update(variant='greedy',label='DSpark-6 greedy')
                cwd,args,opts,port=baseline(key,idle)
                auto_resources.apply(decision,model,args,opts,inkling_local.PROFILES['greedy'])
                args.extend(desktop_policy.cache_args(model,(STATE/'enable-bolt-cache').is_file()))
                self.selected=decision['label']
                baseline_plan=cwd,args,opts,port
            else:
                baseline_plan=plan(key,idle)
                self.selected=profile(key,idle)
            window_k=round(MODELS[key][2]/1024)
            policy=os.getenv('RF_CORE_POLICY','safe')
            pref=preference(key) if not standard else 'standard'
            tight=bool(auto_resources and decision.get('budget',{}).get('tight',True))
            if pref and (pref!='speed' or window_k!=32):
                chosen,route,reason=baseline_plan,'desktop',profiles05.TITLES[pref]
            elif pref=='speed' and key==cascade.ID and not tight:
                from valinor05 import cascade_plan
                try:chosen,route,reason=cascade_plan(key,window_k,idle,baseline_plan),'valinor','Capped assistant'
                except (OSError,ValueError):chosen,route,reason=baseline_plan,'desktop','Assistant unavailable · Standard'
            else:chosen,route,reason=select_plan(key,window_k,idle,baseline_plan)
            restored=None if pref in ('quality','long') else restore_qwen(key,window_k,idle,chosen,tight)
            if restored:self.selected=reason=restored
            if route=='desktop' and profiles05.adjust(key,pref,window_k,idle,chosen,tight):
                self.selected=reason=profiles05.TITLES[pref]
            if route!='desktop':self.selected=downloads05.display(route)
            if pref=='speed' and speed200.enabled(STATE,key,window_k,passes,idle):
                try:
                    self.coding,chosen=speed200.plan(BASE,STATE,key)
                except (OSError,ValueError,RuntimeError):
                    reason='Coding files unavailable · using standard profile'
                    meter.note('Local coding preset unavailable; using standard configuration')
                else:
                    self.selected=route='RF HIP Direct' if key=='qwen4-35b' else 'RF HIP Rapid'
                    reason='32K direct coding · text' if key=='qwen4-35b' else '32K experimental coding · low reasoning'
                    policy='opt-in'
            elif pref=='speed' and speed200.selected(STATE,key,window_k,passes):
                reason='Desktop VRAM in use · using standard profile'
            if auto_resources:meter.note('Automatic: '+self.selected)
            cwd,args,opts,self.port=chosen
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind(('127.0.0.1',self.port))
            if key=='qwen4-35b' and 'RF_HOT' in opts:
                qwen4_local.verify(Path(opts['RF_HOT']),'574b5998834e8821a5e411b4e0d6bcb10ba8cd279afd92af3a0e68e8e5276a8f')
            env=dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME=str(Path.home()),LANG='C.UTF-8',PYTHONDONTWRITEBYTECODE='1',ROCR_VISIBLE_DEVICES=hip_id(),**opts)
            self.headers={'Content-Type':'application/json'}
            if self.port==8096:
                tokenfile=next(cwd.glob('src/tabbyAPI-*/api_tokens.yml'))
                token=subprocess.check_output([cwd/'tools/glimmer/bin/python','-c',"import sys,yaml;k=yaml.safe_load(open(sys.argv[1]))['api_key'];print(k if isinstance(k,str) else k[0])",tokenfile],text=True).strip()
                self.headers['Authorization']='Bearer '+token
            with (STATE/'engine.log').open('w') as log:
                self.proc=subprocess.Popen(args,cwd=cwd,env=env,stdout=log,stderr=log,start_new_session=True)
            threading.Thread(target=self.watch,args=(self.proc,),daemon=True).start()
            deadline=time.monotonic()+220
            while time.monotonic()<deadline and self.proc.poll() is None:
                try:
                    with connect(self.port,'GET','/v1/model' if self.port==8096 else '/v1/models',headers=self.headers) as r:
                        if r.status==200:
                            result=json.load(r)
                            self.alias=result['id'] if self.port==8096 else result['data'][0]['id']
                            if not self.alias:continue
                            self.key=key
                            self.ready=(self.proc,dict(version=1,active=key,route=route,
                                                       reason=reason,window=window_k,policy=policy))
                            meter.note('Ready  '+key+'  :'+str(self.port))
                            return
                except (OSError,ValueError,IndexError,KeyError,http.client.HTTPException): pass
                time.sleep(.4)
            raise RuntimeError(self.reason or f'Engine startup failed. See {STATE/"engine.log"}')
        except BaseException:
            self.stop();raise

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,obj):
        data=json.dumps(obj).encode()
        self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def authorized(self):return bool(KEY) and self.headers.get('Authorization')=='Bearer '+KEY
    def do_GET(self):
        if not self.authorized():return self.reply(401,{})
        if self.path=='/core/v1/status':
            status=pool.status().copy()
            if status.get('route')=='valinor':status['route']='RF HIP Adaptive'
            status['reason']=downloads05.display(status.get('reason',''))
            return self.reply(200,status)
        if self.path=='/core/v1/downloads':
            try:return self.reply(200,downloads().status())
            except Exception:return self.reply(503,{'error':'Download catalog unavailable'})
        contexts={k:v[2] for k,v in MODELS.items()}
        if self.path=='/status':return self.reply(200,{'active':pool.key,'usage':int(pool.used()),'contexts':contexts})
        if self.path=='/monitor':
            snap=meter.snapshot(pool)
            snap['coding_limits']={k:v[2] for k,v in speed200.PRESETS.items()
                                   if preference(k)=='speed' and speed200.selected(STATE,k,32,1)}
            snap['events']=[downloads05.display(e) for e in snap.get('events',[])]
            return self.reply(200,dict(active=pool.key,contexts=contexts,profile=downloads05.display(pool.selected or '') if pool.key else None,headroom=15850-round(pool.used()),**LABELS.get(pool.key,{}),**snap))
        if self.path.rstrip('/')!='/v1/models':return self.reply(404,{})
        active=pool.status()['active']
        self.reply(200,dict(object='list',data=[dict(id=k,name=v[0],object='model',created=0,owned_by='Radeon Foundry',context_length=v[2],loaded=k==active,**LABELS.get(k,{})) for k,v in MODELS.items()]))
    def do_POST(self):
        if not self.authorized():return self.reply(401,{})
        if self.path not in ('/load','/stop','/v1/chat/completions','/v1/completions','/core/v1/downloads'):return self.reply(404,{})
        sent=False
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16777216:return self.reply(413,{})
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):return self.reply(400,{})
            if self.path=='/core/v1/downloads':
                if (set(data) not in ({'id'},{'id','profile'}) or not isinstance(data['id'],str)
                    or data['id'] not in (*MODELS,'engines','updates') or ('profile' in data and
                    (data['id'] not in MODELS or not isinstance(data['profile'],str) or data['profile'] not in profiles05.TITLES))):
                    return self.reply(400,{'error':'Use a catalog ID'})
                manager=downloads()
                if 'profile' in data and pool.key==data['id']:
                    return self.reply(409,{'error':'Unload this model before applying a profile.'})
                try:
                    if 'profile' in data:manager.start(data['id'],data['profile'])
                    else:manager.start(data['id'])
                except BlockingIOError:return self.reply(409,manager.status())
                return self.reply(200,manager.status())
            key=data.get('model')
            if self.path=='/stop':key=None
            elif not isinstance(key,str) or key not in MODELS:return self.reply(400,{'error':{'message':'Unknown local model'}})
            passes=data.get('loop_passes',1)
            mode={}
            if self.path=='/load':
                if 'standard' in data:
                    if (data['standard'] is not True or key not in speed200.PRESETS or
                            data.get('window')!=32 or passes!=1 or data.get('idle_only') is not True):
                        return self.reply(400,{'error':{'message':'Standard override requires a single pass at 32K'}})
                    mode['standard']=True
                if type(passes)!=int or passes!=1:return self.reply(400,{'error':'Unsupported generation mode'})
                if type(data.get('idle_only',False)) is not bool:return self.reply(400,{})
                if 'window' in data and (type(data['window']) is not int or data['window'] not in windows(key)):
                    return self.reply(400,{'error':{'message':'Unsupported context'}})
            with meter.request(pool,key,data,self.path):
                try:
                    if self.headers.get('X-Foundry-Active-Only')=='1' and (not key or pool.key!=key or pool.proc.poll() is not None):
                        return self.reply(409,{'error':{'message':'Load the requested model in the desktop Control Center first.'}})
                    if self.path=='/stop':pool.stop();return self.reply(200,{'stopped':True})
                    if key not in MODELS:return self.reply(400,{'error':{'message':'Unknown local model'}})
                    if self.path=='/load' and pool.key==key and pool.passes!=passes:
                        return self.reply(409,{'error':{'message':'Unload before switching passes'}})
                    if mode and pool.key==key and pool.coding:
                        return self.reply(409,{'error':{'message':'Unload before changing profile'}})
                    if self.path=='/load' and 'window' in data:
                        before=MODELS[key]
                        if data.get('idle_only') and pool.key==key and before[2]!=capacity(before[1],data['window']):
                            return self.reply(409,{'error':{'message':'Unload before changing the context.'}})
                        change(key,data['window'])
                        if before!=MODELS[key]:
                            try:
                                pool.stop();pool.start(key,passes=passes,**mode)
                                tmp=PREFS.with_suffix('.tmp')
                                tmp.write_text(json.dumps({k:round(v[2]/1024) for k,v in MODELS.items()}));tmp.replace(PREFS)
                            except Exception:
                                MODELS[key]=before;pool.stop();raise
                    if fast_worker(key) and self.path!='/load':
                        # LAN coding agents alternate plain summaries with tool turns.
                        # Keep their requests on the same tool-capable backend.
                        pool.start(key,greedy=self.headers.get('X-Foundry-Agent')!='1'
                                   and self.path=='/v1/chat/completions' and bridge.eligible(data))
                    else:pool.start(key,**mode)
                    if self.path=='/load':return self.reply(200,{'active':key})
                    data['model']=pool.alias
                    if self.path=='/v1/chat/completions' and preference(key)=='quality' and MODELS[key][2]==32768 and key in ('mistral5-nano-95b','muse-glimmer-30b','qwen4-35b'):
                        if not {'reasoning','enable_thinking','chat_template_kwargs'}.intersection(data):
                            data.setdefault('reasoning_effort','high')
                    if getattr(pool,'coding',None) and self.path=='/v1/chat/completions':
                        speed200.configure(data)
                    else:data.pop('rf_default_temperature',None)
                    meter.current['state']='Reading'
                    if data.get('stream') and not data.get('stream_options'):
                        data['stream_options']={'include_usage':True}
                    if 'max_completion_tokens' in data:data.setdefault('max_tokens',data.pop('max_completion_tokens'))
                    if pool.port==0:
                        codec=bridge
                        try:payload=codec.request(data)
                        except ValueError as exc:return self.reply(400,{'error':{'message':str(exc)}})
                        proc=pool.proc
                        watchdog=threading.Timer(575,lambda:os.killpg(proc.pid,signal.SIGKILL) if proc.poll() is None else None)
                        watchdog.start()
                        try:
                            proc.stdin.write(payload);proc.stdin.flush()
                            streaming=bool(data.get('stream'));stream=Stream(meter.current,streaming)
                            for packet in codec.packets(proc.stdout,streaming):
                                meter.current.update(http=200,state='Generating')
                                encoded=json.dumps(packet).encode()
                                if not streaming:
                                    stream.feed(encoded);stream.feed(b'');return self.reply(200,packet)
                                if not sent:
                                    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers();sent=True
                                chunk=b'data: '+encoded+b'\n\n';self.wfile.write(chunk);stream.feed(chunk)
                            self.wfile.write(b'data: [DONE]\n\n');stream.feed(b'');return
                        except Exception as exc:
                            pool.stop()
                            if not sent:return self.reply(400 if isinstance(exc,ValueError) else 503,{'error':{'message':'Check prompt length and worker availability.'}})
                            return
                        finally:watchdog.cancel()
                    with connect(pool.port,'POST',self.path,json.dumps(data),pool.headers,600) as r:
                        meter.current.update(http=r.status,state='Generating' if r.status<400 else 'Error')
                        stream=Stream(meter.current,'event-stream' in r.getheader('Content-Type',''))
                        self.send_response(r.status);self.send_header('Content-Type',r.getheader('Content-Type','application/json'));self.send_header('Connection','close');self.end_headers();sent=True
                        while chunk:=r.read1(65536):
                            self.wfile.write(chunk)
                            stream.feed(chunk)
                        stream.feed(b'')
                finally:pool.idle=time.monotonic()
        except (BrokenPipeError,ConnectionResetError):return
        except PoolBusy as exc:return self.reply(409,{'error':{'message':str(exc)}})
        except Exception as exc:
            if not sent:self.reply(503,{'error':{'message':downloads05.display(pool.reason or str(exc))}})

def launch(selected=None):
    def api(path,key='',**extra):
        with connect(PORT,'GET' if path=='/status' else 'POST',path,None if path=='/status' else json.dumps({'model':key,**extra}),{'Authorization':'Bearer '+KEY},260) as r:
            body=json.load(r)
            if r.status!=200:raise RuntimeError(body.get('error',{}).get('message','Local launcher unavailable'))
            return body
    z=['zenity','--title=Radeon Foundry v0.5']
    try:
        s=api('/status');active=MODELS[s['active']][0] if s['active'] else 'None'
        menu=z+['--list','--width=760','--height=520','--column=ID','--hide-column=1','--print-column=1','--column=Model','--column=Context','--column=Speed profile','--ok-label=Load and chat','--extra-button=Unload','--extra-button=Open WebUI','--text='+f'RX 9070 XT   •   {s["usage"]:,} MiB used   •   Active: {active}\nSelect a model to load it for Open WebUI and OpenCode.']
        menu[menu.index('--ok-label=Load and chat')]='--ok-label=Choose context'
        for k,(name,_,ctx,desc) in MODELS.items():menu.extend([k,name,f'{round(s["contexts"][k]/1024)}K',desc])
        picked=None
        if selected:choice=selected
        elif os.getenv('RF_CLASSIC_MENU')=='1':choice=subprocess.run(menu,capture_output=True,text=True).stdout.strip()
        else:
            try:
                from desktop_picker import choose
                choice,picked=choose(MODELS,s)
            except (ImportError,RuntimeError,ValueError,OSError):
                choice=subprocess.run(menu,capture_output=True,text=True).stdout.strip()
        if choice=='Unload':api('/stop');return
        if choice=='Open WebUI':choice=s['active'] or ''
        elif choice in MODELS:
            current=round(s['contexts'][choice]/1024);window=current
            if picked:window=picked
            elif not selected and len(windows(choice))>1:
                dialog=z+['--list','--radiolist','--width=500','--height=360','--column=Use','--column=Context','--column=Available tokens','--print-column=2','--ok-label=Start model','--text='+MODELS[choice][0]+'\nThe selection is saved for this model.']
                for k in windows(choice):dialog.extend(['TRUE' if current==k else 'FALSE',f'{k}K',f"{capacity(MODELS[choice][1],k):,}"])
                result=subprocess.run(dialog,capture_output=True,text=True)
                if result.returncode or not result.stdout.strip():return
                window=int(result.stdout.strip().removesuffix('K'))
            p=subprocess.Popen(z+['--progress','--pulsate','--no-cancel','--auto-close','--text=Loading '+MODELS[choice][0]+f' · {window}K on RX 9070 XT…'],stdin=subprocess.PIPE)
            try:
                api('/load',choice,window=window)
            finally:p.stdin.close();p.wait()
        else:return
        subprocess.run(['xdg-open',UI+('?models='+choice if choice else '')],check=True)
    except Exception as e:subprocess.run(z+['--error','--no-markup','--text='+str(e)])

if __name__=='__main__':
    if sys.argv[1:] == ['menu']:launch()
    elif len(sys.argv)==3 and sys.argv[1]=='open' and sys.argv[2] in MODELS:launch(sys.argv[2])
    elif len(sys.argv)>1:sys.exit('Usage: foundry.py menu | open MODEL')
    else:
        pool=Pool()
        class Server(ThreadingHTTPServer):
            def service_actions(self):
                if pool.lock.acquire(False):
                    try:
                        if pool.proc and (pool.proc.poll() is not None or time.monotonic()-pool.idle>900):pool.stop()
                    finally:pool.lock.release()
        def terminate(*_):raise SystemExit(0)
        signal.signal(signal.SIGTERM,terminate)
        try:
            with Server(('127.0.0.1',PORT),Handler) as server:
                if 'RF_READY_FD' in os.environ:
                    with os.fdopen(int(os.environ.pop('RF_READY_FD')),'wb') as ready:
                        ready.write(b'1')
                server.serve_forever()
        finally:
            with pool.lock:pool.stop()
