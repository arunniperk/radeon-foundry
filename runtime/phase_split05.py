"""Isolated Muse attention scheduling by KV head count. Only for the tested pair."""
import hashlib
import shutil

ATT='exllamav3/modules/attention_fn/bc_attn.py'
TARGET='        target = decode_split_target(_get_sm_count(self.device), q_len)'
SLOT='        self.bc.configure_slot(\n            bsz, q_len, regime,'
MODES=('2-2','1-2','4-2','8-2','2-4')


def transform(att,mode):
    if mode not in MODES or att.count(TARGET)!=1 or att.count(SLOT)!=1:
        raise ValueError('Unexpected attention implementation or schedule')
    draft,verify=map(int,mode.split('-'))
    dispatch=f'''        if q_len == 16 and self.num_q_heads == 32 and self.head_dim == 128 and kvh in (2,8):
            target = _get_sm_count(self.device) * ({draft} if kvh == 8 else {verify})
        else:
    '''+TARGET
    marker=f'''        if q_len == 16 and qh == 32 and hd == 128 and kvh in (2,8):
            print('RF_PHASE05', 'draft' if kvh == 8 else 'verify', '{mode}', 'kvh', kvh, 'programs', programs, 'splits', splits_cap, flush=True)
'''
    return att.replace(TARGET,dispatch).replace(SLOT,marker+SLOT)


def overlay(source,dest,mode):
    raw=(source/ATT).read_bytes()
    if hashlib.sha256(raw).hexdigest()!='75a7c85b3b9c0a369d1d67b6b7df0b9d1d2424385b9fd4c3c3f1150f09888f4b':
        raise ValueError('Unrecognized attention source')
    text=transform(raw.decode(),mode)
    compile(text,str(dest/ATT),'exec')
    shutil.copytree(source/'exllamav3',dest/'exllamav3',ignore=shutil.ignore_patterns('__pycache__'))
    (dest/ATT).write_text(text)
    return dest
