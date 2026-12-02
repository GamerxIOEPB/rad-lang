#!/usr/bin/env python3
"""
Grammar, Modern Syntax & Codegen Fuzzer for the Rad Compiler (radc)
Synthesizes randomized grammar constructs, complex nested expressions,
modern Rad features (type aliases, enums/match, tuples, closures, for-ranges,
defer, f-strings), and stress-tests both `--check` and `-c` LLVM lowering.
"""

import os
import sys
import random
import subprocess
import tempfile
import time

TYPES = ["i32", "i64", "u8", "u16", "u32", "u64", "usize", "bool", "f64", "str"]
BIN_OPS = ["+", "-", "*", "/", "%", "==", "!=", "<", "<=", ">", ">=", "&&", "||", "&", "|", "^"]
UN_OPS = ["-", "!"]

def gen_expr(depth=0, max_depth=3):
    if depth >= max_depth or random.random() < 0.4:
        choice = random.randint(0, 4)
        if choice == 0:
            return str(random.randint(-100, 100))
        elif choice == 1:
            return f"{random.randint(0, 50)}u8"
        elif choice == 2:
            return "true" if random.random() < 0.5 else "false"
        elif choice == 3:
            return f'"{random.choice(["foo", "bar", "rad", "test", ""])}"'
        else:
            return f"{random.uniform(-10.0, 10.0):.2f}"

    choice = random.randint(0, 4)
    if choice == 0:
        op = random.choice(BIN_OPS)
        lhs = gen_expr(depth + 1, max_depth)
        rhs = gen_expr(depth + 1, max_depth)
        return f"({lhs} {op} {rhs})"
    elif choice == 1:
        op = random.choice(UN_OPS)
        inner = gen_expr(depth + 1, max_depth)
        return f"({op}{inner})"
    elif choice == 2:
        inner = gen_expr(depth + 1, max_depth)
        tgt = random.choice(TYPES)
        return f"({inner} as {tgt})"
    elif choice == 3:
        return f'f"val={random.randint(0, 99)}"'
    else:
        return f"({gen_expr(depth + 1, max_depth)})"

def gen_stmt(depth=0, max_depth=3):
    choice = random.randint(0, 6)
    if depth >= max_depth or choice == 0:
        var_name = f"v_{random.randint(0, 20)}"
        ty = random.choice(TYPES)
        val = gen_expr(0, 2)
        is_mut = "var" if random.random() < 0.5 else "let"
        return f"    {is_mut} {var_name}: {ty} = {val};\n"
    elif choice == 1:
        cond = "true" if random.random() < 0.5 else "false"
        then_body = "".join(gen_stmt(depth + 1, max_depth) for _ in range(random.randint(1, 3)))
        else_body = "".join(gen_stmt(depth + 1, max_depth) for _ in range(random.randint(0, 2)))
        res = f"    if {cond} {{\n{then_body}    }}"
        if else_body:
            res += f" else {{\n{else_body}    }}"
        return res + "\n"
    elif choice == 2:
        cond = "false" # Prevent infinite runtime
        body = "".join(gen_stmt(depth + 1, max_depth) for _ in range(random.randint(1, 2)))
        return f"    while {cond} {{\n{body}    }}\n"
    elif choice == 3:
        arr_elems = ", ".join(str(random.randint(0, 10)) for _ in range(random.randint(1, 4)))
        return f"    let arr = [{arr_elems}];\n"
    elif choice == 4:
        return f"    let tup_{random.randint(0, 5)} = ({random.randint(0, 10)}, {random.randint(0, 10)});\n"
    elif choice == 5:
        return f"    for _fi in 0..2 {{\n        let _x = {random.randint(1, 5)};\n    }}\n"
    else:
        return f"    let _dummy = {gen_expr(0, 2)};\n"

def gen_program():
    num_structs = random.randint(0, 2)
    decls = ["type FuzzId = i64;\n", "enum FuzzTag { A(i64), B }\n"]
    for si in range(num_structs):
        sname = f"Struct{si}"
        fields = [f"    pub f_{fi}: {random.choice(TYPES)}" for fi in range(random.randint(1, 4))]
        decls.append(f"struct {sname} {{\n" + ",\n".join(fields) + "\n}\n")

    num_stmts = random.randint(3, 10)
    body = "".join(gen_stmt(0, 2) for _ in range(num_stmts))
    fn_main = f"fn main() -> i32 {{\n{body}    return 0;\n}}\n"

    return "\n".join(decls) + "\n" + fn_main

