"""Local text-only Cascade 3 IQ4_XS placement for the guarded desktop pool."""
from pathlib import Path

ID = 'nemotron-cascade-3-30b'
NAME = 'Nemotron Labs Cascade-3 30B A3B'
FOLDER = 'Nemotron-Cascade-3-30B-A3B'
FILE = 'Nemotron-Labs-Cascade-3-30B-A3B-IQ4_XS.gguf'
SHA256 = '6f205a1a26c19fd2d45e13633cce7a96bbec57f7bca196697caf408e2f3893bf'
SIZE = 17936709312

def command(ctx, used, directory=None):
    path = (directory or Path.home()/'Models'/FOLDER)/FILE
    if path.stat().st_size != SIZE:
        raise ValueError('Incomplete Cascade-3 IQ4_XS file')
    layers = {32768:16,65536:18,131072:22,262144:28}[int(ctx)]
    if used > 1100:
        layers += 4
    return ['build/nemo-hip/bin/llama-server','-m',str(path),'--alias',ID,
            '--host','127.0.0.1','--port','8081','-np','1','-t','8','-c',str(ctx),
            '-ub','128','--fit-target','1536','-fa','on','--jinja',
            '-ctk','q8_0','-ctv','q8_0','--n-cpu-moe',str(layers)]
