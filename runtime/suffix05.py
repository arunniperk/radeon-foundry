"""Measure request-local suffix speculation on top of Mistral MTP1."""
import hashlib
import shutil
from pathlib import Path

WIDTHS=('0','4','8')
REL=Path('exllamav3/generator/generator.py')


def configure(text,width):
    if width not in WIDTHS or text.count('\ndraft_model:\n')!=1 or 'hybrid_draft_tokens:' in text:
        raise ValueError('Unexpected draft configuration')
    return text.replace('\ndraft_model:\n',f'\ndraft_model:\n  hybrid_draft_tokens: {width}\n')


def overlay(source,dest):
    raw=(source/REL).read_bytes()
    anchor='        self.hybrid_rounds += 1\n'
    if hashlib.sha256(raw).hexdigest()!='f3f3772c06f375dff97ae7f93cb4fd21248c9d1d88ff3346d9fbfc0c9a6ce3db' or raw.decode().count(anchor)!=1:
        raise ValueError('Unknown hybrid generator')
    text=raw.decode().replace(anchor,anchor+'''        if self.hybrid_rounds == 1 or self.hybrid_rounds % 100 == 0:
            print('RF_SUFFIX05', H, self.hybrid_rounds, flush=True)
''')
    compile(text,str(dest/REL),'exec')
    shutil.copytree(source/'exllamav3',dest/'exllamav3',ignore=shutil.ignore_patterns('__pycache__'))
    (dest/REL).write_text(text)
    return dest
