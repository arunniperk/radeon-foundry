"""Private overlay for greedy speculative verification, pinned generator only."""
import hashlib
import shutil

ANCHOR = '                staged = []\n                for i in range(W):\n                    sampled = job.receive_logits(job_logits[:, i:i + 1, :])'
BODY = '''                from .sampler.custom import CustomSampler, SS_Fused
                s = job.sampler
                if (W > 1 and job.new_tokens >= 1 and job.device_logit_mask is None
                    and not job.return_probs and not job.return_top_tokens
                    and type(s) is CustomSampler and s.fused_only and len(s.steps) == 1
                    and type(s.steps[0]) is SS_Fused and s.steps[0].mode == SS_Fused.MODE_GREEDY):
                    proposed = job.receive_logits(job_logits)[0].view(1, W)
                    n = getattr(self, '_rf_blocks', 0)
                    if n < 32:
                        job.rng.setstate(rng_state)
                        reference = torch.cat([job.receive_logits(job_logits[:, i:i+1, :])[0].view(1, 1)
                                               for i in range(W)], dim=1)
                        if not torch.equal(proposed, reference):
                            raise RuntimeError('RF_BLOCK05 greedy token mismatch')
                    else:
                        for _ in range(W - 1): job.rng.randint(0, (1<<32)-1)
                    self._rf_blocks = n + 1
                    if n == 31 or n % 1024 == 1023:
                        print('RF_BLOCK05 checked=32 blocks=', n + 1, flush=True)
                    pinned_w[r:r+1, :W].copy_(proposed, non_blocking=True)
                    staged_jobs[id(job)] = ([((pinned_w[r:r+1, i:i+1], None, None, None), False)
                                             for i in range(W)], rng_state)
                    continue
'''


def overlay(source, dest):
    rel = 'exllamav3/generator/generator.py'
    raw = (source / rel).read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'f3f3772c06f375dff97ae7f93cb4fd21248c9d1d88ff3346d9fbfc0c9a6ce3db' or raw.decode().count(ANCHOR) != 1:
        raise ValueError('Unknown generator revision')
    text = raw.decode().replace(ANCHOR, BODY + ANCHOR)
    compile(text, str(dest / rel), 'exec')
    shutil.copytree(source / 'exllamav3', dest / 'exllamav3', ignore=shutil.ignore_patterns('__pycache__'))
    (dest / rel).write_text(text)
    return dest
