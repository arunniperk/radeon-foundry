"""python3 -B -m unittest test_cpu_expert05 (standalone CPU kernels only)."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import cpu_expert05 as cpu


DRIVER = r'''
#include "moe_mul1_common.h"
#include <cstdio>
using namespace exl3_moe_cpu;
int main() {
    unsigned seed = 123;
    auto draw = [&]() { seed = seed * 1664525u + 1013904223u; return seed >> 16; };
    for (int k : {64, 128, 1024, 4096})
    for (int rows : {1, 2})
    for (int hb : {0, 1})
    for (int bits = 1; bits <= 3; ++bits) {
        std::vector<uint16_t> w(k / 16 * 8 * tile_u16(bits, hb));
        for (auto& elem : w) elem = draw();
        MoeCpuMatrix mat{w.data(), nullptr, nullptr, nullptr, k, 128, bits, hb, 2};
        std::vector<int32_t> x(rows * k / 2);
        PreparedIn in{};
        in.splat_pair = x.data();
        in.rows = rows;
        for (int i = 0; i < rows; ++i) {
            in.q[i] = .037f * (i + 1);
            for (int j = 0; j < k / 2; ++j) {
                int a = int(draw() % 255) - 127, b = int(draw() % 255) - 127;
                in.sum_x8[i] += a + b;
                x[i*k/2+j] = uint16_t(a) | (unsigned(b) << 16);
            }
        }
        float out[256]{};
        run_tiles_avx2(mat, in, out, rows, 0, 8, nullptr);
        std::fwrite(out, sizeof(float), rows*128, stdout);
        if (!hb) {
            int32_t raw[256]{};
            KSlice ks{k/32, k/16, 0, raw};
            run_tiles_avx2(mat, in, out, rows, 0, 8, &ks);
            std::fwrite(raw, sizeof(int32_t), rows*128, stdout);
        }
    }
}
'''


class Expert(unittest.TestCase):
    def test_revision_guard(self):
        with self.assertRaises(ValueError):
            cpu.patched(b'unknown')
        with self.assertRaises(ValueError):
            cpu.overlay(cpu.SOURCE, cpu.SOURCE / 'build')

    @unittest.skipUnless((cpu.SOURCE / cpu.TEMP / cpu.CPU / cpu.OBJ).exists(), 'local proof objects required')
    def test_cpu_parity(self):
        if not {'avx2', 'fma', 'f16c'} <= set(Path('/proc/cpuinfo').read_text().split()):
            self.skipTest('AVX2/FMA/F16C required')
        with TemporaryDirectory(dir='/tmp/opencode') as tmp:
            work = Path(tmp)
            driver = work / 'driver.cpp'
            driver.write_text(DRIVER)
            obj = work / 'driver.o'
            subprocess.run([cpu.CXX, *cpu.FLAGS, '-c', driver, '-o', obj], check=True)

            def output(kernel):
                exe = work / 'check'
                subprocess.run([cpu.CXX, '-fuse-ld=bfd', obj, kernel, '-o', exe], check=True)
                return subprocess.check_output([exe])

            reference = output(cpu.SOURCE / cpu.TEMP / cpu.CPU / cpu.OBJ)
            self.assertEqual(len(reference), 4 * 3 * 9 * 128 * 4)
            self.assertTrue(any(reference))
            self.assertEqual(reference, output(cpu.compile_candidate(work)))


if __name__ == '__main__':
    unittest.main()
