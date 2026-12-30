#!/bin/bash
# Run as your normal user. No system installs or permission changes.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
usage() {
    cat <<'EOF'
Radeon Foundry • Linux x86_64 • RX 9070 XT
Usage: ./setup.sh MODEL [--plan|--verify|--yes]
       ./setup.sh downloads [--files] [SELECTION] [--plan|--verify]
Models: qwen4 inkling gemma qwen38 compact glimmer all
Individual reference models (excluded from all): smol qwen05 qwen17
--plan    Print sources without downloading anything
--verify  Check cached archives and model files against the manifests
--yes     Approve all download and build steps for the selected model(s)
Without a flag each installation stage asks permission. Read README.md first.
EOF
}
die() { echo "$*" >&2; exit 1; }
case ${1:-} in
    downloads) shift; exec "${PYTHON:-python3}" -B downloads.py "$@" ;;
    smol|qwen05|qwen17) target=$1 ;;
    ''|-h|--help) usage; exit 0 ;;
    qwen4|inkling|gemma|qwen38|compact|glimmer|all) target=$1 ;;
    *) usage; exit 2 ;;
esac
(( $# <= 2 )) || exit 2
case ${2:-} in
    --plan|--verify)
        case $target in
            smol|qwen05|qwen17)
                if [[ -x build/nemo-hip/bin/llama-server ]]; then
                    echo 'Using existing build/nemo-hip/bin/llama-server; checking model files only.'
                    exec "${PYTHON:-python3}" -B downloads.py "$target" "$2"
                fi ;;
        esac
        exec "${PYTHON:-python3}" -B fetch.py "$target" "${2#--}" ;;
    --yes|'') mode=${2:-ask} ;;
    *) usage; exit 2 ;;
esac
confirm() {
    echo; echo "$1"
    if [[ $mode != --yes ]]; then
        read -r -p 'Proceed? [y/N] ' answer || exit 1
        [[ $answer == y || $answer == Y ]] || die 'Stopped. Run the same command to resume.'
    fi
}
selected() { [[ $target == all || $target == "$1" ]]; }
reference=false
case $target in
    smol|qwen05|qwen17)
        reference=true
        if [[ -x build/nemo-hip/bin/llama-server ]]; then
            (( EUID != 0 )) || die 'Run setup without sudo.'
            confirm "Reuse the local HIP server and fetch only $target? Check the model terms with ./setup.sh $target --plan."
            "${PYTHON:-python3}" -B fetch.py "$target" models
            echo "Ready: ./run.sh $target"
            exit 0
        fi ;;
esac
echo '1/5 Checking the host and permissions'
(( EUID != 0 )) || die 'Run setup as a normal user, without sudo.'
[[ $(uname -sm) == 'Linux x86_64' && $PWD != *[[:space:]]* && -w . ]] || die 'Use a writable Linux x86_64 checkout without spaces.'
py=${PYTHON:-python3.12}
for cmd in "$py" curl make gcc g++ patch; do command -v "$cmd" >/dev/null || die "Missing $cmd; see README.md prerequisites."; done
"$py" -c 'import sys,venv; assert sys.version_info[:2] == (3,12), "Set PYTHON to Python 3.12"'
[[ -r /dev/kfd && -w /dev/kfd ]] || die 'Need /dev/kfd read/write access. See README.md.'
"$py" -B - <<'PY'
from gpu_devices import primary
import os, pathlib
gpu=primary()
print('PCI:', gpu.name)
if not any(os.access(pathlib.Path('/dev/dri')/p.name,os.R_OK|os.W_OK) for p in (gpu/'drm').glob('renderD*')):
    raise SystemExit('Missing GPU render-node permissions; see README.md.')
PY
ROCR_VISIBLE_DEVICES=$("$py" -B gpu_devices.py --hip)
export ROCR_VISIBLE_DEVICES
df -h .
echo "Selection: $target. Review ./setup.sh $target --plan, storage and upstream terms before agreeing."
confirm '2/5 Download Python dependencies from PyPI and, for source builds, the AMD ROCm SDK. Install in tools/.'
mkdir -p build logs tools models src .cache
export PIP_CACHE_DIR="$PWD/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1
venv() { [[ -x tools/$1/bin/python ]] || "$py" -m venv "tools/$1"; }
venv native-python
python_bin=$PWD/tools/native-python/bin/python
"$python_bin" -m pip install -r native-python.txt
if [[ $target != qwen38 ]]; then
    venv hip
    tools/hip/bin/python -m pip install setuptools==78.1.0 wheel packaging
    tools/hip/bin/python -m pip install --no-build-isolation --index-url https://rocm.nightlies.amd.com/v2/gfx120X-all/ 'rocm[libraries,devel]==7.14.0a20260612'
    tools/hip/bin/rocm-sdk init
    if [[ ! -x tools/python/bin/ninja || ! -x tools/python/cmake/data/bin/cmake ]]; then
        "$python_bin" -m pip install --target tools/python cmake==3.31.10 ninja==1.13.2
    fi
fi
export PATH="$PWD/tools/native-python/bin:$PWD/tools/python/cmake/data/bin:$PWD/tools/python/bin:$PWD/tools/hip/bin:$PATH"
export PYTHONPATH="$PWD/tools/python"
confirm '3/5 Download and verify selected GitHub sources and/or the Strata release. Extract to src/ and build/.'
"$python_bin" fetch.py "$target" engines
if selected glimmer; then
    confirm 'Glimmer: install the isolated PyTorch ROCm stack from PyPI and download.pytorch.org.'
    venv glimmer
    # Ignore tools/python so pip installs Ninja into the EXL3 environment itself.
    tools/glimmer/bin/python -I -m pip install -r glimmer.txt
    tools/glimmer/bin/python -I -m pip install --index-url https://download.pytorch.org/whl/rocm7.2 -r src/exl3-rdna4-recipes-*/setup/requirements-torch.txt
    tools/glimmer/bin/python -I -m pip check
fi
confirm '4/5 Download selected Hugging Face weights under models/. Qwen3.8 also runs the Strata MTP range downloader. Proceed only if you accept the applicable model terms.'
"$python_bin" fetch.py "$target" models
if selected qwen38; then
    "$python_bin" src/strata-current/terminal/tools/mtp_fetch.py fetch --out models/qwen38/mtp
fi
confirm '5/5 Run downloaded build and conversion code locally. This can take a long time.'
if selected gemma || selected inkling || "$reference"; then bash build-llama; fi
if selected gemma; then "$python_bin" build-rdna4-mmvq.py moe; fi
if selected qwen4; then bash build-caldera; fi
if selected inkling; then bash build-ie-eval; fi
if selected compact; then
    bash compile-native
    "$python_bin" src/strata-current/terminal/tools/nemochonk_tokenizer.py --dir models/compact/tokenizer --out build/tekken
fi
if selected qwen38; then
    [[ -x build/qwen38-engine/strata && -x build/qwen38-engine/strata-vision ]] || die 'Missing Strata executables'
    [[ -f models/qwen38/.model-ready ]] || bash prepare-qwen38 model
    [[ -f models/qwen38/.mtp-ready ]] || bash prepare-qwen38 mtp
fi
if selected glimmer; then bash build-glimmer; fi
echo 'Setup complete. Start one server with ./run.sh MODEL (see README.md).'
