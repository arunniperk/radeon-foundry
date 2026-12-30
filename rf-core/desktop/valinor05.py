"""Opt-in Cascade val-capped plan. The launcher owns device binding and runtime guards."""
import hashlib
import os
from pathlib import Path


KEY = 'nemotron-cascade-3-30b'
BASE = Path(os.getenv('RF_ROOT', Path.home() / 'RadeonFoundry')).expanduser().resolve()
ENGINE = BASE / 'build/rf-core-runtime/Profiles/B/valinor'
if not ENGINE.is_dir():
    ENGINE = BASE / 'Profiles/B/valinor'
TARGET = (BASE.parent / 'Models/Nemotron-Cascade-3-30B-A3B'
          / 'Nemotron-Labs-Cascade-3-30B-A3B-IQ4_XS.gguf')
DRAFT = TARGET.parent / 'DFlash2/draft.gguf'
# 29,172-token recall: 14,726.23 MiB at 456.93 MiB idle. Keep > 750 MiB
# of estimated headroom at admission, with ongoing whole-board monitoring.
MAX_IDLE_MIB = 800
GUARD_MIB = 15850
PEAK_MIB = 14727 + MAX_IDLE_MIB - 456

# The local server is a thin executable; pin its engine libraries as well.
BIN_HASHES = {
    'llama-server': '5f27878703293b19dbb7e91ecd54c93ad10e7e21f1085d3038e4d9e691860257',
    'libllama-server-impl.so': '96bad9114da096f94f47bf259d8601b6f195952410071d1e51a5641a9dec2f1e',
    'libllama.so': '1fdc94ea21220c08dfc3d758d81fe37060d1fbd9c7859b1d71752628243cab8f',
    'libllama-common.so': '3bfbb67f5477ae04a3e5a02bf8309ee8b6967213d4dad43146ad9fcb129e00a5',
    'libggml.so': 'bbc7abef3ecfa8c417f0102a58448d0454d49bba474e8b0405ba26139336b19d',
    'libggml-base.so': '5263da1b3d8be3ef3482098163e4e1eab460e5877bb26ac4b8439b7e29653f83',
    'libggml-cpu.so': '7e863f1d53cf5d6c2e8fabdc6a629508002afb94935bc33c53a9c142d101d9d7',
    'libggml-hip.so': '38cf959da0fa11ab8bf44e14c004b1e2d456fa85cb53c04389c62df264bfe4d1',
    'libmtmd.so': 'a88a8413558f6f012654412c3cef1cab205e71b4c7ddc119674f0fceae4c058e',
}


def _verify(path, expected, size=None):
    if not path.is_file() or (size is not None and path.stat().st_size != size):
        raise ValueError(f'Missing or incomplete artifact: {path.name}')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f'SHA-256 mismatch: {path.name}')


def _artifacts():
    binaries = ENGINE / 'hip/bin'
    if not os.access(binaries / 'llama-server', os.X_OK):
        raise ValueError('Valinor HIP server missing or not executable')
    for name, digest in BIN_HASHES.items():
        _verify(binaries / name, digest)
    _verify(DRAFT, '13b2719065e1fa7f8b2db286baeb29186bc4747a171b8dfa32655aab5bfc43b8', 1064404992)
    _verify(TARGET, '6f205a1a26c19fd2d45e13633cce7a96bbec57f7bca196697caf408e2f3893bf', 17936709312)


def cascade_plan(key, window_k, used_mib, baseline_plan):
    """Accept a foundry.baseline() tuple; return fresh args and environment."""
    if key != KEY or type(window_k) is not int or window_k != 32:
        raise ValueError('Valinor val-capped requires Cascade-3 at 32K')
    if type(used_mib) not in (int, float) or not 0 < used_mib <= MAX_IDLE_MIB:
        raise ValueError(f'Starting VRAM must be positive and at most {MAX_IDLE_MIB} MiB to preserve '
                         f'{GUARD_MIB - PEAK_MIB} MiB of measured guard headroom')
    if not isinstance(baseline_plan, tuple) or len(baseline_plan) != 4:
        raise ValueError('Expected a foundry baseline plan tuple')
    _, args, _, port = baseline_plan
    if port != 8081 or not isinstance(args, list):
        raise ValueError('Expected Cascade baseline on port 8081')
    for flag, value in (('-m', str(TARGET)), ('--alias', KEY), ('-c', '32768'),
                        ('--host', '127.0.0.1'), ('--port', '8081'), ('--fit-target', '1536')):
        if args.count(flag) != 1 or args[args.index(flag)+1:args.index(flag)+2] != [value]:
            raise ValueError(f'Unsupported Cascade baseline: expected {flag} {value}')
    try:
        # Same unique gfx1201 RX 9070 XT selector used by foundry.hip_id().
        from gpu_devices import primary
        primary()
    except (ImportError, OSError, ValueError) as exc:
        raise ValueError('Requires one verified gfx1201 RX 9070 XT') from exc
    try:
        _artifacts()
    except OSError as exc:
        raise ValueError('Unable to read Valinor artifacts') from exc

    # final_workstation.py val-capped: automatic HIP/CPU expert placement,
    # eight CPU threads, no native --n-cpu-moe override or inherited options.
    command = ['hip/bin/llama-server', '-m', str(TARGET), '--alias', KEY,
               '--host', '127.0.0.1', '--port', '8081', '-np', '1', '-t', '8',
               '-c', '32768', '--fit-target', '1536', '--jinja', '-b', '512',
               '-ub', '256', '--moe-tail-skip', '0', '--cache-ram', '0',
               '-md', str(DRAFT), '--spec-type', 'draft-dflash', '--spec-draft-n-max', '7']
    options = dict(LLAMA_TP='0', GGML_CUDA_MOE_CACHE_RESERVE_MB='1536', LLAMA_PLE_RAM='0',
                   LLAMA_DFLASH_WEIGHT_Q4='1', LLAMA_DFLASH_HEAD_Q4='1',
                   GGML_CUDA_MOE_CACHE_BUDGET_MB='9728')
    return ENGINE, command, options, 8081
