# Writing Rad (`v0.2.6`)

Reference guide for writing idiomatic, compilable Rad programs. All syntax matches `radc 0.2.6`.

## Contents

- [Files, imports, comments](#files-imports-comments)
- [Prefer → Avoid](#prefer--avoid)
- [Types, literals, tuples, aliases](#types-literals-tuples-aliases)
- [Control flow & pattern matching](#control-flow--pattern-matching)
- [Functions, closures, pipelines, defaults](#functions-closures-pipelines-defaults)
- [Structs, generics, traits, derives, custom iterators](#structs-generics-traits-derives-custom-iterators)
- [Enums vs tagged structs](#enums-vs-tagged-structs)
- [Pointers, raw memory, C interop, syscalls](#pointers-raw-memory-c-interop-syscalls)
- [Concurrency, GUI, GPU, Wasm](#concurrency-gui-gpu-wasm)
- [Testing & SMT verification](#testing--smt-verification)

---

## Files, imports, comments

- Entry point: `fn main() -> i32 { 0 }`, `fn main() { }`, or `fn main(argc: i32, argv: *raw *raw u8) -> i32`.
- Imports:
  - Local module: `import helper;` (resolves `helper.rad` relative to the importing file)
  - Standard library: `import std/fs;`, `import std/str;`, `import std/ini;`, `import std/glob;`
  - Alloc / Core: `import alloc/string;`, `import alloc/hash;`, `import core/option;`, `import core/result;`
  - Bundled package: `import "rad-json";`, `import "rad-args";`, `import "rad-wasm";` (quoted!)
- Comments: `// line`, `/// doc comment` (used by `rad doc` and doc-tests), `/* block */`.
- Semicolons are optional between statements on separate lines and required between statements on the same line (`E0011`).
- Trailing expressions in non-`void` functions return implicitly when they are the last statement (`fn add(a: i64, b: i64) -> i64 { a + b }`). Explicit `return` is always valid and clearer for early exits.

---

## Prefer → Avoid

| Prefer | Avoid | Why |
|---|---|---|
| `let x: i64 = 1` / `var n: i64 = 0` | `let mut n = 0` | `let` is immutable; `var` declares mutability |
| `var self` on mutating methods | `&mut self` | Rad's method receiver syntax uses `var self` |
| `p[0]` / `p[0] = v` | `*p` | Unary `*` deref fails with `E0014` |
| `Option::Some(x)` / `Option.Some(x)` / `Option::None` | `.Some(x)` / `.None` | Leading-dot variant shorthand is not in Rad |
| `let o = map.get("k"); match o { ... }` | `map.get("k").is_none()` | Chained calls can drop the `Option` receiver type |
| `import std/str;` + `str_trim(s.as_ptr() as str)` | `s.trim()` with no import | Unimported `String` methods emit undefined LLVM calls |
| `struct Node { kind: i32, ... }` | multi-payload user `enum` | `match` checks `s != 0` on first payload arm |
| `r"C:\path\n"` / `r#"say "hi""#` | double-escaped `"C:\\path\\n"` | Raw strings avoid escaping mistakes |
| `opt ?? fallback` | verbose `match opt { Some(v) => v, None => fb }` | Short-circuits; fallback evaluated only when `None` |
| `x \|> f(a)` | deeply nested `f(x, a)` | Inserts LHS as first argument |
| `let buf = [0; 16]` | manual push loop for fixed fill | Array repeat literal |
| `defer { cleanup() }` | duplicating cleanup on every `return` | Runs on structured exits |

---

## Types, literals, tuples, aliases

| Category | Types | Example |
|---|---|---|
| Signed ints | `i8`, `i16`, `i32` (default), `i64`, `isize` | `42`, `-10i8`, `100i64` |
| Unsigned ints | `u8`, `u16`, `u32`, `u64`, `usize` | `255u8`, `0usize`, `0o755`, `0xFFu8` |
| Floats | `f32`, `f64` (default) | `3.14f32`, `2.71828` |
| Bool / char / text | `bool`, `char`, `str`, `String` | `true`, `'A'`, `"hi"`, `f"val={x}"`, `r"raw"` |
| Slices / arrays | `[]T`, `[v; n]` | `[1, 2, 3]`, `[0i64; 8]` |
| Tuples | `(T1, T2, ...)` | `let p = (10, "rad"); p.0` |
| Pointers | `*raw T`, `*raw var T` | `buf as *raw var u8` |
| Functions / closures | `fn(T) -> U`, `closure(T) -> U` | `\|x: i64\| x * 2` |
| Trait objects | `dyn Trait` | `fn render(d: dyn Drawable)` |

- Type aliases: `type Byte = u8;`, `pub type Callback = fn(i64) -> bool;`.
- Constants: `const BUF: usize = (16 * 2) + 8` (compile-time folded `i64`/integer expressions).
- Tuple destructuring: `let (q, r) = divmod(10, 3); var (a, b) = (0, 1);`.
- `String` is a 24-byte `{ ptr, cap, len }` heap buffer; `str` is a null-terminated `*raw u8`. Convert with `s.as_ptr() as str` and `String.from_str(cs)`.
- Numeric casts use `as` (`x as i64`, `n as usize`). Note `f64 as i64` is numeric truncation (`fptosi`), not bit reinterpretation.

---

## Control flow & pattern matching

- `if cond { ... } else if other { ... } else { ... }` — `if` as an expression requires `else` (`E0014`).
- `while cond { ... }` and `loop { ... }`.
- `for i in 0..10` (exclusive) and `for i in 0..=10` (inclusive).
- `for x in vec_or_slice` and `for v in custom_iter` (any struct with `pub fn next(var self) -> Option<T>`).
- Labeled loops: `'outer: for r in 0..n { break 'outer }` / `continue 'outer`.
- `if let Option::Some(v) = opt { ... } else { ... }` and `while let Option::Some(v) = step() { ... }`.
- `match` supports integer literals, enum variants, guards (`Option::Some(x) if x > 0 => ...`), and wildcard `_` (must be last, `E0030`).
- Short-circuit `&&` and `||` lower to conditional branches so `j > 0usize && arr[j - 1usize] > key` is safe.
- Compound assignments: `+=`, `-=`, `*=`, `/=`, `%=`, `&=`, `|=`, `^=`, `<<=`, `>>=`.
- Constant-condition `if` / `while false` branches are eliminated at codegen time.

---

## Functions, closures, pipelines, defaults

```rad
fn scale(v: i64, factor: i64, offset: i64 = 5i64) -> i64 {
    (v * factor) + offset
}

let x = 10i64 |> scale(2i64)        // 25
let y = 10i64 |> scale(2i64, 100i64) // 120
```

- Non-capturing lambdas compile to `fn(...) -> Ret` function pointers.
- Capturing closures (`let offset = 10; let f = |x: i64| offset + x`) lower to `{ fn_ptr, env_ptr }` pairs for `closure(...) -> Ret` parameters.
- Visibility: mark exported functions/structs `pub`. Calling a non-`pub` function across an external `lib/rad/` package boundary triggers `E0034`.

---

## Structs, generics, traits, derives, custom iterators

```rad
#[derive(Debug, Clone, PartialEq)]
struct Point { x: i64, y: i64 }

struct Pair<A, B> {
    second: B,   // named generic substitution supports arbitrary field order
    first: A,
}

trait Displayable {
    fn show(self) -> String;
    fn label(self) -> String { String.from_str("item") } // default method body
}

fn format_debug<T: Debug>(x: T) -> String { x.debug() } // checked -> E0033 on mismatch
```

- Multi-parameter generic structs and `<T: A + B>` trait bounds are checked at call sites (`E0033`).
- `#[derive(Debug, Clone, PartialEq)]` (also `Eq`) synthesizes `__debug`, `__clone`, and `__eq`.
- Dynamic dispatch: `fn draw_it(d: dyn Drawable) { d.draw() }`.
- Custom iterator: define `pub fn next(var self) -> Option<T>` on a struct, then iterate with `for item in iter`.

---

## Enums vs tagged structs

- **Use `Option<T>` / `Result<T, E>`** for optional/fallible values — they are real tagged heap types (`{ tag, payload }`).
- **Use fieldless `enum`** (`enum Color { Red, Green, Blue }`) for integer tag sets (`0`, `1`, `2`).
- **Use single-payload `enum`** (`enum State { Off, On(i64) }`) when only one variant carries a scalar payload.
- **Use a tagged `struct`** (`struct Shape { kind: i32, a: i64, b: i64 }`) for multi-variant or multi-field tagged unions; match on `s.kind`. See [traps.md](traps.md#multi-payload-enums).

---

## Pointers, raw memory, C interop, syscalls

```rad
extern "C" {
    fn strlen(s: *raw u8) -> usize;
}

// Raw buffer indexing uses p[i], never *p
let buf = malloc(16usize) as *raw var u8
buf[0usize] = 65u8
let b = buf[0usize]
free(buf)

// Direct Linux x86_64 syscalls (no libc wrapper needed)
let pid = syscall0(39i64) // SYS_getpid
```

- Link extra C objects or static libraries with `radc main.rad helper.o -o app` or `-L dir -l foo`.
- `std/os/linux/syscall` exports `SYS_read`, `SYS_write`, `SYS_close`, `SYS_poll`, `SYS_ioctl`, `SYS_fork`, `SYS_execve`, `SYS_wait4`, `SYS_ptrace`, `PTRACE_*`, `SYS_clock_gettime`, `SYS_exit`, `SYS_kill`.

---

## Concurrency, GUI, GPU, Wasm

- **Actors & async:** `import std/actor;`, `import std/task;`, `import std/async;`, `import std/thread;`, `import std/channel;`, `import std/sync;`.
- **Pure-Rad Desktop GUI (`import std/gui;`):** `Window.open(title, w, h)`, `win.is_open()`, `win.poll_event()`, `win.clear(rgb)`, `win.draw_rect_rounded(...)`, `win.draw_text(...)`, `win.present()`, `win.destroy()`. Auto-selects Wayland, X11, or headless.
- **GPU Compute (`import std/gpu;`):** `VulkanContext.init()`, `SpirvModule.compile_gemm_compute()`, `GpuComputeKernel.new(...)`.
- **WebAssembly:**
  - Compile to Wasm: `radc --target=wasm32-unknown-unknown mod.rad -o mod.wasm` or `--target=wasm32-wasi`.
  - Run `.wasm` modules directly: `rad wasm mod.wasm --fn wasm_add` (or embed via `import "rad-wasm";`).
  - `rad-wasm` supports Tables (4), Elements (9), `call_indirect` (`0x11`), `memory.size`/`memory.grow` (`0x3F`/`0x40`), `f64.*` IEEE-754 ops, and WASI `fd_write`, `fd_read`, `args_sizes_get`, `args_get`, `clock_time_get`, `random_get`, `environ_sizes_get`, `environ_get`, `proc_exit`.

---

## Testing & SMT verification

- Unit tests: annotate `#[test] fn test_foo() { assert_eq(a, b) }` in `src/` and run `rad test` (parallel: `rad test -j 4`; CI reports: `--junit report.xml` / `--json`).
- Doc-tests: fenced `/// ``` ` blocks inside doc comments run with `rad test --doc`.
- Benchmarks: `#[bench] fn bench_foo(b: *raw var Bencher)` under `benches/`, run with `rad bench --save-baseline base` / `--baseline base`.
- Formal contracts: `requires`/`ensures`/`invariant` clauses verified via `rad verify file.rad [--smt2]`.
