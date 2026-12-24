#!/usr/bin/env bash
# Standalone Linux inventory. No root, Python, ROCm binaries or driver changes.
set -u
shopt -s nullglob

family() {
    case "$1" in
        gfx802|gfx803|gfx805|gfx900|gfx906|gfx90c) echo 'GCN / Vega' ;;
        gfx908) echo 'CDNA 1' ;;
        gfx90a) echo 'CDNA 2' ;;
        gfx942) echo 'CDNA 3' ;;
        gfx950) echo 'CDNA 4' ;;
        gfx1250) echo 'CDNA 5 (provisional)' ;;
        gfx101[0-2]) echo 'RDNA 1' ;;
        gfx103[0-6]) echo 'RDNA 2' ;;
        gfx110[0-3]) echo 'RDNA 3' ;;
        gfx115[0-3]) echo 'RDNA 3.5' ;;
        gfx120[01]) echo 'RDNA 4' ;;
        *) echo 'Unknown' ;;
    esac
}

memory() {
    awk -v bytes="$1" 'BEGIN {printf "%.2f GiB (%d MiB)", bytes/1073741824, bytes/1048576}'
}

detect() {
    local root=$1 found=0 card dev slot id rev driver label state render node minor version
    local gfx total used display port vram free readable major minor_ver step name
    echo '=== AMD GPU Detection ==='
    for card in "$root"/drm/card[0-9]*; do
        name=${card##*/}
        [[ $name =~ ^card[0-9]+$ ]] || continue
        dev=$card/device
        [[ -r $dev/vendor && $(<"$dev/vendor") == 0x1002 ]] || continue
        found=1
        slot=$(basename "$(readlink -f "$dev")")
        id=$(cat "$dev/device" 2>/dev/null || echo N/A)
        rev=$(cat "$dev/revision" 2>/dev/null || echo N/A)
        driver=none
        if [[ -L $dev/driver ]]; then driver=$(basename "$(readlink -f "$dev/driver")"); fi
        state=$(cat "$dev/power/runtime_status" 2>/dev/null || echo unknown)
        label=''
        if [[ $state != suspended ]] && command -v lspci >/dev/null; then
            label=$(lspci -s "$slot" 2>/dev/null | sed -E 's/^[^ ]+ [^:]+: //')
        fi
        display=unknown
        for port in "$card"-*/enabled; do
            [[ -r $port ]] || continue
            case $(<"$port") in
                enabled) display=yes; break ;;
                disabled) display=no ;;
            esac
        done
        vram=N/A free=N/A
        if [[ $state != suspended ]]; then
            total=$(cat "$dev/mem_info_vram_total" 2>/dev/null || true)
            used=$(cat "$dev/mem_info_vram_used" 2>/dev/null || true)
            if [[ $total =~ ^[0-9]+$ ]] && ((total > 0)); then
                vram=$(memory "$total")
                if [[ $used =~ ^[0-9]+$ ]] && ((used <= total)); then free=$(memory "$((total-used))"); fi
            fi
        fi
        gfx=N/A readable=N/A
        for render in "$dev"/drm/renderD[0-9]*; do
            minor=${render##*renderD}
            readable=/dev/dri/renderD$minor
            for node in "$root"/kfd/kfd/topology/nodes/*/properties; do
                [[ -r $node ]] || continue
                version=$(awk -v id="$minor" '$1=="drm_render_minor"{m=$2} $1=="gfx_target_version"{v=$2} END{if(m==id) print v}' "$node")
                [[ $version =~ ^[0-9]+$ ]] || continue
                major=$((version/10000)) minor_ver=$((version/100%100)) step=$((version%100))
                if ((major > 0 && minor_ver < 16 && step < 16)); then
                    printf -v gfx 'gfx%d%x%x' "$major" "$minor_ver" "$step"
                    break 2
                fi
            done
        done
        echo '----------------------------------------'
        echo "DRM Node      : /dev/dri/$name"
        echo "Render Node   : $readable"
        echo "PCI Slot      : $slot"
        echo "Device Name   : ${label:-Unknown}"
        echo "Device / Rev  : $id (rev $rev)"
        echo "Kernel Driver : $driver ($state)"
        echo "Display active: $display"
        echo "VRAM Total    : $vram"
        echo "VRAM Free     : $free"
        echo "GFX Target    : $gfx"
        echo "Architecture  : $(family "$gfx")"
    done
    if ((found == 0)); then echo 'No AMD GPUs (vendor 0x1002) detected.'; return 1; fi
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then detect /sys/class; fi