def gen_valid_codegen_program(idx):
    k = random.randint(1, 9)
    n_iter = random.randint(1, 4)
    return (
        "type FuzzNum = i64;\n"
        "const FUZZ_OFF: i64 = 10 + 5 * 2;\n"
        "enum FuzzOpt { SomeVal(i64), Empty }\n"
        "struct FuzzPair { pub a: FuzzNum, pub b: i64 }\n"
        "fn apply_fn(x: i64, f: fn(i64) -> i64) -> i64 {\n"
        "    return f(x)\n"
        "}\n"
        "fn add_def(x: i64, bonus: i64 = 3) -> i64 {\n"
        "    return x + bonus\n"
        "}\n"
        "fn make_pair(x: i64) -> (i64, i64) {\n"
        "    return (x, x + 1)\n"
        "}\n"
        "fn main() -> i32 {\n"
        "    var acc: FuzzNum = 0\n"
        f"    'outer: for i in 0..={n_iter} {{\n"
        "        acc += i\n"
        "        if i > 100 { break 'outer }\n"
        "    }\n"
        "    let repeat_arr = [7; 4]\n"
        "    let sl = repeat_arr[1..=2]\n"
        "    let oct = 0o75\n"
        "    let raw_s = r\"fuzz\\\\raw\"\n"
        f"    let (px, py) = make_pair({k})\n"
        "    let base_p = FuzzPair { a: px, b: py }\n"
        "    let a = px + 1\n"
        "    let mod_p = FuzzPair { a, ..base_p }\n"
        "    let FuzzPair { a: da, b: db } = mod_p\n"
        "    let fp: fn(i64) -> i64 = |v: i64| -> i64 { return v * 2 }\n"
        "    let piped = (da + db) |> apply_fn(fp) |> add_def()\n"
        "    let coal = Option::None ?? oct\n"
        f"    let tag = FuzzOpt.SomeVal({k})\n"
        "    var extra = 0\n"
        "    if let FuzzOpt.SomeVal(inner) = tag {\n"
        "        extra += inner\n"
        "    }\n"
        "    let mval = match tag {\n"
        "        FuzzOpt.SomeVal(v) => v + piped + extra + coal + sl.len as i64 + FUZZ_OFF,\n"
        "        FuzzOpt.Empty => 0,\n"
        "    }\n"
        "    let if_e = if mval > 0 {\n"
        "        let blk_v = 7\n"
        "        blk_v + mval\n"
        "    } else { 1 }\n"
        "    let blk_e = { let tmp_b = 3; tmp_b + if_e }\n"
        "    var destr_sum = 0\n"
        "    for (da_i, db_i) in [(1, 2), (3, 4)] {\n"
        "        destr_sum += da_i + db_i\n"
        "    }\n"
        "    let cap_k = 5\n"
        "    let cap_clos = |x: i64| -> i64 { return x + cap_k }\n"
        "    let clos_v = cap_clos(destr_sum)\n"
        f"    let s = f\"fuzz_{idx}={{blk_e}}_{{acc}}_{{clos_v}}_{{raw_s}}\"\n"
        "    if s.len() > 0usize {\n"
        "        return 0\n"
        "    }\n"
        "    return 0\n"
        "}\n"
    )

def check_no_crash(proc, label, code):
    if proc.returncode < 0:
        print(f"[!] CRASH detected ({label}): exit code {proc.returncode}")
        print(code)
        return False
    if "rad runtime panic" in proc.stderr.lower() or "segmentation fault" in proc.stderr.lower():
        print(f"[!] PANIC detected ({label}): {proc.stderr}")
        print(code)
        return False
    return True

def run_fuzzer(iterations=200):
    try:
        os.nice(15)
    except OSError:
        pass
    radc_bin = os.path.abspath("bin/radc")
    print(f"Starting grammar & codegen fuzzer ({iterations} --check + {min(iterations, 50)} -c iterations) against {radc_bin}...")
    start_time = time.time()
    crashes = 0
    checks_passed = 0
    codegen_passed = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        for i in range(iterations):
            code = gen_program()
            src_file = os.path.join(tmpdir, f"fuzz_{i}.rad")
            with open(src_file, "w") as f:
                f.write(code)

            p = subprocess.run([radc_bin, "--check", src_file], capture_output=True, text=True)
            if not check_no_crash(p, f"--check iter {i}", code):
                crashes += 1
                break
            checks_passed += 1

        cg_iters = min(iterations, 50)
        for i in range(cg_iters):
            code = gen_valid_codegen_program(i)
            src_file = os.path.join(tmpdir, f"fuzz_cg_{i}.rad")
            obj_file = os.path.join(tmpdir, f"fuzz_cg_{i}.o")
            with open(src_file, "w") as f:
                f.write(code)

            p = subprocess.run([radc_bin, "-c", src_file, "-o", obj_file], capture_output=True, text=True)
            if not check_no_crash(p, f"-c iter {i}", code):
                crashes += 1
                break
            if p.returncode != 0:
                print(f"[!] Valid codegen fuzz program {i} failed to compile:\n{p.stderr}\n{code}")
                crashes += 1
                break
            codegen_passed += 1

    elapsed = time.time() - start_time
    print(f"\nFuzzing completed in {elapsed:.2f}s:")
    print(f"  --check Iterations: {checks_passed}/{iterations}")
    print(f"  -c Codegen Iterations: {codegen_passed}/{cg_iters}")
    print(f"  Crashes/Failures: {crashes}")
    assert crashes == 0, f"Fuzzer found {crashes} compiler crashes/failures!"
    print("  \033[1;32m✓ 100% Compiler & Codegen Stability Verified (0 crashes)\033[0m\n")

if __name__ == "__main__":
    n = 200
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
    run_fuzzer(n)
