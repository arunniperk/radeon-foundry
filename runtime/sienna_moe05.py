"""Build a private EXL3 package for the compact SC2.60 queue-drain experiment.

Run with python3 -B build/rf-core/sienna_moe05.py. Use the printed PYTHONPATH
in the server process with RF_EXL_PROFILE=compact RF_SIENNA_MOE05=1
EXL3_MOE_CPU_SWAP=1 EXL3_MOE_CPU_PROMOTE=0. Requires the generator drain hook.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'build/rf-proof/src/exllamav3-603c31c4bc6c209b9893dbdfcbaebba8753c3807/exllamav3'
OVERLAY = ROOT / 'Profiles/C/sienna-v2'
MODULE = Path('modules/block_sparse_mlp_cpu.py')
DIGEST = '425ee6e2203ea2decc3e9249eaae09a708e597ded81e91bc8e293f432f8e58a4'

POLICY = '''
_sienna05 = (os.environ.get('RF_SIENNA_MOE05') == '1'
             and os.environ.get('RF_EXL_PROFILE') == 'compact'
             and os.environ.get('EXL3_MOE_CPU_SWAP') == '1'
             and os.environ.get('EXL3_MOE_CPU_PROMOTE') == '0')
if _sienna05:
    EXPERT_STATS_DIR = os.environ.get('RF_EXPERT_DIR05') or os.path.join(os.path.dirname(__file__), '..', '..', 'expert_stats')
    _sienna_ms = float(os.environ.get('RF_SIENNA_SWEEP_MS', '5'))
    if not 0 < _sienna_ms < float('inf'):
        raise ValueError('RF_SIENNA_SWEEP_MS must be finite and positive')


def _sienna_sweep(ip, reg, budget):
    # Soft host-time limit after quiescence. Never interrupt a layer's slot/map
    # transaction. A single layer can overrun, and GPU work may be asynchronous.
    from time import perf_counter
    deadline = perf_counter() + _sienna_ms / 1000
    start = getattr(ip, '_sienna_next', 0) % len(reg)
    total = 0
    for offset in range(len(reg)):
        index = (start + offset) % len(reg)
        layer = reg[index]
        if total < budget and (offset == 0 or perf_counter() < deadline):
            # The stock sweep already halves the histogram, even on a miss.
            total += layer._split_sweep_layer(1)
            ip._sienna_next = (index + 1) % len(reg)
        else:
            layer._split_hist.mul_(0.5)
    if os.environ.get('RF_EXPERT_DIR05'):
        print('RF_SWEEP05', total, round((perf_counter()-deadline)*1000+_sienna_ms,2), flush=True)
    return total
'''


def patched(data):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError('Unreviewed block_sparse_mlp_cpu.py; refusing to patch')
    text = data.decode()
    loop = '''    total = 0
    for m in reg:
        if budget <= 0:
            break
        n = m._split_sweep_layer(budget)
        budget -= n
        total += n'''
    stock = '\n'.join('    ' + line for line in loop.splitlines())
    for anchor, replacement in (
        ('EXPERT_STATS_DIR = None', 'EXPERT_STATS_DIR = None\n' + POLICY),
        (loop, '    if _sienna05 and not any(m._split_spares for m in reg):\n'
               '        total = _sienna_sweep(infer_params, reg, budget)\n    else:\n' + stock),
        ('if self._swap_tick_count < 4 * interval:',
         'if _sienna05 or self._swap_tick_count < 4 * interval:'),
    ):
        if text.count(anchor) != 1:
            raise ValueError(f'Unexpected patch site: {anchor}')
        text = text.replace(anchor, replacement)
    compile(text, str(MODULE), 'exec')
    return text


def build():
    text = patched((SOURCE / MODULE).read_bytes())
    OVERLAY.mkdir(parents=True, exist_ok=True)
    target = OVERLAY / 'exllamav3'
    if target.exists() or target.is_symlink():
        if not target.is_symlink() and (target / MODULE).read_text() == text:
            return OVERLAY
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=OVERLAY) as tmp:
        package = Path(tmp) / 'exllamav3'
        shutil.copytree(SOURCE, package, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (package / MODULE).write_text(text)
        package.rename(target)
    return OVERLAY


if __name__ == '__main__':
    print(f'PYTHONPATH={build()}')
