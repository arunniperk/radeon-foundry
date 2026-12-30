"""Delay draft readback only through CPU metadata preparation for one fixed Muse job."""
import hashlib
import shutil

GEN='exllamav3/generator/generator.py'
COPY='''        self.draft_ids_pinned[:batch_size, :window].copy_(new_ids[:batch_size, :window])
        self._check_moe_cpu_healthy(self.draft_model)
        return self.draft_ids_pinned[:, :window]'''
STAGE='        ext.generator_stage_decode(\n            arena[0], max_pages_batch, seq_bi, seq_kvp, seq_rope, batch_ids, dec_ids, dec_pages, dec_offsets'
START='''        if (batch_size == 1 and window == 15 and not self.hybrid_draft_tokens
            and self.draft_calibrator is None and len(self.active_jobs) == 1
            and len(self.active_jobs[0].sequences) == 1 and new_ids.is_cuda
            and self.draft_ids_pinned.is_pinned() and torch.cuda.device_count() == 1):
            if not hasattr(self, '_rf_event'):
                self._rf_event = torch.cuda.Event()
                self._rf_stats = [0, 0., 0.]
            buf = self.draft_ids_pinned[:1, :window]
            src = new_ids[:1, :window]
            buf.copy_(src, non_blocking=True)
            self._rf_event.record(torch.cuda.current_stream(src.device))
            self._rf_pending = (time.perf_counter(), src, buf)
            return buf
'''
WAIT='''        if getattr(self, '_rf_pending', None) is not None:
            started, src, buf = self._rf_pending
            before = time.perf_counter()
            self._rf_event.synchronize()
            after = time.perf_counter()
            self._rf_pending = None
            self._check_moe_cpu_healthy(self.draft_model)
            count, prep, wait = self._rf_stats
            if count < 32 and not torch.equal(buf, src.cpu()):
                raise RuntimeError('RF_WAIT05 ID mismatch')
            if count >= 32:
                prep += before - started
                wait += after - before
            count += 1
            if count % 1024 == 0:
                print('RF_WAIT05', count, 'prep_us', round(prep*1e6/(count-32), 2), 'wait_us', round(wait*1e6/(count-32), 2), flush=True)
            self._rf_stats = [count, prep, wait]
'''

def transform(text):
    if '_rf_pending' in text or text.count(COPY)!=1 or text.count(STAGE)!=1:
        raise ValueError('Generator revision mismatch')
    return text.replace(COPY,START+COPY).replace(STAGE,WAIT+STAGE)

def overlay(source,dest):
    raw=(source/GEN).read_bytes()
    if hashlib.sha256(raw).hexdigest()!='f3f3772c06f375dff97ae7f93cb4fd21248c9d1d88ff3346d9fbfc0c9a6ce3db':
        raise ValueError('Unknown generator')
    text=transform(raw.decode())
    compile(text,str(dest/GEN),'exec')
    shutil.copytree(source/'exllamav3',dest/'exllamav3',ignore=shutil.ignore_patterns('__pycache__'))
    (dest/GEN).write_text(text)
    return dest
