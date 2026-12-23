"""Compare two settings twice on the local RX 9070 XT. Never modify defaults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time

from benchmark import request
from gpu_devices import primary

ROOT = Path(__file__).resolve().parent
PROFILES = {
    'qwen4': ('WIDTH', '8', '6'),
    'qwen38': ('QWEN38_PMIN', '0.5', '0.4'),
    'gemma': ('GEMMA_MTP', '4', '3'),
    'compact': ('NCX_SCRATCH_MAX', '64', '32'),
    'inkling': ('INK_SPEC', '32:5:p0.7', '32:6:p0.7'),
    'glimmer': ('GLIMMER_SPEC', '64:15:512:q6', '64:15:1024:q6'),
    'bolt': ('BOLT_DEPTH', '4', '2'),
}


def placement(model, env):
    keys = {
        'qwen38': ('QWEN38_RESERVE','DEPTH','QWEN38_CHUNK','QWEN38_CHECKPOINT'),
        'qwen4': ('STQ_RESERVE','STQ_CTX','STQ_KV','WIDTH','STQ_EVERY','STQ_PROFILE'),
        'gemma': ('GEMMA_RESERVE','UBATCH','GEMMA_CTX','GEMMA_ENGINE','GEMMA_KV','GEMMA_MTP'),
        'compact': ('RF_COMPACT_RESERVE','NCX_PIN_GIB','NCX_SCRATCH_MAX','RF_MTP_POOL'),
        'bolt': ('BOLT_DEPTH','BOLT_VISION','BOLT_CPU_MOE'),
        'inkling': ('INK_SPEC','INK_THREADED'),
        'glimmer': ('GLIMMER_SPEC','RF_EXL_SLOTS'),
    }
    return {key:env[key] for key in keys[model] if key in env}


def identity(model, gpu, root=ROOT):
    """Fingerprint available engine builds without collecting host or GPU serials."""
    patterns = {
        'qwen4': ['src/caldera-*/bin/basalt'],
        'qwen38': ['build/qwen38-engine/strata'],
        'compact': ['build/ncx*/strata-nemochonk'],
        'inkling': ['build/rdna4-amd-infer-*/engine/build/ie-serve*', 'build/rdna4-amd-infer-*/engine/build/ie_kernels.hsaco'],
        'gemma': ['build/*-hip/bin/llama-server', 'build/gemma-*/libggml-hip.so.1',
                  'build/*-hip/bin/libggml-hip.so.*'],
        'bolt': ['build/nemo-hip/bin/llama-server', 'build/nemo-hip/bin/libggml-hip.so.*'],
        'glimmer': ['src/tabbyAPI-*/main.py', 'src/exllamav3-*/exllamav3/modules/attention_fn/triton_paged.py',
                    'tools/glimmer/lib/python*/site-packages/exllamav3_ext*.so'],
    }
    files = {}
    for pattern in patterns[model]:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                with path.open('rb') as stream:
                    files[str(path.relative_to(root))] = hashlib.file_digest(stream, 'sha256').hexdigest()
    if not files:
        raise ValueError(f'No installed engine found for {model}')
    return dict(model=model, pci=gpu.name, device=(gpu/'device').read_text().strip(),
                vram_bytes=int((gpu/'mem_info_vram_total').read_text()), available_files_sha256=files)


def power_choice(rows, limit, result):
    if limit is None or result == 'unstable':
        return result
    means = [r['whole_trial'].get('power_w', {}).get('mean') for r in rows]
    if len(means)!=4 or any(w is None or not 0 < w < float('inf') for w in means):
        raise ValueError('Missing board power samples; no recommendation')
    control = max(means[0], means[3]) <= limit
    candidate = max(means[1:3]) <= limit
    if control and candidate:
        return result
    if not control and not candidate:
        raise ValueError('Neither setting meets the requested mean board power')
    return 'control' if control else 'candidate'


def recommend(rates):
    if len(rates) != 4 or not all(0 < r < float('inf') for r in rates):
        raise ValueError('Expected four positive throughput measurements')
    a, b, c, d = rates
    if any(max(x,y) > 1.05*min(x,y) for x,y in ((a,d),(b,c))):
        return 'unstable'
    return 'candidate' if b > a*1.02 and c > d*1.02 else 'control'


def checked_rate(tokens, rate):
    if tokens != 1024 or not isinstance(rate, (int, float)) or not 0 < rate < float('inf'):
        raise ValueError('Incomplete decode or invalid engine timings; no recommendation')
    return float(rate)


def stop_screen(rows, documents=False, concurrent=False, expert_cache=False):
    """Only discard a candidate that failed to improve any requested metric."""
    if len(rows) != 2:
        return False
    control, candidate = rows
    if documents or expert_cache:
        if candidate['seconds'] < control['seconds']:
            return False
        if documents:
            return True
    metric = 'aggregate_tps' if concurrent else 'decode_tok_s'
    return candidate[metric] <= control[metric]


def document_metrics(folder, value):
    if value.endswith(':verify'):
        trial=json.loads((folder/f'00-{value}.json').read_text())
        answer=next(a for a in trial['answers'] if a['task']=='context')
        trial=dict(ok=answer['ok'], choices=[answer['reply']], usage=answer['usage'],
                   seconds=answer['seconds'], peak_mib=trial['peak'])
    else:
        path = folder / ('0-'+value.replace(':','-')) / 'window.json'
        trial = json.loads(path.read_text())
    tokens = trial['usage']['prompt_tokens']
    seconds = trial['seconds']
    if (trial['ok'] is not True or trial['choices'][0]['finish_reason'] != 'stop'
            or tokens < 60000 or not 0 < seconds < float('inf') or trial['peak_mib'] > 15850):
        raise ValueError('Long-document recall, timing or VRAM check failed')
    return dict(prompt_tokens=tokens, seconds=seconds, peak_mib=trial['peak_mib'])


def wait_for_vram(gpu, timeout=20):
    deadline = time.monotonic() + timeout
    while (used := int((gpu/'mem_info_vram_used').read_text())) > 1536*2**20:
        if time.monotonic() >= deadline:
            raise SystemExit(f'GPU busy: {(used+2**20-1)//2**20} MiB in use; start requires at most 1536 MiB. No model launched for this trial.')
        time.sleep(0.25)


def board_sensors(gpu):
    sensors = {'gpu_busy_pct': (gpu/'gpu_busy_percent', 100, 1),
               'memory_busy_pct': (gpu/'mem_busy_percent', 100, 1)}
    for path in gpu.glob('hwmon/hwmon*/power1_average'):
        sensors['power_w'] = (path, 600_000_000, 1_000_000)
        break
    return sensors


def sample_board(sensors, readings):
    for key, (path, limit, scale) in sensors.items():
        try:
            value = int(path.read_text())
        except (OSError, ValueError):
            continue
        if 0 <= value <= limit:
            readings.setdefault(key, []).append(value / scale)


def nvme_snapshot(root=Path('/sys/block')):
    """Linux block counters are in 512-byte sectors, including on 4K drives."""
    result = {}
    for device in root.glob('nvme*n*'):
        try:
            sectors = int((device/'stat').read_text().split()[2])
            if sectors >= 0:
                result[device.name] = sectors
        except (OSError, ValueError, IndexError):
            continue
    return result


def read_deltas(before, after):
    return {name: (end-before[name])/2048 for name, end in after.items()
            if name in before and end >= before[name]}


def board_measure(gpu, *args, telemetry=None):
    """Sample total board use, including the desktop, until server cleanup."""
    sensor = gpu/'mem_info_vram_used'
    peak = int(sensor.read_text())
    done = threading.Event()
    errors = []
    sensors = board_sensors(gpu) if telemetry is not None else {}
    initial_reads = nvme_snapshot() if telemetry is not None else {}
    readings = {}
    start = time.monotonic()

    def monitor():
        nonlocal peak
        try:
            while not done.wait(0.15):
                peak = max(peak, int(sensor.read_text()))
                sample_board(sensors, readings)
        except (OSError, ValueError) as exc:
            errors.append(exc)

    thread = threading.Thread(target=monitor)
    thread.start()
    try:
        result = measure(*args)
    finally:
        done.set()
        thread.join()
    if errors:
        raise RuntimeError('VRAM sampling failed; no recommendation') from errors[0]
    peak = max(peak, int(sensor.read_text()))
    mib = (peak + 2**20 - 1) // 2**20
    if mib > 15850:
        raise SystemExit(f'Board peak {mib} MiB exceeds 15850 MiB; increase reserve before retrying')
    if telemetry is not None:
        telemetry['elapsed_s'] = round(time.monotonic() - start, 3)
        telemetry['system_nvme_read_mib'] = read_deltas(initial_reads, nvme_snapshot())
        for key, values in readings.items():
            telemetry[key] = dict(mean=round(sum(values)/len(values), 2), peak=max(values), samples=len(values))
    return (*result, mib)


def native_metrics(model, samples):
    expected = 4 if model == 'qwen38' else 3
    if len(samples) != expected or any(s['ok'] is not True or not 0 < s['wall_s'] < float('inf') for s in samples):
        raise ValueError('Incomplete document trial')
    lengths = [s['usage']['prompt_tokens'] for s in samples]
    if min(lengths) < (12000 if model == 'qwen38' else 3800):
        raise ValueError('Unexpectedly short document')
    return dict(prompt_tokens=lengths, seconds=sum(s['wall_s'] for s in samples[2 if model=='qwen38' else 1:]),
                cold_seconds=samples[0]['wall_s'])


def compact_documents():
    model = request('models')['data'][0]['id']
    for n in (480,790,480):
        code = f'MAPLE-{n}'
        text = f'The shipment code is {code}.\n' + 'No information is recorded on this line.\n'*n + 'Reply with only the shipment code.'
        start = time.monotonic()
        reply = request('chat/completions', dict(model=model, temperature=0, seed=42, max_tokens=512,
                                                messages=[dict(role='user',content=text)]))
        choice = reply['choices'][0]
        yield dict(ok=choice['finish_reason']=='stop' and (choice['message']['content'] or '').strip()==code,
                   wall_s=time.monotonic()-start, usage=reply['usage'])


def measure(model, env, value, log, documents=False):
    if model == 'compact' and env.get('COMPACT_ENGINE','ncx') != 'ncx':
        raise ValueError('Compact tuning and regression require COMPACT_ENGINE=ncx')
    def run(script, *args):
        result = subprocess.run([sys.executable, script, *args], env=env, text=True,
                                stdout=subprocess.PIPE, stderr=log)
        print(result.stdout, file=log, flush=True)
        if result.returncode:
            raise RuntimeError(f'{script} failed; see {log.name}')
        return result.stdout.splitlines()

    if model == 'inkling':
        folder = Path(run('ie-bench.py', value)[0])
        trial = json.loads((folder/f'00-{value}.json').read_text())
        usage = next(a['usage'] for a in trial['answers'] if a['task']=='code')
        return usage['completion_tokens'], usage['response_token/s'], folder
    if model == 'glimmer':
        folder = Path(run('glimmer-bench.py', value)[0])
        trial = json.loads((folder/('0-'+value.replace(':','-'))/'code.json').read_text())
        usage = trial['usage']
        return usage['completion_tokens'], usage['completion_tokens_per_sec'], folder

    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', 8081))
    proc = subprocess.Popen(['./run.sh', model], env=env, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)
    try:
        deadline = time.monotonic()+480
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                if model != 'qwen4' or request('health', timeout=5)['loaded']:
                    if request('models', timeout=5)['data']:
                        break
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Model failed to start; see '+log.name)
        if documents:
            samples = (list(compact_documents()) if model=='compact' else
                       [json.loads(line) for line in run('prefix_bench.py','--half','6144')])
            Path(log.name).with_suffix('.documents.json').write_text(json.dumps(samples,indent=2))
        path = Path(run('benchmark.py')[-1])
        row = json.loads(path.read_text())['results'][-1]
        return row['tokens'], row['decode_tok_s'], path
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=20)
        except (subprocess.TimeoutExpired, ProcessLookupError):
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def cache_choices(rows):
    return {'Short-prompt decode': recommend([r['decode_tok_s'] for r in rows]),
            'Long-document recall': recommend([1/r['seconds'] for r in rows])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=PROFILES)
    parser.add_argument('--run', action='store_true', help='Launch four consecutive benchmarks')
    parser.add_argument('--max-mean-watts', type=float, help='Filter recommendations by whole-trial mean board watts in both runs; does not change hardware limits')
    parser.add_argument('--screen', action='store_true', help='Skip repeats if the first candidate improves no requested metric')
    parser.add_argument('--interval', choices=('2048','4096'), help='Qwen3.8 documents: checkpoint and prefill chunk size (default 4096)')
    workload = parser.add_mutually_exclusive_group()
    workload.add_argument('--concurrent', action='store_true', help='Glimmer: score two simultaneous requests at 128K Q6')
    workload.add_argument('--documents', action='store_true', help='Glimmer, Inkling, Compact or Qwen3.8: optimize document response time')
    workload.add_argument('--expert-cache', action='store_true', help='Inkling 128K: compare automatic and 120-slot decode with recall checks')
    workload.add_argument('--boosts', action='store_true', help='Gemma: compare the local MoE overlay with the isolated RDNA Boosts engine')
    workload.add_argument('--adaptive', action='store_true', help='Gemma: compare fixed floor versus adaptive depth in RDNA Boosts')
    workload.add_argument('--boosts-adaptive', action='store_true', help='Gemma: compare the default MoE overlay directly with adaptive RDNA Boosts')
    workload.add_argument('--cache-interval', action='store_true', help='Qwen4: update expert placement every one or two decode windows')
    workload.add_argument('--learned-profile', action='store_true', help='Qwen4: compare an existing local ranking against normal placement')
    args = parser.parse_args()
    if args.max_mean_watts is not None:
        if not 0 < args.max_mean_watts < float('inf') or args.screen or args.expert_cache:
            parser.error('Use a positive finite watt budget without --screen or --expert-cache')
        print(f'Whole-trial mean board power budget: {args.max_mean_watts:g} W')
    if args.interval and not (args.documents and args.model=='qwen38'):
        parser.error('--interval requires qwen38 --documents')
    native_docs = args.documents and args.model in ('compact','qwen38')
    if args.documents and not native_docs and args.model not in ('glimmer','inkling'):
        parser.error('--documents requires glimmer, inkling, compact or qwen38')
    key, control, candidate = PROFILES[args.model]
    if args.learned_profile:
        if args.model != 'qwen4': parser.error('--learned-profile requires qwen4')
        key,control,candidate='STQ_PROFILE','off','use'
        profile=ROOT/'build/caldera/home/qwen4-stq-experts.bin'
        if args.run and (profile.is_symlink() or not profile.is_file() or not profile.stat().st_size):
            parser.error('First learn a ranking with STQ_PROFILE=learn ./run.sh qwen4')
    if args.model=='qwen4' and (args.learned_profile or args.cache_interval):
        reserve=os.getenv('STQ_RESERVE') or '1536'
        if not reserve.isdecimal() or int(reserve)<1536:
            parser.error('Use at least 1536 MiB of reserve for expert placement tests')
        print(f'STQ_RESERVE={reserve} for both settings')
    if args.cache_interval:
        if args.model != 'qwen4': parser.error('--cache-interval requires qwen4')
        key,control,candidate='STQ_EVERY','1','2'
    if native_docs:
        if args.model == 'compact':
            key,control,candidate='RF_MTP_POOL','0','1'
        else:
            key,control,candidate='QWEN38_CHUNK','auto',args.interval or '4096'
    if args.concurrent:
        if args.model!='glimmer': parser.error('--concurrent requires glimmer')
        key,control,candidate='RF_EXL_SLOTS','1','2'
        spec='128:15:1024:q6'
        print(f'GLIMMER_SPEC={spec}; score: aggregate wall tok/s across two requests')
    if args.boosts or args.adaptive or args.boosts_adaptive:
        if args.model!='gemma': parser.error('RDNA Boosts trials require gemma')
        key='GEMMA_ENGINE'
        control='boosts' if args.adaptive else 'default'
        candidate='boosts' if args.boosts else 'boosts-adaptive'
    if args.expert_cache:
        if args.model != 'inkling': parser.error('--expert-cache requires inkling')
        control,candidate='128:5:p0.7:verify','128:5:p0.7:slots120:verify'
    if args.documents and args.model == 'inkling':
        control,candidate='96:5:rot:p0.7:verify','96:5:rot:p0.7:c512:verify'
    print(f'{args.model}: {key}={control} vs {candidate}; order A/B/B/A', flush=True)
    if args.documents:
        print('Score: inverse wall time for verified long-document recall', flush=True)
    if not args.run:
        return
    os.chdir(ROOT)
    gpu = primary()
    folder = ROOT/'logs'/f'tune-{args.model}-{time.time_ns()}'
    folder.mkdir(mode=0o700, parents=True)
    print(folder, flush=True)
    machine = identity(args.model, gpu)
    (folder/'identity.json').write_text(json.dumps(dict(machine=machine, options=vars(args)),indent=2))
    rows = []
    for i, value in enumerate((control,candidate,candidate,control)):
        wait_for_vram(gpu, timeout=20)
        env = {**os.environ,key:value}
        if args.learned_profile or args.cache_interval:
            env['STQ_RESERVE']=reserve
            env.pop('STQ_EVERY' if args.learned_profile else 'STQ_PROFILE',None)
        if native_docs and args.model=='qwen38':
            env.update(QWEN38_CHECKPOINT='' if value=='auto' else value, QWEN38_TAIL='0')
        if args.concurrent: env.update(RF_EXL_PAIR='1',GLIMMER_SPEC=spec)
        if args.documents and args.model=='glimmer':
            env['GLIMMER_WINDOW'] = '1'
        with (folder/f'{i}.log').open('x') as log:
            trial = dict(launch_overrides=placement(args.model,env))
            tokens, rate, path, peak = board_measure(gpu, args.model, env, spec if args.concurrent else value, log, native_docs, telemetry=trial)
        rows.append({key:value, 'decode_tok_s':checked_rate(tokens, rate), 'source':str(path), 'board_peak_mib':peak, 'whole_trial':trial})
        if args.concurrent:
            pair=json.loads((path/('0-'+spec.replace(':','-'))/'pair.json').read_text())
            if pair['slots']!=int(value): raise ValueError('Unexpected slot count')
            rows[-1]['aggregate_tps']=pair['aggregate_tps']
        if args.documents or args.expert_cache:
            if native_docs:
                samples=json.loads((folder/f'{i}.documents.json').read_text())
                rows[-1].update(native_metrics(args.model, samples))
            else:
                rows[-1].update(document_metrics(path, value))
            if rows[-1]['prompt_tokens'] != rows[0]['prompt_tokens']:
                raise ValueError('Long-document prompt lengths differ; no recommendation')
        print(rows[-1], flush=True)
        (folder/'results.json').write_text(json.dumps(rows,indent=2))
        if args.screen and stop_screen(rows, args.documents, args.concurrent, args.expert_cache):
            print('Screen only: no improvement in the first pair. Skipping repeats; no recommendation.')
            return
    if identity(args.model, primary()) != machine:
        raise ValueError('Engine files or GPU changed during comparison; no recommendation')
    if args.expert_cache:
        for label, decision in cache_choices(rows).items():
            if decision == 'unstable':
                print(f'{label}: unstable; repeat with the machine idle.')
                continue
            selected = (candidate if decision=='candidate' else control).removesuffix(':verify')
            print(f'{label}: {key}={selected} ./run.sh {args.model}')
        return
    metric='aggregate_tps' if args.concurrent else 'decode_tok_s'
    result = recommend([1/r['seconds'] if args.documents else r[metric] for r in rows])
    result = power_choice(rows, args.max_mean_watts, result)
    if result == 'unstable':
        print('Unstable comparison; repeat with the machine idle.')
    else:
        selected=(candidate if result=='candidate' else control).removesuffix(':verify')
        prefix=f'GLIMMER_SPEC={spec} ' if args.concurrent else ''
        if args.model=='qwen4':
            prefix=f"STQ_RESERVE={int(env.get('STQ_RESERVE') or '1024')} "
        if native_docs and args.model=='qwen38':
            prefix='QWEN38_TAIL=0 QWEN38_CHECKPOINT='+('' if selected=='auto' else selected)+' '
        print(f"{prefix}{key}={selected} ./run.sh {args.model}")


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError) as error:
        raise SystemExit(str(error)) from error
