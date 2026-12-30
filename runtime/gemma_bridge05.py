"""Greedy text-only 32K worker. RF Core owns authentication, locking and GPU guards."""
import codecs
import hashlib
import os
import time
from pathlib import Path
from gemma_local import ranking

KEY='gemma4-26b'
ROUTE='RF HIP MoE'

def eligible(data):
    return (data.get('temperature',0)==0 and not data.get('tools') and not data.get('stop')
            and not data.get('response_format') and data.get('n',1)==1 and not data.get('logprobs'))

def request(data):
    limit=data.get('max_completion_tokens', data.get('max_tokens',3072))
    if type(limit)!=int or not 1<=limit<=32764:raise ValueError('Invalid output limit')
    messages=data.get('messages')
    if not isinstance(messages,list) or not messages:raise ValueError('Expected chat messages')
    turns=[]
    for m in messages:
        if not isinstance(m,dict):raise ValueError('Invalid turn')
        role=m.get('role');text=m.get('content')
        if not isinstance(text,str) or not text.strip() or any(t in text for t in ('\0','<|turn>','<turn|>','<bos>','<eos>','<|channel>','<channel|>','<|think|>')):
            raise ValueError('Expected plain text without control tokens')
        if role not in ('user','assistant','system') or (role=='system' and turns):raise ValueError('Invalid role')
        turns.append((role,text.strip()))
    system=turns.pop(0)[1]+'\n' if turns[0][0]=='system' else ''
    if len(turns)%2!=1 or any(role!=('assistant' if i%2 else 'user') for i,(role,_) in enumerate(turns)):
        raise ValueError('Expected alternating turns ending with a user')
    text='<bos><|turn>system\n<|think|>\n'+system+'<turn|>\n'
    for role,content in turns:
        text+='<|turn>'+('model' if role=='assistant' else role)+'\n'+content+'<turn|>\n'
    prompt=(text+'<|turn>model\n').encode()
    if len(prompt)>524288:raise ValueError('Prompt too large')
    return f'{limit} {prompt.hex()}\n'.encode()

def packets(pipe,stream):
    decoder=codecs.getincrementaldecoder('utf8')('replace')
    parts={'reasoning_content':[],'content':[]}
    field='content'; pending='';header=False
    meta=dict(id='chatcmpl-'+str(time.time_ns()),model=KEY,created=int(time.time()),
              object='chat.completion.chunk' if stream else 'chat.completion')
    tags=('<|channel>','<channel|>','<turn|>','<eos>')
    for raw in pipe:
        if raw.startswith(b'ERROR context'):raise ValueError('Prompt plus output exceeds 32K')
        end=raw.startswith(b'DONE ')
        if not end and not raw.startswith(b'T '):raise RuntimeError('Worker protocol error')
        pending+=decoder.decode(b'' if end else bytes.fromhex(raw[2:].decode()),final=end)
        while pending:
            if header:
                if '\n' not in pending:break
                pending=pending.split('\n',1)[1];header=False;continue
            tag=next((t for t in tags if pending.startswith(t)),None)
            if tag:
                pending=pending[len(tag):]
                if tag=='<|channel>':field='reasoning_content';header=True
                elif tag=='<channel|>':field='content'
                continue
            if not end and any(t.startswith(pending) for t in tags):break
            i=pending.find('<',1)
            if i<0:i=len(pending)
            piece,pending=pending[:i],pending[i:]
            parts[field].append(piece)
            if stream:yield dict(meta,choices=[dict(index=0,delta={field:piece},finish_reason=None)])
        if end:
            _,n,m,seconds,finish=raw.decode().split();n=int(n);m=int(m)
            final={'delta':{}} if stream else {'message':dict(role='assistant',**{k:''.join(v) for k,v in parts.items()})}
            yield dict(meta,choices=[dict(index=0,finish_reason=finish,**final)],
                       usage=dict(prompt_tokens=n,completion_tokens=m,total_tokens=n+m),
                       timings=dict(predicted_per_second=(m-1)/float(seconds) if float(seconds)>0 else 0))
            return
    raise RuntimeError('Worker exited')

def plan(root,idle):
    build=Path(root)/'build'
    worker=build/'rf-mofu-linux/gemma-worker05'
    rank=build/'rf-mofu-ranked.txt'
    model=Path.home()/'Models/Gemma-4-26B'
    weights=[model/'gemma-4-26B_q4_0-it.gguf',model/'gemma-4-26b-A4B-it-assistant-Q4_0-q4emb.gguf']
    if not 0<idle<=950 or not os.access(worker,os.X_OK) or not rank.is_file() or not all(p.is_file() for p in weights):return None
    if hashlib.sha256(rank.read_bytes()).hexdigest()!='16c66e6989a1f3b091fbdc4d6b4e0f4186b806a940d78265bc9e462741b41bd5':return None
    opts=dict(RF_RANK_FILE=ranking(rank),RF_CPU_THREADS='8',RF_BATCH='64',HIP_VISIBLE_DEVICES='0',
              MOFU_G4MOE_PLACEMENT='uniform',MOFU_G4MOE_VERIFY_GRAPH='1',MOFU_G4MOE_PROFILE='0')
    return [str(worker),*map(str,weights),str(rank)],opts
