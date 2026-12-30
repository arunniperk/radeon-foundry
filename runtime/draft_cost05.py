"""Isolated single-session draft-window calibration. Never alters acceptance."""
import math


class WindowCost:
    def __init__(self, ceiling, scale=1.0):
        self.ceiling=ceiling
        self.scale=scale
        self.samples={}
        self.rounds=0

    def observe(self, width, elapsed):
        if not 0 <= width <= self.ceiling or not 0 < elapsed < 0.5:
            return
        count,mean=self.samples.get(width,(0,elapsed))
        # A cold dispatch (e.g. JIT) cannot dominate later rounds indefinitely.
        self.samples[width]=(count+1,mean+(elapsed-mean)/min(count+1,32))

    def choose(self, estimates):
        n=len(estimates)
        if n<2 or n>self.ceiling or not all(math.isfinite(p) and 0<=p<=1 for p in estimates):
            return n
        self.rounds+=1
        sizes=sorted({1,n,(n+1)//2,3*n//4})
        if self.rounds<=32 or self.rounds%32==0:
            return sizes[((self.rounds-1) if self.rounds<=32 else self.rounds//32)%len(sizes)]
        if any(self.samples.get(i,(0,))[0]<4 for i in sizes):
            return sizes[self.rounds%len(sizes)]
        base=self.samples[1][1]
        expected,reach,best,result=1.,1.,0.,n
        for width,p in enumerate(estimates,1):
            reach*=p
            expected+=reach
            if width in sizes:
                cost=base+self.scale*max(0.,self.samples[width][1]-base)
                if expected/cost>best:
                    best,result=expected/cost,width
        return result


def transform(text,scale):
    if scale not in (0.5,1.0,1.5):raise ValueError('Unknown cost scale')
    def replace(before,after):
        nonlocal text
        if text.count(before)!=1:raise ValueError('Incompatible generator: '+before)
        text=text.replace(before,after)
    replace('        self.draft_calibrator = None',f'''        from .draft_cost05 import WindowCost
        self.rf_window = WindowCost(self.num_draft_tokens, {scale})
        self.draft_calibrator = None''')
    replace('            round_start = None','            rf_begin = time.perf_counter()\n            round_start = None')
    line='            self.iterate_gen(results, draft_tokens)'
    replace(line,line+'''
            if draft_tokens is not None and draft_tokens.shape[0] == 1:
                self.rf_window.observe(draft_tokens.shape[-1], time.perf_counter()-rf_begin)
                if self.rf_window.rounds and self.rf_window.rounds % 128 == 0:
                    print('RF_WINDOW', self.rf_window.rounds, self.rf_window.samples, flush=True)''')
    line='            w_used = max(cal.reach_cut(row) for row in conf[:, :window].tolist())'
    replace(line,'''            if batch_size == 1:
                w_used = self.rf_window.choose([cal.estimate(s) for s in conf[0, :window].tolist()])
            else:
    '''+line)
    return text


def overlay(source,dest,scale):
    import hashlib,shutil
    from pathlib import Path
    module=Path('exllamav3/generator/generator.py')
    raw=(source/module).read_bytes()
    if hashlib.sha256(raw).hexdigest()!='f3f3772c06f375dff97ae7f93cb4fd21248c9d1d88ff3346d9fbfc0c9a6ce3db':
        raise ValueError('Unknown generator revision')
    new=transform(raw.decode(),scale)
    compile(new,str(dest/module),'exec')
    shutil.copytree(source/'exllamav3',dest/'exllamav3',ignore=shutil.ignore_patterns('__pycache__'))
    (dest/module).write_text(new)
    shutil.copyfile(__file__,(dest/module).with_name('draft_cost05.py'))
    return dest
