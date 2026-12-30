"""Emit a unified diff for Caldera HIP QSA batch verification; never edit source.

python3 -B kv_tiles05.py /path/to/caldera > kv-tiles.patch
Check with git -C /path/to/caldera apply --check < kv-tiles.patch
"""

import argparse
import difflib
import hashlib
from pathlib import Path
import sys


REV = 'f2e975e75c55c5888cceed6604e79fa7086ad757'
TARGET = 'src/models/qwen4exp/kernels/qsa_decode_attn_body.inc'
SHA256 = '797c0691aadd6eb4012f280f9f56e8a5c7cc898b56b2e2a5ebcff13cbe9471be'

BOUND = '''    // RF: trailing empty tiles have m = -FLT_MAX. Keep capacity for slot strides.
    int active_chunks = n_chunks;
#if defined(BASALT_BACKEND_HIP)
    if (batch_steps != nullptr) {
        const int width = __ldg(batch_steps + (size_t) blockIdx.y * kStepCount + kStepWidth);
        active_chunks = width > 0 ? min(n_chunks, 1 + (width - 1) / CHUNK) : 0;
    }
#endif
'''


def transform(raw):
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError(f'expected unmodified {TARGET} from Caldera {REV}')
    old = raw.decode('utf-8')
    new = old.replace('void* __restrict__ xq = nullptr) {',
                      'void* __restrict__ xq = nullptr, const int32_t* batch_steps = nullptr) {')
    new = new.replace('    float M = -FLT_MAX;\n', BOUND + '    float M = -FLT_MAX;\n')
    new = new.replace('c < n_chunks; ++c', 'c < active_chunks; ++c')
    new = new.replace('attn, stride, q_full, attn_gated, xq);',
                      'attn, stride, q_full, attn_gated, xq, steps);')
    return new


def generate(raw):
    new = transform(raw)
    return ''.join(difflib.unified_diff(raw.decode().splitlines(True), new.splitlines(True),
                                        'a/' + TARGET, 'b/' + TARGET))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Caldera source root at ' + REV)
    args = parser.parse_args()
    try:
        sys.stdout.write(generate((args.source / TARGET).read_bytes()))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
