"""Profile B fixed-prompt capacity comparison. Keep production caches untouched."""
import argparse,fcntl,json,tempfile,time
from kvmem_probe import LAB,ROOT,run
from desktop_policy import SSD

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spill',action='store_true')
    parser.add_argument('--reverse',action='store_true')
    parser.add_argument('--window',action='store_true')
    parser.add_argument('--decode',action='store_true')
    args=parser.parse_args()
    # Stock CLI allocates full SWA, which failed at 64K on this 16 GiB board.
    pairs=[(32,0)]+[(k,4096) for k in (32,64,128,256)]
    if args.reverse:pairs.reverse()
    if args.window:pairs=[(k,0) for k in (32,64,128,256,256,128,64,32)]
    if args.decode:pairs=[(32,b) for b in (0,4096,4096,0)]
    target=LAB/f'matrix-{time.time_ns()}.jsonl'
    print(target,flush=True)
    with (ROOT/'build/rf-gpu.lock').open('a') as lock,target.open('x') as evidence:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def record(row):
            if not args.decode and row['STAGE_prefill_n']!=24052:raise ValueError('Prompt mismatch')
            print(json.dumps(row),file=evidence,flush=True)
        if args.spill:
            if not SSD.is_mount():raise ValueError('Dedicated SSD not mounted')
            with tempfile.TemporaryDirectory(dir=SSD,prefix='rf-synthetic-') as temp:
                record(run(4096,4800,32768,temp))
        else:
            for k,b in pairs:record(run(b,4800,k*1024,window=(args.window or args.decode) and not b,decode=args.decode))
if __name__=='__main__':main()
