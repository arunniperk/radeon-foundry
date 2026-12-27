"""Build separate Qwen4 STQ variants; leave the installed Basalt pack read-only."""
import hashlib, json, sys, tempfile
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]/'rf-final-validation'
TOOLS=BASE/'src/caldera-f2e975e75c55c5888cceed6604e79fa7086ad757/tools'
ROOT=Path.home()/'Models/Qwen4-35B/Universal-DFlash2'
SHA=['a4c2da2f9d899b8c67761200f10ec2bd51e571e10bd1734207c6fa411cdc1288',
     'f1881b5d861c74b182d26e08dea818c9ae5b04d5f655e75bca005c43e7c64e81',
     'c253a5201ce2fb9c8d39f3f43559958d98052541c327f1bf434cd1eea0e7c509']

def require(ok,label):
    if not ok: raise ValueError(label)

def build(stage):
    from model_file import ModelFile,ModelWriter
    from dflash2_attach import dflash2_record,write_section
    src=BASE/'models/Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt'
    folder=ROOT/f'stage{stage}'
    dest=folder/'Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt'
    if dest.exists():raise FileExistsError(dest)
    weights=folder/'model.safetensors';config=folder/'config.json'
    for f,sha in [(config,SHA[0]),(weights,SHA[stage])]:
        with f.open('rb') as stream:require(hashlib.file_digest(stream,'sha256').hexdigest()==sha,f)
    model=ModelFile(str(src));meta=json.loads(model.read('meta'));kv=meta['gguf_kv']
    d=dflash2_record(weights,json.loads(config.read_text()),kv['qwen4exp.embedding_length'],
        len(kv.get('tokenizer.ggml.tokens',[])) or kv['qwen4exp.vocab_size'],kv['qwen4exp.block_count'])
    prev=meta['dflash2']
    for key in d.keys()-{'tensors'}:require(d[key]==prev[key],(key,d[key],prev[key]))
    for name,t in d['tensors'].items():require(t['shape']==prev['tensors'][name]['shape'],name)
    print('Validated',stage,len(d['tensors']),'tensors')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        draft=Path(tmp)/'dflash2';pack=Path(tmp)/'test.basalt'
        with draft.open('wb') as out:write_section(weights,d['tensors'],out)
        d['bytes']=draft.stat().st_size;meta['dflash2']=d
        meta['rf_draft_sha256']=SHA[stage]
        writer=ModelWriter(str(pack),exclusive=True)
        for name in model.names():
            if name=='meta':writer.add_bytes(name,json.dumps(meta,ensure_ascii=False,separators=(',',':')).encode())
            elif name=='dflash2':writer.add_file(name,str(draft))
            else:writer.add_file(name,str(src),*model.section(name))
        writer.close();new=ModelFile(str(pack));require(new.names()==model.names(),'sections')
        for name in new.names():
            require(new.verify(name),name)
            changed=new.sections[name][2]!=model.sections[name][2]
            require(changed==(name in ('dflash2','meta')),name)
        pack.rename(dest);print('Verified',len(new.names()),'sections',dest,new.sections['dflash2'][2].hex())

if __name__=='__main__':
    sys.path[:0]=[str(TOOLS),str(TOOLS/'convert')]
    for i in (1,2):build(i)
