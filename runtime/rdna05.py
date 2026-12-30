"""Rebuild one private gfx1201 translation unit using the existing Ninja toolchain."""
import hashlib, os, shlex, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'build/rf-final-validation'
OUT=ROOT/'Profiles/C/rdna05'
UNIT='hc_fp8_mix.cu'

def once(text,old,new):
    if text.count(old)!=1: raise ValueError('Unexpected source: '+old)
    return text.replace(old,new)

def edit(text,mode):
    if mode=='base':return text
    if mode=='stride':
        # Fuse a 256-byte skew per token into the existing RMS writer. Keep the
        # four 2048-wide streams contiguous. Only temporary activations change.
        text=once(text,'constexpr int kHipTotal = kHipWidth * kHipStreams;',
                  'constexpr int kHipTotal = kHipWidth * kHipStreams;\nconstexpr int kStride05 = kHipTotal + 128;')
        text=once(text,'kHipMaxCols * kHipTotal * sizeof(std::uint16_t)',
                  'kHipMaxCols * kStride05 * sizeof(std::uint16_t)')
        text=once(text,'xn_out + row * kHipWidth','xn_out + row * kHipWidth + (std::size_t)t * 128')
        rows=text.splitlines(True)
        ids=[i for i,x in enumerate(rows) if ('xn + (' in x or 'xn[(' in x) and '* kHipTotal' in x]
        if len(ids)!=10: raise ValueError('Activation reader count changed')
        for i in ids: rows[i]=rows[i].replace('* kHipTotal','* kStride05')
        return ''.join(rows)
    start=text.index('hip_hc_down_inject_wmma_gfx12_kernel(')
    end=text.index('hip_hc_down_inject_wmma_gfx11_kernel(',start)
    s=text[start:end]
    if mode=='pipeline':
        # Issue the next weight load before conversion/WMMA of the current fragment.
        load='__builtin_nontemporal_load(reinterpret_cast<const std::uint64_t*>(wptr + kk))'
        for bound,pragma in [('kWarpK','4'),('128','')]:
            p='#pragma unroll'+(' '+pragma if pragma else '')
            pad='        ' if pragma else '    '
            head=p+'\n'+pad+'for (int kk = 0; kk < '+bound+'; kk += 16) {'
            s=once(s,head+'\n'+pad+'    const std::uint64_t pk64 = '+load+';',
                   'std::uint64_t next05 = '+load.replace(' + kk','')+';\n'+head+
                   '\nconst std::uint64_t pk64 = next05;\nif (kk + 16 < '+bound+') next05 = '+load.replace('+ kk','+ kk + 16')+';')
        s=once(s,'s_lo_f16[kArr][kHipRank];','s_lo_f16[kArr][kHipRank + 8];')
    elif mode=='group':
        # Group eight token tiles, including a short tail. No cross-CTA dependencies.
        if s.count('(int) blockIdx.y * kHipTileT')!=2: raise ValueError('Grid changed')
        s=s.replace('(int) blockIdx.x','gx05').replace('(int) blockIdx.y * kHipTileT','gy05 * kHipTileT')
        s=s.replace('constexpr int kArr =', '''const int first05 = (int)blockIdx.y & ~7;
    const int height05 = min(8, (int)gridDim.y - first05);
    const int index05 = ((int)blockIdx.y-first05)*(int)gridDim.x+(int)blockIdx.x;
    const int gx05=index05/height05, gy05=first05+index05%height05;
    constexpr int kArr =''')
    else:raise ValueError(mode)
    return text[:start]+s+text[end:]

def build(mode,unit=UNIT,transform=edit):
    tree=BASE/'build/caldera'
    dest=OUT/mode
    dest.mkdir(parents=True,exist_ok=True)
    lines=subprocess.check_output([BASE/'tools/python/bin/ninja','-t','commands','basalt'],cwd=tree,
            env={**os.environ,'PYTHONPATH':str(BASE/'tools/python')},text=True).splitlines()
    cmd,=[shlex.split(l) for l in lines if l.endswith('/'+unit) and ' -c ' in l]
    src=Path(cmd[-1]); target=dest/unit
    if 'f2e975e75c55c5888cceed6604e79fa7086ad757' not in str(src) or '--offload-arch=gfx1201' not in cmd:raise ValueError(src)
    if mode=='kv':
        from kv_tiles05 import transform as tiles
        body=src.with_name('qsa_decode_attn_body.inc')
        (dest/body.name).write_text(tiles(body.read_bytes()))
        target.write_bytes(src.read_bytes())
    else:target.write_text(transform(src.read_text(),mode))
    obj=dest/'kernel.o'
    lib=next(x for x in lines if 'ar qc ' in x and cmd[cmd.index('-o')+1] in x).split('ar qc ')[1].split()[0]
    cmd=cmd[:cmd.index('-MD')]+['-I'+str(src.parent),'-o',str(obj),'-x','hip','-c',str(target)]
    subprocess.run(cmd,cwd=tree,check=True)
    link=shlex.split(lines[-1].split(' && ')[1]);link[link.index('-o')+1]=str(dest/'basalt.next')
    link.insert(link.index(lib),str(obj))
    link=[('--dependency-file='+str(dest/'link.d')) if v.startswith('--dependency-file=') else v for v in link]
    subprocess.run(link,cwd=tree,check=True)
    (dest/'basalt.next').replace(dest/'basalt')
    digest=hashlib.sha256((dest/'basalt').read_bytes()).hexdigest()
    (dest/'digest').write_text(digest+'\n');print(mode,digest,flush=True)

if __name__=='__main__':
    for mode in sys.argv[1:]:build(mode,'qsa_decode_attn.cu' if mode=='kv' else UNIT)
