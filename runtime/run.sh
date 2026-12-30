#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[[ $# == 1 ]] || { echo 'Usage: ./run.sh smol|qwen05|qwen17|qwen4|inkling|gemma|qwen38|compact|glimmer|bolt'; exit 2; }
scripts=$PWD
case $1 in
    smol|qwen05|qwen17)
        py=${PYTHON:-python3}
        if [[ -x tools/native-python/bin/python ]]; then py=tools/native-python/bin/python; fi
        exec "$py" -B reference.py "$1" ;;
esac
case $1 in qwen4|inkling|gemma|qwen38|compact|glimmer|bolt) ;; *) exit 2 ;; esac
if [[ $1 == bolt && ! -x build/nemo-hip/bin/llama-server ]]; then
    echo 'Bolt requires the local llama.cpp HIP build used by Gemma. See BOLT.md.' >&2; exit 1
fi
[[ -x tools/native-python/bin/python ]] || { echo "Run ./setup.sh $1 first"; exit 1; }
export PATH="$PWD/tools/native-python/bin:$PATH"
ROCR_VISIBLE_DEVICES=$(python3 "$scripts/gpu_devices.py" --hip)
export ROCR_VISIBLE_DEVICES
case $1 in
    bolt) exec python3 "$scripts/bolt.py" ;;
    inkling) exec python3 "$scripts/ie-bench.py" --serve "${INK_SPEC:-32:5:p0.7:t1:low}" ;;
    glimmer) exec python3 "$scripts/glimmer-bench.py" --serve "${GLIMMER_SPEC:-64:15:512:q6}" ;;
    compact)
        case ${COMPACT_ENGINE:-ncx} in
            ncx) ;;
            exl3)
                : "${RF_EXL_MOUNT:?Set RF_EXL_MOUNT to the mounted SSD containing the Compact EXL3 pack}"
                [[ -x tools/glimmer/bin/python ]] || { echo 'The Glimmer EXL3 runtime is required' >&2; exit 1; }
                export RF_EXL_PROFILE=compact RF_EXL_SWAP=${RF_EXL_SWAP:-1}
                exec python3 "$scripts/glimmer-bench.py" --serve "${COMPACT_EXL_SPEC:-128:0:1024:stock}" ;;
            *) echo 'COMPACT_ENGINE must be ncx or exl3' >&2; exit 2 ;;
        esac
        export NCX_POOL_HEAT=0 STRATA_COMPACT_GREEDY=1 NCX_EARLY=${NCX_EARLY:-1} NCX_SCRATCH_MAX=${NCX_SCRATCH_MAX:-64} CONTEXT=8192
        exec python3 "$scripts/native.py" compact-dmtp ;;
    qwen38) exec python3 "$scripts/qwen38.py" 32 "${DEPTH:-3}" ;;
    qwen4)
        export PYTHONPATH="$PWD/src/caldera-f2e975e75c55c5888cceed6604e79fa7086ad757"
        export HOME="$PWD/build/caldera/home"
        mkdir -p "$HOME"
        stq_opts=()
        if [[ -n ${RF_HOT:-} ]]; then
            [[ ${STQ_PROFILE:-off} == off && -f $RF_HOT && ! -L $RF_HOT ]] || exit 2
            stq_opts+=(--expert-profile "$RF_HOT")
        fi
        profile="$HOME/qwen4-stq-experts.bin"
        case ${STQ_PROFILE:-off} in
            off) ;;
            learn|use)
                if [[ -z ${STQ_RESERVE:-} ]]; then STQ_RESERVE=1536; fi
                if [[ $STQ_PROFILE == learn ]]; then
                    [[ ! -e $profile && ! -L $profile ]] || { echo "Move the existing profile before learning: $profile" >&2; exit 2; }
                    stq_opts+=(--expert-profile-save "$profile")
                else
                    [[ -f $profile && ! -L $profile && -s $profile ]] || { echo 'Learn a profile first with STQ_PROFILE=learn' >&2; exit 2; }
                    stq_opts+=(--expert-profile "$profile")
                fi ;;
            *) echo 'STQ_PROFILE must be off, learn or use' >&2; exit 2 ;;
        esac
        model="$PWD/models/Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt"
        if [[ -n ${STQ_OFFLOAD:-} ]]; then
            fallback=()
            if [[ ${STQ_FALLBACK:-0} == 1 ]]; then fallback=(--fallback); fi
            model=$(python3 offload.py "$STQ_OFFLOAD" "${fallback[@]}")
        fi
        # Limit temporary prompt buffers on long, high-entropy tool transcripts.
        case ${STQ_CTX:-32768} in
            65536|131072|262144) : "${STQ_PREFILL:=1024}" ;;
        esac
        if [[ -n ${STQ_PREFILL:-} ]]; then stq_opts+=(--prefill "$STQ_PREFILL"); fi
        if [[ -n ${STQ_SWAPS:-} ]]; then stq_opts+=(--adapt-swaps "$STQ_SWAPS"); fi
        case ${STQ_DECAY:-} in
            '') ;;
            0.7|0.70|0.85|0.95) stq_opts+=(--adapt-decay "$STQ_DECAY") ;;
            *) echo 'STQ_DECAY must be 0.70, 0.85 or 0.95' >&2; exit 2 ;;
        esac
        case ${STQ_EVERY:-} in
            '') ;;
            1|2) stq_opts+=(--adapt-every "$STQ_EVERY") ;;
            *) echo 'STQ_EVERY must be 1 or 2' >&2; exit 2 ;;
        esac
        if [[ ${STQ_VISION:-0} == 1 ]]; then stq_opts+=(--vision dynamic); fi
        if [[ -n ${STQ_KV:-} ]]; then stq_opts+=(--kv "$STQ_KV"); fi
        if [[ -n ${STQ_PLE:-} ]]; then stq_opts+=(--ple-io "$STQ_PLE"); fi
        exec tools/native-python/bin/python -m serve.server --engine-bin "$PYTHONPATH/bin/basalt" \
            --model "$model" --host 127.0.0.1 --port 8081 \
            --max-context "${STQ_CTX:-32768}" --drafter "${DRAFTER:-dflash2}" --spec "${WIDTH:-8}" --vram-reserve-mib "${STQ_RESERVE:-1536}" "${stq_opts[@]}" ;;
    gemma)
        case ${GEMMA_RESERVE:=1536} in
            1536|2048|2304|3072) ;;
            *) echo 'GEMMA_RESERVE must be 1536, 2048, 2304 or 3072 MiB' >&2; exit 2 ;;
        esac
        export GEMMA_MTP=${GEMMA_MTP:-4} GEMMA_KV=${GEMMA_KV:-f16} GEMMA_WAVES=${GEMMA_WAVES:-moe}
        model=$PWD/models/gemma/gemma-4-26B_q4_0-it.gguf
        spec=()
        case ${GEMMA_MTP:-0} in
            0) ;;
            [1-6])
                assistant=${model%/*}/gemma-4-26b-A4B-it-assistant-Q4_0-q4emb.gguf
                [[ -s $assistant ]] || { echo "Missing $assistant" >&2; exit 1; }
                spec=(--spec-type draft-mtp --spec-draft-model "$assistant" --spec-draft-n-max "$GEMMA_MTP" --spec-draft-p-min "${GEMMA_PMIN:-0}" --spec-draft-ngl all)
                if [[ ${GEMMA_SAMPLE:-0} == 1 ]]; then spec+=(--spec-draft-backend-sampling); fi ;;
            *) echo 'GEMMA_MTP must be 0 through 6' >&2; exit 2 ;;
        esac
        server=build/nemo-hip/bin/llama-server
        case ${GEMMA_ENGINE:-default} in
            default) ;;
            boosts|boosts-adaptive)
                server=build/boost-hip/bin/llama-server
                [[ -x $server ]] || { echo 'Build the optional RDNA Boosts engine first' >&2; exit 2; }
                GEMMA_WAVES=8
                if [[ $GEMMA_ENGINE == boosts-adaptive && $GEMMA_MTP != 0 ]]; then
                    spec[1]=draft-mtp-adaptive
                fi ;;
            *) exit 2 ;;
        esac
        if [[ ${GEMMA_WAVES:-8} == auto ]]; then
            GEMMA_WAVES=8
            if [[ ${GEMMA_MTP:-0} != 0 && -s build/gemma-moe/libggml-hip.so.1 && build/gemma-moe/libggml-hip.so.1 -nt build/nemo-hip/bin/libggml-hip.so.1 ]]; then
                GEMMA_WAVES=moe
            elif [[ -s build/gemma-w1/libggml-hip.so.1 && build/gemma-w1/libggml-hip.so.1 -nt build/nemo-hip/bin/libggml-hip.so.1 ]]; then
                GEMMA_WAVES=1
            fi
        fi
        case ${GEMMA_WAVES:-8} in
            8) ;;
            1|2|4|moe)
                overlay=$PWD/build/gemma-w$GEMMA_WAVES
                if [[ $GEMMA_WAVES == moe ]]; then overlay=$PWD/build/gemma-moe; fi
                [[ -s $overlay/libggml-hip.so.1 ]] || { echo 'Missing RDNA4 kernel build' >&2; exit 1; }
                export LD_LIBRARY_PATH="$overlay${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ;;
            *) exit 2 ;;
        esac
        # Use explicit placement for long tool transcripts. Dynamic expert caching
        # can consume the headroom needed for prompt processing on a 16 GiB card.
        if [[ ${GEMMA_MTP:-0} == 0 ]]; then
            case ${GEMMA_CTX:-8192} in
                65536|131072|262144)
                    server=build/nemo-hip/bin/llama-server
                    layers=14
                    if [[ $GEMMA_CTX == 262144 ]]; then layers=22; fi
                    spec+=(--fit off -ngl all --n-cpu-moe "$layers" --jinja)
                    ;;
            esac
        fi
        listing=$("$server" --list-devices 2>&1)
        [[ $listing == *'ROCm0: AMD Radeon RX 9070 XT'* && $listing != *ROCm1:* ]] || { echo 'Cannot isolate RX 9070 XT' >&2; exit 1; }
        exec "$server" -m "$model" --device ROCm0 --host 127.0.0.1 --port 8081 --parallel 1 \
            -c "${GEMMA_CTX:-8192}" -t 8 --fit-target "$GEMMA_RESERVE" --reasoning "${GEMMA_REASONING:-on}" -fa on -ub "${UBATCH:-256}" "${spec[@]}" \
            --reasoning-budget "${GEMMA_BUDGET:-768}" -ctk "${GEMMA_KV:-q8_0}" -ctv "${GEMMA_KV:-q8_0}" ;;
    *) echo "Unknown model: $1" >&2; exit 2 ;;
esac
