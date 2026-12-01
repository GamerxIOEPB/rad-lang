#!/usr/bin/env bash
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ "${RAD_MEM_SCOPED:-0}" != "1" && "${RAD_TEST_NO_LIMIT:-0}" != "1" && -x "$ROOT_DIR/scripts/run_with_mem_limit.sh" ]]; then
    exec "$ROOT_DIR/scripts/run_with_mem_limit.sh" bash "$0" "$@"
fi

RADC="${RADC:-$ROOT_DIR/bin/radc}"
RAD="${RAD:-$ROOT_DIR/bin/rad}"
if [[ ! -x "$RADC" ]]; then
    echo "error: radc not found; set RADC=/path/to/radc" >&2
    exit 2
fi

set +e
RADC="$RADC" bash tests/radtest/runner/run_tests.sh
regression_status=$?
RADC="$RADC" bash tests/quality/run.sh
quality_status=$?
lsp_status=0
lock_status=0
cli_status=0
if [[ -x "$RAD" ]]; then
    echo "==> Running LSP protocol & diagnostics tests..."
    python3 tests/lsp/test_lsp_client.py
    lsp_client_status=$?
    python3 tests/lsp/test_lsp_diagnostics.py "$RAD"
    lsp_diag_status=$?
    if [[ "$lsp_client_status" -ne 0 || "$lsp_diag_status" -ne 0 ]]; then
        lsp_status=1
    fi
    echo "==> Running lockfile checksum verification test..."
    RAD_BIN="$RAD" RADC_BIN="$RADC" bash tests/quality/test_lockfile_checksum.sh
    lock_status=$?
    echo "==> Running CLI toolchain tests..."
    bash tests/quality/test_cli_toolchain.sh
    cli_status=$?
fi
set -e

printf '\nRad test summary: regression=%s quality=%s lsp=%s lockfile=%s cli=%s\n' "$regression_status" "$quality_status" "$lsp_status" "$lock_status" "$cli_status"
if [[ "$regression_status" -ne 0 || "$quality_status" -ne 0 || "$lsp_status" -ne 0 || "$lock_status" -ne 0 || "$cli_status" -ne 0 ]]; then
    exit 1
fi
