"""Read-only Linux storage probe. Results include Python and filesystem overhead."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import mmap
import os
from pathlib import Path
import random
import statistics
import time


def measure(path, mode, size, workers, random_access):
    flags = os.O_RDONLY | (os.O_DIRECT if mode == 'direct' else 0)
    fd = os.open(path, flags)
    mapping = None
    try:
        blocks = os.fstat(fd).st_size // size
        if not blocks:
            raise ValueError('File must be at least 1 MiB')
        if mode == 'mmap':
            mapping = mmap.mmap(fd, 0, access=mmap.ACCESS_READ)
        count = min(blocks, 4096, (512 << 20) // size)
        indices = random.Random(42).sample(range(blocks), count) if random_access else range(count)

        def reader(worker):
            times = []
            with mmap.mmap(-1, size) as buf:
                buf[:] = bytes(size)
                for index in indices[worker::workers]:
                    offset = index * size
                    start = time.perf_counter_ns()
                    if mapping is None:
                        if os.preadv(fd, [buf], offset) != size:
                            raise OSError('Short read')
                    else:
                        buf[:] = memoryview(mapping)[offset:offset + size]
                    times.append((time.perf_counter_ns() - start) / 1000)
            return times

        start = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            times = sorted(t for batch in pool.map(reader, range(workers)) for t in batch)
        elapsed = time.perf_counter() - start
        return dict(file=str(path), mode=mode, KiB=size // 1024, readers=workers,
                    pattern='random' if random_access else 'sequential', reads=count,
                    MiB_s=round(size * count / elapsed / 2**20, 1),
                    median_us=round(statistics.median(times), 1), p95_us=round(times[int(count * .95)], 1))
    finally:
        if mapping is not None:
            mapping.close()
        os.close(fd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    args = parser.parse_args()
    for path in args.files:
        if not path.is_file() or path.stat().st_size < 2**20:
            parser.error('Use a regular model file of at least 1 MiB')
    for mode in ('direct', 'buffered', 'mmap'):
        for size in (4096, 65536, 1048576):
            for random_access in (False, True):
                for workers in (1, 4):
                    for path in args.files:
                        print(json.dumps(measure(path, mode, size, workers, random_access)), flush=True)
