"""Run a standalone GPU benchmark under the workstation's shared limits."""
import fcntl,json,os,signal,subprocess,sys,time
from pathlib import Path
from gpu_devices import primary,hip_id
from runtime115 import Guard,read_sample


def run(args):
    root=Path(__file__).resolve().parents[3]
    with (root/'build/rf-gpu.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        gpu=primary()
        hw=next((gpu/'hwmon').glob('hwmon*'))
        guard=Guard()
        guard.sample(*read_sample(gpu,hw))
        until=time.monotonic()+585
        child=subprocess.Popen(args,start_new_session=True,env=dict(os.environ,ROCR_VISIBLE_DEVICES=hip_id(),HIP_VISIBLE_DEVICES='0'))
        try:
            while True:
                guard.sample(*read_sample(gpu,hw))
                if time.monotonic()>=until:raise TimeoutError('Workstation limit')
                try:return child.wait(timeout=.1)
                except subprocess.TimeoutExpired:continue
        finally:
            if child.returncode is None:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                child.wait()
            print(json.dumps(guard.summary()),file=sys.stderr)


if __name__=='__main__':sys.exit(run(sys.argv[1:]))
