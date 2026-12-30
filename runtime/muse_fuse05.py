"""Private Muse Q4W verifier: peel masked edges off the attention tile loop.

In glimmer-bench.py trial(), immediately before the RF_WAIT05 branch:

    elif os.getenv('RF_MUSE_FUSE05') == '1':
        from muse_fuse05 import overlay
        if (profile, slots, size, spec) != ('glimmer', 1, 33024, '32:15:1024:tuned:q4'):
            raise ValueError('Expected single Muse 32K Q4 depth 15')
        exl_path = overlay(exl, folder/'muse-fuse05')

Both arms: RF_HEAD05=0 RF_EXL_FULL32=1 EXL3_DEC_SPLIT_MULT=2 RF_TILE05=4-32-1
GLIMMER_SPEC=32:15:1024:tuned:q4. Only candidate sets RF_MUSE_FUSE05=1.
Leave other overlays off. RF_MUSE_FUSE05 markers indicate kernel configuration,
not execution counts. Compare response hashes, arithmetic and sustained ABBA rates.
"""
import hashlib
from pathlib import Path
import shutil


PAGED = 'exllamav3/modules/attention_fn/triton_paged.py'
BC = 'exllamav3/modules/attention_fn/bc_attn.py'
PINS = {
    PAGED: '6e1d538cc41cc0d3fe5b2873d5f0a332efac5a8bdd39da70536e6f2b13b25e08',
    BC: '75a7c85b3b9c0a369d1d67b6b7df0b9d1d2424385b9fd4c3c3f1150f09888f4b',
}
STOCK = '_paged_attn_decode_split_q4w_kernel'
FAST = '_rf_muse_q4w_interior05'

# Intersection across all query rows: [last query - window, first query].
# Round inward relative to the split's own tile grid. If no full tile fits,
# the masked suffix still visits the original partial tile exactly once.
BOUNDS = '''    rf_limit = tl.minimum(n_end, total_k_len - q_len + 1)
    rf_count = tl.maximum(rf_limit - n_start, 0) // BLOCK_N
    rf_hi = n_start + rf_count * BLOCK_N
    if WINDOW_LEFT >= 0:
        rf_skip = tl.maximum(total_k_len - 1 - WINDOW_LEFT - n_start, 0)
        rf_lo = tl.minimum(rf_hi, n_start + tl.cdiv(rf_skip, BLOCK_N) * BLOCK_N)
    else:
        rf_lo = n_start
'''

DISPATCH = '''        from .triton_paged import _paged_attn_decode_split_q4w_kernel, _rf_muse_q4w_interior05
        if (split_kernel is _paged_attn_decode_split_q4w_kernel and causal and bsz == 1
                and q_len == 16 and qh == 32 and kvh == 2 and hd == 128
                and block_n in (16, 32) and 256 % block_rows == 0):
            split_kernel = _rf_muse_q4w_interior05
'''
MARKER = '''        if split_kernel is _rf_muse_q4w_interior05:
            print('RF_MUSE_FUSE05 configured', block_rows, block_n, window_left, flush=True)
'''


def transform(paged, bc):
    if FAST in paged or FAST in bc:
        raise ValueError('Already specialized')
    start = paged.index('@triton.jit\ndef ' + STOCK + '(')
    end = paged.index('\ndef decode_split_kernel_for(', start)
    kernel = paged[start:end].replace(STOCK, FAST)
    loop = '    for n0 in range(n_start, n_end, BLOCK_N):\n'
    head, rest = kernel.split(loop)
    body, tail = rest.split('    if FINAL:\n')
    # Keep both boundary loops verbatim. All rows of a selected program are
    # real, and every column in the middle is in bounds, even across pages.
    left = body.index('        valid = valid_row')
    right = body.index('        m_new =', left)
    inner = (body[:left] + body[right:]).replace('        mask_n = offs_n < n_end\n', '')
    inner = inner.replace('        p = tl.where(valid, p, 0.0)\n', '')
    for mask in ('mask_n', 'mask_n[None, :]', 'mask_n[:, None]'):
        for zero in ('0', '0.0'):
            inner = inner.replace(f', mask={mask}, other={zero})', ')')
    if 'mask_n' in inner or 'valid' in inner or inner.count('tl.load(') != 5:
        raise ValueError('Unexpected Q4W tile')
    specialized = (head + BOUNDS + loop.replace('n_end', 'rf_lo') + body
                   + loop.replace('n_start, n_end', 'rf_lo, rf_hi') + inner
                   + loop.replace('n_start', 'rf_hi') + body + '    if FINAL:\n' + tail)
    compile_at = '        try:\n            k_split = _compile_kernel(dev, split_kernel,'
    slot = '        self.bc.configure_slot(\n            bsz, q_len, regime,'
    if bc.count(compile_at) != 1 or bc.count(slot) != 1:
        raise ValueError('Unexpected attention dispatch')
    bc = bc.replace(compile_at, DISPATCH + compile_at).replace(slot, MARKER + slot)
    return paged[:end] + '\n' + specialized + paged[end:], bc


def overlay(exl, folder):
    exl, folder = Path(exl).resolve(), Path(folder).resolve()
    if folder == exl or exl in folder.parents or folder.exists():
        raise ValueError('Use a fresh destination outside the EXL tree')
    sources = {}
    for name, digest in PINS.items():
        raw = (exl / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f'Unknown EXL revision: {name}')
        sources[name] = raw.decode()
    sources[PAGED], sources[BC] = transform(sources[PAGED], sources[BC])
    for name, text in sources.items():
        compile(text, str(folder / name), 'exec')
    shutil.copytree(exl / 'exllamav3', folder / 'exllamav3',
                    ignore=shutil.ignore_patterns('__pycache__'))
    for name, text in sources.items():
        (folder / name).write_text(text)
    return folder
