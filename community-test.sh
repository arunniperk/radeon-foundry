#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ ${1:-} == hardware && $# == 1 ]]; then exec bash detect-amd.sh; fi
if [[ $# == 0 && -t 0 ]]; then
    cat <<'MENU'
Radeon Foundry · Community benchmark
0 Hardware only   no download
1 Quick           SmolLM2 135M     105 MB
2 Basic           Qwen2.5 0.5B     491 MB
3 Standard        Qwen3 1.7B      1.28 GB
4 Extended        Qwen3 1.7B      10 launches
5 Optimized       Compare profiles for current memory
6 Stability       Profile comparison + 15 minutes
Sizes exclude engine dependencies. Results stay local.
MENU
    read -r -p 'Select 0–6 (Enter to exit): ' choice
    case $choice in
        0) exec bash detect-amd.sh ;;
        1) set -- quick ;;
        2) set -- basic ;;
        3) set -- standard ;;
        4) set -- extended ;;
        5) set -- optimized ;;
        6) set -- stability ;;
        '') exit 0 ;;
        *) exit 2 ;;
    esac
fi
exec "${PYTHON:-python3}" -B community_test.py "$@"
