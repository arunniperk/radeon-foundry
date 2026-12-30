"""Local 603c31 AVX2 experiment. Build only the changed CPU object and relink.

Use overlay(exl, folder/'cpu05') before constructing glimmer-bench's PYTHONPATH.
The returned directory supplies only the top-level native module. Keep exl second.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


PROOF = Path(__file__).resolve().parents[2] / 'rf-proof'
SOURCE = PROOF / 'src/exllamav3-603c31c4bc6c209b9893dbdfcbaebba8753c3807'
CPU = Path('exllamav3/exllamav3_ext/cpu')
TEMP = Path('build/temp.linux-x86_64-cpython-312')
SO = 'exllamav3_ext.cpython-312-x86_64-linux-gnu.so'
SITE = Path('lib/python3.12/site-packages')
TORCH = PROOF / 'tools/glimmer' / SITE / 'torch'
CXX = PROOF / 'tools/hip' / SITE / '_rocm_sdk_devel/lib/llvm/bin/clang++'
CPP = 'moe_mul1_avx2.cpp'
OBJ = 'moe_mul1_avx2.o'
FLAGS = ['-std=c++20', '-O3', '-DNDEBUG', '-fPIC', '-fno-strict-overflow',
         '-fstack-protector', '-fstack-clash-protection', '-D_FORTIFY_SOURCE=2',
         '-fno-omit-frame-pointer', '-I', TORCH / 'include', '-I', SOURCE / CPU]

# Two adjacent tiles occupy 64*rate bytes. Issue one hint per line, including
# the last partial line at fractional rates. Stay within this worker's K slice.
HINT = '''                if constexpr (bits <= 3)
                {
                    if (kt1 - tile_k > 4)
                    {
                        const uint16_t* next_pair = pA + 4 * step;
                        for (int line = 0; line < bits + int(hb); ++line)
                            _mm_prefetch(reinterpret_cast<const char*>(next_pair + 32 * line), _MM_HINT_T0);
                    }
                }
'''


def patched(data):
    if sha256(data).hexdigest() != 'ec93640eb7ddf475b94e062df4844a223b84f8f56524ac7451f6efc0488afd07':
        raise ValueError('Unsupported AVX2 source')
    marker = '                const int32_t* px = in.splat_pair + tile_k * 8;'
    text = data.decode()
    if text.count('\n' + marker) != 1:
        raise ValueError('Expected one paired Rows <= 2 loop')
    return text.replace(marker, HINT + marker, 1)


def compile_candidate(work):
    src = work / CPP
    src.write_text(patched((SOURCE / CPU / CPP).read_bytes()))
    subprocess.run([CXX, *FLAGS, '-c', src, '-o', work / OBJ], check=True)
    return work / OBJ


def overlay(exl, dest):
    if Path(exl).resolve() != SOURCE.resolve():
        raise ValueError('Expected local 603c31 proof build')
    dest = Path(dest).resolve()
    if dest.is_relative_to(SOURCE.resolve()):
        raise ValueError('Build outside the source tree')
    objects = sorted((SOURCE / TEMP).rglob('*.o'))
    digest = sha256(b''.join(sha256(f.read_bytes()).digest() for f in objects))
    stock = SOURCE / TEMP / CPU / OBJ
    if stock not in objects or digest.hexdigest() != '0a89d567bc938fe2c715018cf9cd68948f068846c0d6b5e9da61f36bb3b8cd62':
        raise ValueError('Unsupported proof object set')
    dest.mkdir(mode=0o700)
    try:
        with TemporaryDirectory(dir=dest) as tmp:
            work = Path(tmp)
            objects[objects.index(stock)] = compile_candidate(work)
            libs = 'hipblas c10 torch torch_cpu torch_python amdhip64 c10_hip torch_hip'
            subprocess.run([CXX, '-shared', '-fuse-ld=bfd', '-Wl,-z,now,-z,relro',
                            *objects, '-L', TORCH / 'lib', '-Wl,--no-as-needed',
                            *['-l' + lib for lib in libs.split()], '-o', work / SO], check=True)
            (work / SO).rename(dest / SO)
    except BaseException:
        if not (dest / SO).exists():
            dest.rmdir()
        raise
    return dest


if __name__ == '__main__':
    import sys
    print(overlay(SOURCE, sys.argv[1]))
