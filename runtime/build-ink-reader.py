"""Build a separate opt-in threaded Linux reader for the pinned SaloQT runtime."""
from pathlib import Path
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parent
engine=root/'build/rdna4-amd-infer-48cd5b2c4e0cc53e7346201190dbc90d6caebe8d/engine'
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    work=Path(tmp)/'engine'
    shutil.copytree(engine,work,ignore=shutil.ignore_patterns('build'))
    source=work/'src/gen.c'
    code=source.read_text()
    start=code.index('static void dc_rd_start(',code.index('static void dc_rd_start(')+1)
    end=code.index('static int dc_rd_wait(',start)
    tail=code.index('#endif',end)
    mark=code.index('typedef struct { /* reads of one file')
    head=code[:mark]+'#include <pthread.h>\n'+code[mark:start].replace('  int ok;', '''  int ok;
  pthread_t worker;
  int active;
  dcache *owner;
  char filename[1200];
  char *buffer;
  size_t length;''',1)
    reader=code[start:end].replace('dc_rd_start(', 'rf_read(')
    source.write_text(head+reader+'''
static void *rf_job(void *ptr) {
  dc_rd *r = ptr;
  rf_read(r->owner, r, r->filename, r->buffer, r->length);
  return NULL;
}
static void dc_rd_start(dcache *d, dc_rd *r, const char *path, char *dst, size_t len) {
  r->active = 0;
  if (len >= 262144 && strlen(path) < sizeof r->filename) {
    r->owner = d;
    r->buffer = dst;
    r->length = len;
    memcpy(r->filename, path, strlen(path)+1);
    if (!pthread_create(&r->worker, NULL, rf_job, r)) {
      r->active = 1;
      return;
    }
  }
  rf_read(d, r, path, dst, len);
}
static int dc_rd_wait(dcache *d, dc_rd *r) {
  (void)d;
  if (r->active && pthread_join(r->worker, NULL)) abort();
  r->active = 0;
  return r->ok;
}
'''+code[tail:])
    subprocess.run(['make','-j4','build/ie-serve'],cwd=work,check=True)
    (work/'build/ie-serve').replace(engine/'build/ie-serve-threaded')
