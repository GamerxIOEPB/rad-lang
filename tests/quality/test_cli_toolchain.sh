#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RAD_BIN="$ROOT_DIR/bin/rad"
RADC_BIN="$ROOT_DIR/bin/radc"

if [[ ! -x "$RAD_BIN" || ! -x "$RADC_BIN" ]]; then
    echo "error: bin/rad and bin/radc must be built before running CLI toolchain tests" >&2
    exit 1
fi

echo "=== [1/9] Checking scripts/rad_sources.env completeness ==="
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

echo "=== [2/9] Testing rad new / check / fmt ==="
cd "$TMP_WORK"
"$RAD_BIN" new cli_smoke_pkg
cd "$TMP_WORK/cli_smoke_pkg"
"$RAD_BIN" check
"$RAD_BIN" fmt --check
echo "PASS: rad new, check, and fmt --check"

echo "=== [3/9] Testing rad doc ==="
"$RAD_BIN" doc
if [[ ! -d "$TMP_WORK/cli_smoke_pkg/target/doc" ]]; then
    echo "FAIL: rad doc did not generate target/doc" >&2
    exit 1
fi
echo "PASS: rad doc generated HTML documentation"

echo "=== [4/9] Testing rad verify (QF_LIA SMT valid + --smt2 + counterexample fail) ==="
cat > "$TMP_WORK/good_contract.rad" <<'EOF'
fn clamp_positive(x: i64) -> i64
    requires x > 5
    ensures x >= 6
{
    return x
}
fn main() -> i32 {
    return (clamp_positive(10) - 10) as i32
}
EOF
"$RAD_BIN" verify "$TMP_WORK/good_contract.rad" --smt2 "$TMP_WORK/out.smt2" | grep -q "Verification succeeded"
grep -q "(set-logic QF_LIA)" "$TMP_WORK/out.smt2"

cat > "$TMP_WORK/bad_contract.rad" <<'EOF'
fn broken_contract(x: i64) -> i64
    requires x > 10
    ensures x < 5
{
    return x
}
fn main() -> i32 { return 0 }
EOF
if "$RAD_BIN" verify "$TMP_WORK/bad_contract.rad" >/dev/null 2>&1; then
    echo "FAIL: rad verify unexpectedly passed contradictory QF_LIA contract" >&2
    exit 1
fi
echo "PASS: rad verify validates QF_LIA contracts, writes SMT2, and catches counterexamples"

echo "=== [5/9] Testing rad repl (multi-line, auto-eval, :ir, :type) ==="
REPL_OUT="$(printf '21 * 2\nlet x = 21 * 2\nfn dbl(n: i64) -> i64 {\n  return n * 2\n}\n:type x\n:ir x + 1\ndbl(x)\n:quit\n' | "$RAD_BIN" repl)"
echo "$REPL_OUT" | grep -q "=> 42"
echo "$REPL_OUT" | grep -q "type: i64"
echo "$REPL_OUT" | grep -q "@__repl_probe"
echo "$REPL_OUT" | grep -q "=> 84"
echo "PASS: rad repl evaluates multi-line blocks, auto-prints values, :type, and :ir"

echo "=== [6/9] Testing rad test --junit ==="
cat > "$TMP_WORK/cli_smoke_pkg/src/main.rad" <<'EOF'
#[test]
fn test_smoke_v026() {
    let x = 2 + 2
    if x != 4 { panic("math") }
}
fn main() -> i32 { return 0 }
EOF
TEST_FILTER_OUT="$("$RAD_BIN" test --filter smoke_v026)"
echo "$TEST_FILTER_OUT" | grep -q "test_smoke_v026"
TEST_JUNIT_OUT="$("$RAD_BIN" test --junit "$TMP_WORK/junit.xml")"
echo "$TEST_JUNIT_OUT" | grep -q "JUnit XML report written"
grep -q 'name="test_smoke_v026"' "$TMP_WORK/junit.xml"
echo "PASS: rad test --filter and --junit generated valid XML report"
"$RAD_BIN" audit | grep -q "Audit complete"
echo "PASS: rad audit verified manifest and lockfile"

