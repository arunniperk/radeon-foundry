"""Single-process staged HTTP regression. Never connect to the installed desktop service."""
import argparse
import json
import os
from pathlib import Path
import secrets
import signal
import sys
import tempfile
import threading
import time

SOURCE = Path(__file__).resolve().parent.parent


def verify(f, port, key, k):
    def request(path, data=None, expected=200):
        headers={'Authorization':'Bearer '+f.KEY,'Content-Type':'application/json'}
        if path.startswith('/v1/chat'):headers['X-Foundry-Active-Only']='1'
        with f.connect(port,'GET' if data is None else 'POST',path,
                       None if data is None else json.dumps(data),headers,timeout=275) as reply:
            if reply.status!=expected:
                raise ValueError(f'{path}: HTTP {reply.status} expected {expected}')
            return json.load(reply)

    start=time.monotonic()
    row=dict(model=key,window=k,ok=False)
    try:
        signal.alarm(580)
        request('/load',dict(model=key,window=k,idle_only=True))
        status=request('/core/v1/status')
        if (status['version'],status['active'],status['window'])!=(1,key,k):
            raise ValueError('Inconsistent routing status')
        row.update(route=status['route'],policy=status['policy'])
        other=next(m for m in f.MODELS if m!=key)
        request('/load',dict(model=other,idle_only=True),409)
        actual=request('/status')['contexts'][key]
        if actual!=f.capacity(f.MODELS[key][1],k):raise ValueError('Unexpected capacity')
        row.update(tokens=actual,loaded_s=round(time.monotonic()-start,2))
        body=dict(model=key,temperature=0,max_tokens=1024,
                  messages=[dict(role='user',content='What is 14 times 8? Reply with just the number.')])
        if f.pool.port==8096:body['reasoning_effort']='low'
        reply=request('/v1/chat/completions',body)
        output=reply['choices'][0]
        row['ok']=(output['finish_reason']=='stop' and
                   (output['message'].get('content') or '').strip().rstrip('.')=='112')
    except Exception as error:
        row['error']=str(error)[:140]
    finally:
        signal.alarm(0)
        f.pool.stop()
        if hasattr(f.pool,'samples'):
            guard=f.pool.samples
            row.update(peak=round(guard.peak_used_mib or 0,2),
                       hot=max(guard.peak_junction_c or 0,guard.peak_memory_c or 0))
            if guard.stop_reason or not guard.samples:
                row.update(ok=False,error='Guard stopped test or sensor unavailable')
            del f.pool.samples
        else:row['ok']=False
        if f.pool.reason:row.update(ok=False,error=f.pool.reason[:140])
        row['seconds']=round(time.monotonic()-start,2)
    return row


def timeout(*_):raise TimeoutError('Regression timeout')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--windows',type=int,nargs='+',choices=[32,64,128,256],default=[32])
    ap.add_argument('--models',nargs='+')
    ap.add_argument('--runtime-only',action='store_true',help='Disable fallback to historical working directories')
    ap.add_argument('--coding',action='store_true',help='Require the 32K coding routes')
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args()
    signal.signal(signal.SIGALRM,timeout)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(RF_STATE_DIR=tmp,RF_AUTO_RESOURCES='1')
        (Path(tmp)/'key').write_text(secrets.token_hex(32))
        sys.path.insert(0,str(SOURCE/'rf-core/desktop/service'))
        import foundry as f
        if args.runtime_only:
            f.ROOT=f.FINAL=f.RUNTIME
        keys=args.models or list(f.MODELS)
        if args.coding:
            if args.runtime_only or args.windows!=[32] or not set(keys)<=set(f.speed200.PRESETS):ap.error('Choose the two coding models at 32K')
            for key in keys:(f.STATE/('coding-'+key)).touch(mode=0o600)
        if not set(keys)<=f.MODELS.keys():ap.error('Unknown model id')
        f.pool=f.Pool()
        failed=False
        with f.ThreadingHTTPServer(('127.0.0.1',0),f.Handler) as server, args.output.open('x') as log:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                for k in args.windows:
                    for key in keys:
                        row=verify(f,server.server_port,key,k)
                        if args.coding and row.get('route')!=('RF HIP Direct' if key=='qwen4-35b' else 'RF HIP Rapid'):
                            row.update(ok=False,error=row.get('error','Expected coding route not selected'))
                        if args.runtime_only:
                            row['runtime_only']=True
                            if not row['ok'] and (f.STATE/'engine.log').exists():
                                dest=args.output.with_suffix(f'.{key}-{k}.log')
                                with dest.open('xb') as out:
                                    dest.chmod(0o600)
                                    out.write((f.STATE/'engine.log').read_bytes())
                        print(json.dumps(row),file=log,flush=True)
                        print(row,flush=True)
                        failed |= not row['ok']
                        if f.pool.reason or row.get('error','').startswith('Guard'):return 2
            finally:
                f.pool.stop()
                server.shutdown()
        return int(failed)


if __name__=='__main__':sys.exit(main())
