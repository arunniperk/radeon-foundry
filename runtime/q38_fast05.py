"""Opt-in Qwen3.8 native HIP screens for final_workstation.py.

Use qwen38:32@<mode> with qwen38.py 32 4, automatic expert cache and
idle VRAM <= 652 MiB. Start each arm with a clean STRATA_* environment.
Compare with fast-control in both orders; keep desktop defaults unchanged.
"""

# engine/src/core/verify.cpp: change one part of the CPU/GPU handshake.
# engine/src/program/generate.cpp: static CPU slices alone, without L3 prediction.
_FLAGS = {
    'fast-control': None,
    'fast-doorbell': 'STRATA_DOORBELL_STORE',      # Publish the sequence in one store.
    'fast-coherent': 'STRATA_VERIFY_COHERENT',     # Explicitly coherent mapped rows and flags.
    'fast-async': 'STRATA_VERIFY_ASYNC_LAUNCH',    # Serve requests during graph launch.
    'fast-static': 'STRATA_POOL_STATIC',           # Keep expert row ranges on the same workers.
}
MODES = tuple(_FLAGS)


def options(variant: str) -> dict[str, str]:
    """Return a fresh launcher environment overlay matching the 0.40 IQ screen."""
    if variant not in MODES:
        raise ValueError('Unsupported Qwen3.8 fast variant')
    env = dict(QWEN38_RESERVE='1536', QWEN38_PMIN='0.4',
               QWEN38_CHUNK='4096', QWEN38_CHECKPOINT='4096')
    flag = _FLAGS[variant]
    if flag is not None:
        env[flag] = '1'
    return env
