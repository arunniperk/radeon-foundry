"""Build an isolated gfx1201 Q4_0 decode kernel using the installed Ninja build."""
import os, shlex, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent
base = root/'build/nemo-hip'
if sys.argv[1:] not in (['1'], ['2'], ['4'], ['moe']):
    sys.exit('Usage: python3 build-rdna4-mmvq.py 1|2|4|moe')
moe = sys.argv[1]=='moe'
waves = '1' if moe else sys.argv[1]
out = root/'build'/('gemma-moe' if moe else f'gemma-w{waves}')
out.mkdir(exist_ok=True)
lib = 'bin/libggml-hip.so.1.3.0'
commands = subprocess.check_output([root/'tools/python/bin/ninja', '-t', 'commands', lib],
    cwd=base, env=dict(os.environ, PYTHONPATH=str(root/'tools/python')), text=True).splitlines()
compile_line, = [s for s in commands if s.endswith('/mmvq.cu') and '--offload-arch=gfx1201' in s]
compile_args = shlex.split(compile_line)
source = Path(compile_args[-1])
obj = compile_args[compile_args.index('-o')+1]
text = source.read_text()
anchor = 'if (table_id == MMVQ_PARAMETERS_RDNA4) {\n        // nwarps=8'
if text.count(anchor) != 1:
    sys.exit('Unknown MMVQ parameter table')
# Change the shared host/device function so launch dimensions match the kernel.
# Short expert rows can otherwise spend more time reducing than multiplying.
text = text.replace(anchor, anchor.split('\n')[0] +
    f'\n        if (type == GGML_TYPE_Q4_0 && ncols_dst == 1) return {waves};\n        // nwarps=8')
if moe:
    def edit(old,new):
        global text
        if text.count(old)!=1:
            sys.exit('Unexpected MoE implementation: '+old)
        text=text.replace(old,new)
    # Keep the original two-row kernel for other formats and unaligned shapes.
    edit('template <ggml_type type>\nstatic void mul_mat_vec_q_moe_launch(',
         'template <ggml_type type, int rows_per_block = 2>\nstatic void mul_mat_vec_q_moe_launch(')
    edit('constexpr int rows_per_block = 2; // 2 gives best perf based on tuning','')
    start=text.index('        mul_mat_vec_q_moe_launch<type>(')
    call=text[start:text.index('        return;',start)]
    edit(call,'''        if constexpr (type == GGML_TYPE_Q4_0) {
            if (nchannels_dst == 8 && !fusion.gate &&
                ((ncols_x == 2816 && nrows_x == 1408) || (ncols_x == 704 && nrows_x == 2816))) {
'''+call.replace('<type>', '<type, 8>')+'''                return;
            }
        }
'''+call)
(out/'mmvq.cu').write_text(text)
compile_args = [s.replace(obj, str(out/'mmvq.o')) for s in compile_args]
compile_args[-1:] = ['-I'+str(source.parent), str(out/'mmvq.cu')]
subprocess.run(compile_args, cwd=base, check=True)
link, = [s for s in commands if f'-o {lib} ' in s and obj in s]
args = shlex.split(link.removeprefix(': && ').removesuffix(' && :'))
args[args.index(obj)] = str(out/'mmvq.o')
tmp = out/'libggml-hip.so.1.tmp'
args[args.index('-o')+1] = str(tmp)
subprocess.run(args, cwd=base, check=True)
tmp.replace(out/'libggml-hip.so.1')
