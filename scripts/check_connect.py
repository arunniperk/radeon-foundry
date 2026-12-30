"""Private Linux network namespace only. Uses the workstation GPU with --gpu."""
import json, os, sys, tempfile, http.client, signal
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import rf_connect as rf

def run(folder):
    assert list(rf.interfaces())==['192.168.22.1'] and os.getenv('RF_TEST_NET')=='isolated'
    desktop=rf.Controller();ip='192.168.22.1';port=11442
    try:
        info=desktop.start(ip,port)
        with patch.object(rf,'STATE',folder/'laptop'):client=rf.Controller(True)
        assert info in client.discover(), 'mDNS discovery'
        print('mDNS OK')
        item=desktop.issue();invite=client.parse(client.scan(item['png']))
        assert invite['fingerprint']==client.identify(ip,port)['fingerprint']
        client.pair(ip,port,invite['fingerprint'],invite['code'],'Laptop')
        config=json.loads(client.profile.read_text());device=desktop.status()['devices'][0]['id']
        assert client.saved()==client.identify(ip,port)
        proxy=rf.Server(('127.0.0.1',0),config=config,local_key='fixture');proxy.start()
        def request(path,body=None,expected=200):
            c=http.client.HTTPConnection(*proxy.server_address,timeout=300)
            try:
                c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),{'Authorization':'Bearer fixture'})
                r=c.getresponse();assert r.status==expected,(path,r.status);return r.read()
            finally:c.close()
        assert len(json.loads(request('/v1/models'))['data'])==7
        msg={'model':'qwen4-35b','window':32}
        request('/load',msg,403);desktop.grant(device,True)
        assert json.loads(request('/monitor'))['remote_switch']
        desktop.stop();request('/monitor',expected=502)
        desktop.start(ip,port);assert json.loads(request('/monitor'))['remote_switch']
        assert 'Switching allowed' in client.check()
        print('QR, pin, seven models, grant and reconnect OK')
        if '--gpu' in sys.argv:
            request('/load',msg)
            raw=request('/v1/chat/completions',dict(model=msg['model'],messages=[dict(role='user',content='What is 14 times 8? Reply with just the number.')],stream=True,max_tokens=1024,temperature=0))
            packets=[l[6:] for l in raw.splitlines() if l.startswith(b'data: ')]
            assert packets.pop()==b'[DONE]'
            text=''.join(c['delta'].get('content') or '' for p in packets for c in json.loads(p)['choices'])
            assert text.strip().rstrip('.')=='112'
            state=json.loads(request('/monitor'));assert state['active']==msg['model'] and state['rows'] and state['remote_board']['temp_c']
            print('Real Qwen4: 112, packets',len(packets),'VRAM MiB',state['remote_board']['vram_mib'])
            c=http.client.HTTPConnection('127.0.0.1',11440);c.request('POST','/stop','{}',{'Authorization':'Bearer '+desktop.server.local_key});assert c.getresponse().status==200;c.close()
        desktop.revoke(device);request('/monitor',expected=401);proxy.close();print('Revocation OK')
    finally:desktop.stop()

if __name__=='__main__':
    signal.alarm(580);os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);os.environ['HOME']=tmp;rf.STATE=folder/'.local/share/rf-core';run(folder)
