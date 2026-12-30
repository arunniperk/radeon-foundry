"""Benchmark-only attention combine: share the first tile's maximum across passes."""
import hashlib
from textwrap import indent
from phase_split05 import overlay as phase_overlay

PAGED='exllamav3/modules/attention_fn/triton_paged.py'

def transform(text):
    begin=text.index('    m_max = tl.full',text.index('def _decode_combine_body('))
    end=text.index('    out_tile = acc /',begin)
    original=text[begin:end]
    loop='    for s0 in range(0, num_splits, S_BLK):\n'
    if original.count(loop)!=2:raise ValueError('Unknown combine kernel')
    init,first,second=original.split(loop)
    cut=first.index('    if HAS_SINKS:')
    fast=init+''.join(x[4:] for x in first[:cut].splitlines(True))
    fast=fast.replace('sidx = s0 + offs_s','sidx = offs_s')+first[cut:]
    last=second.index('    if HAS_SINKS:')
    fast+=''.join(x[4:] for x in second[second.index('        l_s = tl.load'):last].splitlines(True))+second[last:]
    if fast.count('m_s = tl.load')!=1 or 's0' in fast:raise ValueError('Unsafe tile specialization')
    return text[:begin]+'    if num_splits <= 16:\n'+indent(fast,'    ')+'    else:\n'+indent(original,'    ')+text[end:]

def overlay(source,dest,mode):
    phase_overlay(source,dest,mode)
    path=dest/PAGED
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='6e1d538cc41cc0d3fe5b2873d5f0a332efac5a8bdd39da70536e6f2b13b25e08':
        raise ValueError('Unknown attention kernel')
    result=transform(raw.decode())
    compile(result,str(path),'exec')
    path.write_text(result)
    return dest
