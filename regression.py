"""Run installed profiles sequentially. Pass bolt explicitly for local REAP50 weights."""
import argparse
import json
import os
import time

from tune import PROFILES, ROOT, board_measure, checked_rate, identity, placement, primary, wait_for_vram


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models', nargs='*', metavar='MODEL', help=', '.join(PROFILES))
    parser.add_argument('--run', action='store_true', help='Load models and issue requests')
    args = parser.parse_args()
    models = args.models or [name for name in PROFILES if name != 'bolt']
    if len(set(models)) != len(models) or set(models) - PROFILES.keys():
        parser.error('Choose each supported model at most once')
    print('Sequential regression:', ', '.join(models), flush=True)
    if not args.run:
        return
    os.chdir(ROOT)
    gpu = primary()
    folder = ROOT/'logs'/f'regression-{time.time_ns()}'
    folder.mkdir(mode=0o700, parents=True)
    print(folder, flush=True)
    results = {}
    failed = False
    for model in models:
        key, value, _ = PROFILES[model]
        env = {**os.environ, key:value, 'RF_EXL_PROFILE':'glimmer'}
        try:
            wait_for_vram(gpu, timeout=40)
            (folder/f'{model}.identity.json').write_text(json.dumps(identity(model,gpu),indent=2))
            with (folder/f'{model}.log').open('x') as log:
                trial = dict(launch_overrides=placement(model,env))
                tokens, rate, path, peak = board_measure(gpu, model, env, value, log, telemetry=trial)
            results[model] = dict(decode_tok_s=checked_rate(tokens,rate), source=str(path), board_peak_mib=peak, whole_trial=trial)
        except SystemExit as error:
            results[model] = dict(error=str(error))
            (folder/'results.json').write_text(json.dumps(results, indent=2))
            raise
        except (OSError, RuntimeError, ValueError, KeyError, IndexError, StopIteration) as error:
            failed = True
            results[model] = dict(error=f'{type(error).__name__}: {error}')
        print(model, results[model], flush=True)
        (folder/'results.json').write_text(json.dumps(results, indent=2))
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
