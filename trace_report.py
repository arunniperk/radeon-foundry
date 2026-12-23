"""Rank rocprofv3 kernel CSV dispatches; report copy events separately."""
import argparse
import csv
import json
from pathlib import Path


def covered_ns(intervals):
    end = total = 0
    for left, right in sorted(intervals):
        total += max(0, right - max(left, end))
        end = max(end, right)
    return total


def summarize(path, marker=None, first=0, stop=None):
    if first < 0 or (stop is not None and stop <= first):
        raise ValueError('Expected a nonempty, nonnegative dispatch range')
    groups = {}
    peaks = {}
    dispatches, transfers = [], []
    start = end = None
    with path.open(newline='') as stream:
        for index, row in enumerate(csv.DictReader(stream)):
            if stop is not None and index >= stop:
                break
            if index < first:
                continue
            name = row['Kernel_Name']
            if start is None and marker and marker not in name:
                continue
            a, b = int(row['Start_Timestamp']), int(row['End_Timestamp'])
            if b < a:
                raise ValueError('Invalid kernel interval')
            dispatches.append((a, b))
            start = a if start is None else min(start, a)
            end = b if end is None else max(end, b)
            geometry = tuple(int(row.get(f'{dim}_Size_{axis}', 1))
                             for dim in ('Workgroup', 'Grid') for axis in 'XYZ')
            key = (name, geometry, row['VGPR_Count'], row['LDS_Block_Size'], row['Scratch_Size'])
            groups.setdefault(key, []).append(b-a)
            if key not in peaks or b-a > peaks[key][0]:
                peaks[key] = (b-a, index)
    total = sum(map(sum, groups.values()))
    if not total:
        raise ValueError('No timed kernel dispatches matching this selection')
    kernels = []
    families = {}
    for key, durations in sorted(groups.items(), key=lambda item: -sum(item[1])):
        name, geometry, vgpr, lds, scratch = key
        calls, ns = len(durations), sum(durations)
        # Group plain demangled kernel names across templates and launch sizes.
        # Preserve namespace qualifiers to avoid merging unrelated implementations.
        family = name.replace('(anonymous namespace)::', '').split('(')[0].split('<')[0].removeprefix('void ')
        group = families.setdefault(family, dict(name=family, calls=0, ns=0, variants=0))
        group['calls'] += calls
        group['ns'] += ns
        group['variants'] += 1
        durations.sort()
        kernels.append(dict(name=name, calls=calls, block_x=geometry[0], grid_x=geometry[3],
                            block=geometry[:3], grid=geometry[3:],
                            p50_ns=durations[(calls-1)//2], p95_ns=durations[(95*calls-1)//100],
                            max_ns=peaks[key][0], max_dispatch_index=peaks[key][1],
                            vgpr=int(vgpr), lds=int(lds), scratch=int(scratch),
                            ms=round(ns/1e6, 3), share_pct=round(100*ns/total, 3)))
    ranking = sorted(families.values(), key=lambda group: -group['ns'])
    for group in ranking:
        group['share_pct'] = round(100*group['ns']/total, 3)
    copies = {}
    copy_path = path.with_name(path.name.removesuffix('kernel_trace.csv')+'memory_copy_trace.csv')
    if copy_path.exists():
        with copy_path.open(newline='') as stream:
            for row in csv.DictReader(stream):
                a, b = int(row['Start_Timestamp']), int(row['End_Timestamp'])
                if b < a:
                    raise ValueError('Invalid copy interval')
                if start <= a and b <= end:
                    transfers.append((a, b))
                    item = copies.setdefault(row['Direction'], dict(calls=0, ns=0))
                    item['calls'] += 1
                    item['ns'] += b-a
    kernel_ns = covered_ns(dispatches)
    copy_ns = covered_ns(transfers)
    overlap = kernel_ns + copy_ns - covered_ns(dispatches + transfers)
    return dict(from_kernel=marker, first=first, stop=stop, dispatch_count=len(dispatches),
                span_ms=(end-start)/1e6, summed_kernel_ms=total/1e6,
                kernel_union_ns=kernel_ns, copy_union_ns=copy_ns if copy_path.exists() else None,
                copy_kernel_overlap_ns=overlap if copy_path.exists() else None,
                copies=copies if copy_path.exists() else None, families=ranking, kernels=kernels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--first', type=int, default=0, help='First CSV dispatch index (zero-based, before marker search)')
    parser.add_argument('--stop', type=int, help='Exclusive CSV dispatch index')
    parser.add_argument('--from-kernel', help='Start at first dispatch containing this substring, in file order')
    args = parser.parse_args()
    print(json.dumps(summarize(args.trace, args.from_kernel, args.first, args.stop), indent=2))
