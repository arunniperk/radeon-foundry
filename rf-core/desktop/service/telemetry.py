"""In-memory request counters. No prompt or response content in snapshots."""
import collections, contextlib, json, time, threading, math
now=time.monotonic

class PoolBusy(Exception):
    pass

@contextlib.contextmanager
def reserve(pool,key,idle_only):
    if not pool.lock.acquire(blocking=not idle_only):
        raise PoolBusy('Model service is busy')
    try:
        if idle_only and pool.key not in (None,key):
            raise PoolBusy('Another model is active')
        yield
    finally:
        pool.lock.release()

class Meter:
    def __init__(self):
        self.history=collections.deque(maxlen=60)
        self.events=collections.deque(maxlen=120)
        self.current=None
        self.since=now()
        self.lock=threading.Lock()
        self.waiting=0
        self.count=0
        self.note('Model service started')

    def note(self,text):
        self.events.appendleft(time.strftime('%H:%M:%S  ')+text)

    @contextlib.contextmanager
    def request(self,pool,key,data,path):
        idle_only=path=='/load' and data.get('idle_only') is True
        if not idle_only:
            with self.lock:self.waiting+=1
        with reserve(pool,key,idle_only):
            if not idle_only:
                with self.lock:self.waiting-=1
            stamp=now()
            row=dict(model=key,clock=time.strftime('%H:%M:%S'),state='Loading' if pool.key!=key else 'Reading',
                     limit=data.get('max_tokens',data.get('max_completion_tokens')),chunks=0,started=stamp)
            self.current=row
            self.note(('Unload' if path=='/stop' else 'Select' if path=='/load' else 'Request')+'  '+str(key or pool.key or 'idle'))
            try:
                yield
                row['state']='Error' if row.get('http',200)>=400 else 'Done'
            except BaseException as exc:
                row['state']='Cancelled' if isinstance(exc,BrokenPipeError) else 'Error'
                self.note(type(exc).__name__)
                raise
            finally:
                row['elapsed']=now()-stamp
                if path.startswith('/v1/'):
                    self.history.appendleft(row)
                    self.count+=1
                self.note(f"{row['state']}  {key or 'unload'}  {row['elapsed']:.2f}s  {row.get('http','')}")
                self.current=None

    def snapshot(self,pool):
        row=dict(self.current or {})
        if row:row['elapsed']=now()-row['started']
        return dict(current=row,rows=list(self.history),events=list(self.events),waiting=self.waiting,
                    count=self.count,uptime=int(now()-self.since),reason=pool.reason,
                    pid=pool.proc.pid if pool.proc else None,port=pool.port if pool.key else None,
                    expires=max(0,int(900-now()+pool.idle)) if pool.key and not row else None)

class Stream:
    def __init__(self,row,streaming):
        self.row=row;self.streaming=streaming;self.buf=b'';self.first=None
        self.times=collections.deque(maxlen=300)

    def feed(self,chunk):
        self.buf+=chunk
        if len(self.buf)>4194304:self.buf=b'';return
        if self.streaming:
            parts=self.buf.split(b'\n');self.buf=parts.pop()
            for line in parts:
                if line.startswith(b'data:'):self.parse(line[5:])
        elif not chunk:self.parse(self.buf)

    def parse(self,line):
        if not line.strip() or line.strip()==b'[DONE]':return
        try:
            obj=json.loads(line);r=self.row;t=now()
            c=(obj.get('choices') or [{}])[0];d=c.get('delta') or {}
            if self.streaming and (c.get('text') or any(d.get(k) for k in ('content','reasoning','reasoning_content','tool_calls'))):
                if self.first is None:
                    self.first=t;r['ttft']=t-r['started']
                self.times.append(t);r['chunks']+=1
                while len(self.times)>2 and t-self.times[0]>2:self.times.popleft()
                if t-self.times[0]>.08:r['chunks_s']=(len(self.times)-1)/(t-self.times[0])
            u=obj.get('usage') or {};tim=obj.get('timings') or {}
            for k,v in [('prompt',u.get('prompt_tokens')),('output',u.get('completion_tokens')),
                        ('cached',(u.get('prompt_tokens_details') or {}).get('cached_tokens')),
                        ('rate',tim.get('predicted_per_second')),('prefill',tim.get('prompt_per_second'))]:
                if isinstance(v,(int,float)) and math.isfinite(v) and v>=0:r[k]=v
            if r.get('output') and not r.get('rate'):
                if self.first and t-self.first>.05:r['avg']=(r['output']-1)/(t-self.first)
                else:r['wall']=r['output']/max(t-r['started'],.001)
        except (ValueError,TypeError,AttributeError,KeyError,IndexError,OverflowError,RecursionError):pass
