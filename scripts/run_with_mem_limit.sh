#!/usr/bin/env bash
# ==============================================================================
# scripts/run_with_mem_limit.sh — Dynamic Memory & Priority Throttling Wrapper
# Reads /proc/meminfo MemAvailable at runtime and runs the given command inside
# a low-priority cgroup v2 scope (MemoryHigh/MemoryMax) + nice/ionice so tests
# and self-hosting builds do not lag interactive desktop applications.
# ==============================================================================
set -euo pipefail

if [[ $# -eq 0 ]]; then
    echo "usage: $0 <command> [args...]" >&2
    exit 2
fi

if [[ "${RAD_TEST_NO_LIMIT:-0}" == "1" ]]; then
    exec "$@"
fi

MEM_AVAIL_KB="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
MEM_AVAIL_MB=$((MEM_AVAIL_KB / 1024))
if [[ "$MEM_AVAIL_MB" -le 0 ]]; then
    MEM_AVAIL_MB=2048
fi

# Soft throttle at 50% of available RAM (512M..4096M), hard cap at 70% (768M..6144M)
MEM_HIGH_MB=$((MEM_AVAIL_MB * 50 / 100))
[[ "$MEM_HIGH_MB" -lt 512 ]] && MEM_HIGH_MB=512
[[ "$MEM_HIGH_MB" -gt 4096 ]] && MEM_HIGH_MB=4096

MEM_MAX_MB=$((MEM_AVAIL_MB * 70 / 100))
[[ "$MEM_MAX_MB" -lt 768 ]] && MEM_MAX_MB=768
[[ "$MEM_MAX_MB" -gt 6144 ]] && MEM_MAX_MB=6144

PREFIX_CMD=()
if command -v nice >/dev/null 2>&1; then
    PREFIX_CMD+=(nice -n 15)
fi
if command -v ionice >/dev/null 2>&1; then
    PREFIX_CMD+=(ionice -c 3)
fi

if [[ "${RAD_MEM_SCOPED:-0}" != "1" ]] && command -v systemd-run >/dev/null 2>&1; then
    if systemd-run --user --scope -q -p "MemoryHigh=${MEM_HIGH_MB}M" -p "MemoryMax=${MEM_MAX_MB}M" true 2>/dev/null; then
        export RAD_MEM_SCOPED=1
        exec systemd-run --user --scope -q \
            -p "MemoryHigh=${MEM_HIGH_MB}M" \
            -p "MemoryMax=${MEM_MAX_MB}M" \
            -p "CPUWeight=20" \
            "${PREFIX_CMD[@]}" "$@"
    fi
fi

exec "${PREFIX_CMD[@]}" "$@"
