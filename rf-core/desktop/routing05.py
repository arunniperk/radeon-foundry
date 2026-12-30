"""Offline desktop policy for Foundry (cwd, argv, overrides, port) plans.

RF_CORE_POLICY defaults to safe. Auto requires the launcher's validated
RX 9070 XT and explicit RF_CORE_WORKLOAD=greedy-speed. A shared
chat server should leave workload unset. The launcher owns live GPU guards.
Experimental opts into the separate Cascade adapter only.
"""
import os
from pathlib import Path


INKLING = 'inkling-2-mini'
CASCADE = 'nemotron-cascade-3-30b'

# Frozen adjacent B vs A gains (%), matched idle, and deployment decision.
# evidence/recheck1536.json, except Cascade (valinor-cascade.json). Gemma's
# standalone throughput cannot be scored against the desktop API baseline.
EVIDENCE = {
    'qwen4-35b': ((0.05, 0.19), True, 'STQ NVFP4 packed115 missed 2%'),
    INKLING: ((9.463224529291248, 9.919172427147105), True,
              'IQ3_XXS DSpark6 greedy p0.65: +9.46%, +9.92%'),
    'gemma4-26b': ((), False, 'QAT MTP3 measured standalone only'),
    CASCADE: ((126.54, 119.74), True,
               'IQ4_XS Valinor capped trial; 14727 MiB rounded recall peak'),
    'qwen38-122b': ((10.68, -2.94), True, 'IQ2_XS MTP4 p0.4 lost in reverse'),
    'muse-glimmer-30b': ((2.01, 0.97), True, 'EXL3 Q4 KV depth 14 missed 2% in reverse'),
    'mistral5-nano-95b': ((3.19, 3.53), False, 'EXL3 split 344 had unmatched idle VRAM'),
}


def select_plan(key, window_k, used_mib, baseline_plan):
    """Return (plan, route, reason) without modifying the incoming plan."""
    def preserve(reason):
        return baseline_plan, 'desktop', reason

    policy = os.getenv('RF_CORE_POLICY', 'safe')
    if policy not in ('auto', 'experimental'):
        return preserve('safe policy' if policy == 'safe' else 'unknown policy')
    if key not in EVIDENCE:
        return preserve('no evidence for model')
    if type(window_k) is not int or window_k != 32:
        return preserve('only 32K was measured')
    if type(used_mib) not in (int, float) or not 0 < used_mib < 15850:
        return preserve('invalid idle VRAM reading')

    gains, matched, reason = EVIDENCE[key]
    if policy == 'experimental':
        if key != CASCADE:
            return preserve('experimental policy is Cascade only')
        try:
            if __package__:
                from .valinor05 import cascade_plan
            else:
                from valinor05 import cascade_plan
            plan = cascade_plan(key, window_k, used_mib, baseline_plan)
        except (ImportError, OSError, ValueError) as exc:
            return preserve(f'Valinor unavailable: {exc}')
        return plan, 'valinor', reason

    if not matched or len(gains) != 2 or not all(g > 2 for g in gains):
        return preserve(reason)
    if key != INKLING:
        return preserve(reason)
    if os.getenv('RF_CORE_WORKLOAD') != 'greedy-speed':
        return preserve('greedy speed only; preserve chat sampling')
    if os.getenv('RF_INKLING_P65_TRIAL') != '1':
        return preserve('p65 sustained slowdown; explicit trial only')
    if used_mib > 850:  # desktop_policy.IDLE['inkling']
        return preserve('above Inkling idle limit')

    cwd, args, opts, port = baseline_plan
    # ie-bench.py selects ie-fast.gguf by default. lean/rot change repacking
    # and KV precision; t1 enables sampling. None were in the paired control.
    build = Path(os.getenv('RF_ROOT', Path.home() / 'RadeonFoundry')).expanduser().resolve() / 'build'
    if (cwd not in (build/'rf-final-validation', build/'rf-core-runtime')
            or port != 8097 or args != ['tools/native-python/bin/python', '-B',
                                'ie-bench.py', '--serve', '32:6:p0.7']
            or opts != {'IE_INK_R17_Q4_VER': '0'}
            or any(k.startswith(('INK_', 'IE_')) and k not in opts for k in os.environ)):
        return preserve('requires measured Inkling greedy control and precision')
    try:
        from gpu_devices import primary
        primary()
    except (ImportError, OSError, ValueError):
        return preserve('requires verified RX 9070 XT')
    return (cwd, args[:-1] + ['32:6:p0.65'], opts.copy(), port), 'inkling-p65', reason
