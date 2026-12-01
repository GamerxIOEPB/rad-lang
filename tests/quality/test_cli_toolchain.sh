#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RAD_BIN="$ROOT_DIR/bin/rad"
RADC_BIN="$ROOT_DIR/bin/radc"

if [[ ! -x "$RAD_BIN" || ! -x "$RADC_BIN" ]]; then
    echo "error: bin/rad and bin/radc must be built before running CLI toolchain tests" >&2
    exit 1
fi

echo "=== [1/6] Checking scripts/rad_sources.env completeness ==="
source "$ROOT_DIR/scripts/rad_sources.env"

for f in "$ROOT_DIR"/src/compiler/radc/src/*.rad; do
    rel="src/compiler/radc/src/$(basename "$f")"
    found=0
    for s in "${RADC_SRCS[@]}"; do
        if [[ "$s" == "$rel" ]]; then
            found=1
            break
        fi
    done
    if [[ $found -eq 0 ]]; then
        echo "FAIL: $rel is missing from RADC_SRCS in scripts/rad_sources.env" >&2
        exit 1
    fi
done

for f in "$ROOT_DIR"/src/tools/rad_pm/src/*.rad; do
    rel="src/tools/rad_pm/src/$(basename "$f")"
    found=0
    for s in "${RADPM_SRCS[@]}"; do
        if [[ "$s" == "$rel" ]]; then
            found=1
            break
        fi
    done
    if [[ $found -eq 0 ]]; then
        echo "FAIL: $rel is missing from RADPM_SRCS in scripts/rad_sources.env" >&2
        exit 1
    fi
done
echo "PASS: scripts/rad_sources.env covers all compiler and rad_pm sources"

TMP_WORK="$(mktemp -d /tmp/rad_cli_test.XXXXXX)"
trap 'rm -rf "$TMP_WORK"' EXIT

echo "=== [2/6] Testing rad new / check / fmt ==="
cd "$TMP_WORK"
"$RAD_BIN" new cli_smoke_pkg
cd "$TMP_WORK/cli_smoke_pkg"
"$RAD_BIN" check
"$RAD_BIN" fmt --check
echo "PASS: rad new, check, and fmt --check"

echo "=== [3/6] Testing rad doc ==="
"$RAD_BIN" doc
if [[ ! -d "$TMP_WORK/cli_smoke_pkg/target/doc" ]]; then
    echo "FAIL: rad doc did not generate target/doc" >&2
    exit 1
fi
echo "PASS: rad doc generated HTML documentation"

echo "=== [4/6] Testing rad verify (valid + invalid) ==="
"$RAD_BIN" verify src/main.rad | grep -q "Verification succeeded"
cat > "$TMP_WORK/bad_verify.rad" <<'EOF'
fn main() -> i32 {
    let x: i32 = "not_an_int"
    return 0
}
EOF
if "$RAD_BIN" verify "$TMP_WORK/bad_verify.rad" >/dev/null 2>&1; then
    echo "FAIL: rad verify unexpectedly succeeded on invalid file" >&2
    exit 1
fi
echo "PASS: rad verify validates and rejects invalid files"

echo "=== [5/6] Testing rad repl (piped stdin) ==="
REPL_OUT="$(printf 'let x = 21 * 2\nprintln(f"REPL_VAL={x}")\n:quit\n' | "$RAD_BIN" repl)"
echo "$REPL_OUT" | grep -q "REPL_VAL=42"
echo "PASS: rad repl evaluates stateful expressions"

echo "=== [6/6] Checking rad --version and rad --help ==="
"$RAD_BIN" --version | grep -q "rad "
"$RAD_BIN" --help | grep -q "verify"
echo "PASS: all CLI toolchain checks passed"
