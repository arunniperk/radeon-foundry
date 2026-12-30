"""One-shot, private 32K Gemma prototype. Read user text on stdin."""
import fcntl
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from gpu_devices import primary, hip_id

BUILD = Path(__file__).resolve().parent.parent.parent


def template(text):
    if not text.strip() or len(text) > 32768 or '\0' in text:
        raise ValueError('Expected a nonempty text prompt of at most 32,768 characters.')
    return '<bos><|turn>system\n<|think|>\n<turn|>\n<|turn>user\n' + text.strip() + '<turn|>\n<|turn>model\n'


def output_limit(value):
    limit = int(value)
    if not 1 <= limit <= 7680:
        raise ValueError('GEMMA_LOCAL_TOKENS must be between 1 and 7680.')
    return limit


def visible(text):
    body, stop, _ = text.partition('<turn|>')
    if not stop:
        raise ValueError('Incomplete turn. Increase GEMMA_LOCAL_TOKENS or shorten the request.')
    answer = body.rsplit('<channel|>', 1)[-1].strip()
    if not answer or '<|channel>' in answer:
        raise ValueError('No complete visible answer.')
    return answer


def wait_for_idle(check, ceiling=800):
    deadline = time.monotonic() + 45
    while not check(ceiling, wait=time.monotonic() < deadline):
        time.sleep(.25)


def profile(args):
    if not args or args==['--ranked']:
        return '13824', 800, '3072'
    if args==['--low-vram']:
        return '13600', 950, '3072'
    raise ValueError('Pipe a single text prompt to python3 build/rf-v03/gemma_local.py [--low-vram|--ranked]')


def ranking(path):
    rows = path.read_text().splitlines()
    if len(rows) != 30 or any(sorted(map(int, row.split())) != list(range(128)) for row in rows):
        raise ValueError('Expected 30 complete Gemma expert rankings')
    return str(path)


def main():
    budget, ceiling, default = profile(sys.argv[1:])
    limit = output_limit(os.environ.get('GEMMA_LOCAL_TOKENS', default))
    prompt = template(sys.stdin.read(32769))
    gpu = primary()
    if gpu.name != '0000:0d:00.0':
        raise ValueError('This private configuration requires the reference board at 0d:00.0.')
    hw = next((gpu / 'hwmon').glob('hwmon*'))
    models = BUILD / 'rf-final-validation/models/gemma'
    args = [BUILD / 'rf-mofu-linux/bench3', models / 'gemma-4-26B_q4_0-it.gguf',
            models / 'gemma-4-26b-A4B-it-assistant-Q4_0-q4emb.gguf', '32768', budget, '1', '3']
    env = {k:v for k,v in os.environ.items() if not k.startswith(('MOFU_', 'RF_'))}
    env.update(ROCR_VISIBLE_DEVICES=hip_id(), HIP_VISIBLE_DEVICES='0',
               RF_BATCH='64', MOFU_G4MOE_VERIFY_GRAPH='1', MOFU_G4MOE_PROFILE='0')
    args[0] = BUILD / 'rf-mofu-linux/bench-rank'
    env.update(RF_RANK_FILE=ranking(BUILD / 'rf-mofu-ranked.txt'), RF_CPU_THREADS='8',
               MOFU_G4MOE_PLACEMENT='uniform')

    def check(ceiling, wait=False):
        used = int((gpu / 'mem_info_vram_used').read_text()) / 1048576
        temp = max(int((hw / f'temp{i}_input').read_text()) for i in (2, 3)) / 1000
        if not 0 < temp < 100:
            raise ValueError(f'Board temperature {temp:.1f} C reached the 100 C limit.')
        if used <= 0 or (used > ceiling and not wait):
            raise ValueError(f'Board usage {used:.1f} MiB exceeds the {ceiling} MiB limit.')
        return used <= ceiling

    with (BUILD / 'rf-gpu.lock').open('a') as lock, tempfile.TemporaryDirectory() as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX)
        work = Path(tmp)
        (work / 'request').write_text(prompt)
        (work / 'inputs').write_text(f'reply {limit} request\n')
        wait_for_idle(check, ceiling)
        with (work / 'inputs').open() as inp, (work / 'engine').open('w') as log:
            with subprocess.Popen(args, cwd=work, pass_fds=(lock.fileno(),),
                                  env=env, stdin=inp, stdout=log, stderr=log) as proc:
                deadline = time.monotonic() + 150
                try:
                    while proc.poll() is None:
                        check(15850)
                        if time.monotonic() > deadline:
                            raise ValueError('Generation timed out.')
                        time.sleep(.05)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        if proc.returncode == 6:
            raise ValueError(f'Shorten the prompt or lower GEMMA_LOCAL_TOKENS: {limit+4} tokens reserved.')
        if proc.returncode:
            raise ValueError(f'GPU busy or experimental backend failed (exit {proc.returncode}).')
        print(visible((work / 'reply.txt').read_text()))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