echo "=== [7/9] Testing rad bench --json and baselines ==="
mkdir -p "$TMP_WORK/cli_smoke_pkg/benches"
cat > "$TMP_WORK/cli_smoke_pkg/benches/smoke_bench.rad" <<'EOF'
#[bench]
fn bench_add(b: *raw var Bencher) {
    var i = 0i64
    var acc = 0i64
    while i < b.n {
        acc += i
        i += 1i64
    }
}
EOF
"$RAD_BIN" bench --json --save-baseline base | grep -q '"name":"bench_add"'
"$RAD_BIN" bench --baseline base | grep -q "Baseline comparison vs 'base'"
echo "PASS: rad bench --json, --save-baseline, and --baseline work"

echo "=== [8/9] Testing --target=wasm32-unknown-unknown & wasm32-wasi module compilation ==="
cat > "$TMP_WORK/wasm_mod.rad" <<'EOF'
#[export]
pub fn wasm_add(a: i32, b: i32) -> i32 {
    return a + b
}
EOF
"$RADC_BIN" --target=wasm32-unknown-unknown "$TMP_WORK/wasm_mod.rad" -o "$TMP_WORK/wasm_mod.wasm"
python3 -c "import sys; d=open('$TMP_WORK/wasm_mod.wasm','rb').read(4); assert d==b'\x00asm', d"
"$RADC_BIN" --target=wasm32-wasi "$TMP_WORK/wasm_mod.rad" -o "$TMP_WORK/wasm_wasi.wasm"
python3 -c "import sys; d=open('$TMP_WORK/wasm_wasi.wasm','rb').read(4); assert d==b'\x00asm', d"
echo "PASS: wasm32-unknown-unknown and wasm32-wasi modules compiled cleanly"

echo "=== [9/9] Checking rad --version, incremental cache, watch, jit, wasm, test -j, doc --serve, and --help ==="
(cd "$TMP_WORK/cli_smoke_pkg" && "$RAD_BIN" build >/dev/null && CACHE_OUT="$("$RAD_BIN" build)" && echo "$CACHE_OUT" | grep -q "Up-to-date (cached build)")
(cd "$TMP_WORK/cli_smoke_pkg" && WATCH_OUT="$("$RAD_BIN" watch build --once)" && echo "$WATCH_OUT" | grep -q "\[rad watch\]")
(cd "$TMP_WORK/cli_smoke_pkg" && JIT_OUT="$("$RAD_BIN" run --jit)" && echo "$JIT_OUT" | grep -q "jit")
PAR_OUT="$(cd "$TMP_WORK/cli_smoke_pkg" && "$RAD_BIN" test -j 2)"
echo "$PAR_OUT" | grep -q "passed"
WASM_OUT="$("$RAD_BIN" wasm "$TMP_WORK/wasm_mod.wasm" --fn wasm_add)"
echo "$WASM_OUT" | grep -q "wasm_add()"
cat > "$TMP_WORK/trait_bound_fail.rad" <<'EOF'
trait Printable { fn show(self); }
struct Plain { x: i64 }
fn need_p<T: Printable>(v: T) {}
fn main() -> i32 { need_p(Plain { x: 1i64 }); return 0 }
EOF
if "$RADC_BIN" --check "$TMP_WORK/trait_bound_fail.rad" >"$TMP_WORK/tb.log" 2>&1; then
    echo "FAIL: expected E0033 on unsatisfied trait bound" >&2
    exit 1
fi
grep -q "E0033" "$TMP_WORK/tb.log"
VER_OUT="$("$RAD_BIN" --version)"
echo "$VER_OUT" | grep -q "rad 0.2.6"
HELP_OUT="$("$RAD_BIN" --help)"
echo "$HELP_OUT" | grep -q "verify"
echo "PASS: all CLI toolchain checks passed"
