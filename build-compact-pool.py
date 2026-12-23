"""Build an isolated NCX variant for larger MTP prefill chunks."""
from pathlib import Path
import shutil
import subprocess


def patch(text):
    edits = [
        ('(mtp_live || has_img) ? tmax', 'has_img ? tmax'),
        ('if (T > 1) mtp_kv_only(e, ids.data() + o + 1, e.d_final_h, T - 1);',
         '''for (int i = 0; i < T - 1; i += tmax) {
                    // The draft workspace remains sized for the original tmax.
                    mtp_kv_only(e, ids.data() + o + 1 + i, e.d_final_h + (size_t)i * H, std::min(tmax, T - 1 - i));
                }'''),
        ('        const double pp_ms = (now_s() - t0) * 1000.0;',
         '''        if (mtp_live && e.pp_on) e.pp_end();
        const double pp_ms = (now_s() - t0) * 1000.0;''')]
    for before, after in edits:
        if text.count(before) != 1:
            raise ValueError('Incompatible NCX prefill implementation')
        text = text.replace(before, after)
    return text


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    src = root / 'src/strata-current/engine'
    dst = root / 'build/pool-src'
    relative = Path('src/nemochonk/ncx/ncx_serve.inc')
    edited = patch((src / relative).read_text())
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    (dst / relative).write_text(edited)
    subprocess.run(['bash', 'compile-native', 'pool'], cwd=root, check=True)
