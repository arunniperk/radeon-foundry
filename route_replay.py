"""Compare fixed Compact placements using only completed requests for training."""
import argparse
from collections import Counter
import json


def place(counts, sizes, budget, policy):
    layers=len(sizes)//512
    free=[budget//layers]*layers if policy=='uniform' else [budget]
    def score(i):
        return counts[i]/sizes[i] if policy=='reuse_per_byte' else counts[i]
    chosen=set()
    for i in sorted(counts,key=lambda i:(-score(i),i)):
        j=i//512 if policy=='uniform' else 0
        if sizes[i]<=free[j]:
            free[j]-=sizes[i]
            chosen.add(i)
    return chosen


def replay(lines,budget,profile=None):
    sizes=list(map(int,next(lines).split()))
    if not sizes or len(sizes)%512: raise ValueError('Invalid expert sizes')
    totals={name:Counter() for name in ('uniform','frequency','reuse_per_byte','recorded')}
    history=Counter()
    requests=0
    for line in lines:
        if line.strip()=='request':
            requests+=1
            placements={name:place(history,sizes,budget,name) for name in totals if name!='recorded'}
            continue
        layer,rows,*data=map(int,line.split())
        if not requests or not 0<=layer<len(sizes)//512 or not 1<=rows<=8 or len(data)<=16:
            raise ValueError('Invalid layer record')
        for e in set(data[16:]):
            if not 0<=e<512: raise ValueError('Invalid expert')
            i=layer*512+e
            if sizes[i]<=0: raise ValueError('Missing size')
            history[i]+=1
            if requests==1: continue
            for name,total in totals.items():
                resident=(data[e//32]>>(e%32))&1 if name=='recorded' else i in placements[name]
                total.update(accesses=1,misses=int(not resident),missing_bytes=0 if resident else sizes[i])
    if requests<2: raise ValueError('Need training and evaluation requests')
    if profile:
        with open(profile,'x') as out:
            for i,size in enumerate(sizes): print(size,history[i],file=out)
    return dict(requests_scored=requests-1,static_budget_bytes=budget,policies=totals)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace')
    parser.add_argument('--mib',type=int,required=True)
    parser.add_argument('--export-histogram',help='Write size/count pairs for a future run; never overwrite')
    args=parser.parse_args()
    with open(args.trace) as f: print(json.dumps(replay(f,args.mib*2**20,args.export_histogram),indent=2))
