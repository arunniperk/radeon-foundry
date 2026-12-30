#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
bin=$PWD/build/nemo-hip/bin
sdk=$PWD/tools/hip/lib/python3.13/site-packages/_rocm_sdk_devel
inc=$PWD/src/llama.cpp-18e1bd7e513971330432b4d0f5b217cf5237dbc1/ggml/include
base=$PWD/build/rf-core/runtime/mmcut
out=$PWD/Profiles/C/mmcut
mkdir -p "$out"
export TMPDIR=$out
export LD_LIBRARY_PATH="$bin:$sdk/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
flags=(-std=c++17 -O3 -Wall -Wextra -I"$inc" -L"$bin" -L"$sdk/lib" -Wl,-rpath,"$bin:$sdk/lib")
case ${1:-} in
  build)
    g++ "${flags[@]}" -isystem "$sdk/include" -D__HIP_PLATFORM_AMD__ -rdynamic "$base.cpp" -lggml-hip -lggml-base -lamdhip64 -ldl -o "$base"
    g++ "${flags[@]}" -DCPU_ONLY "$base.cpp" -lggml-base -o "$base-cpu"
    "$base-cpu" ;;
  run)
    export GGML_CUDA_DISABLE_GRAPHS=1
    "$base" 2> >(tee "$out/summary.log" >&2) | tee "$out/timings.csv" ;;
  *) echo 'usage: bash build/rf-core/runtime/mmcut.sh build|run' >&2; exit 2 ;;
esac
