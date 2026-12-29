# Rad Traps & Real `v0.2.6` Quirks

Verified compiler, standard-library, runtime, and CLI surprises so agents avoid silent miscompiles and wasted retries.

## Contents

- [Syntax & parser traps](#syntax--parser-traps)
- [Type, import & LLVM codegen traps](#type-import--llvm-codegen-traps)
- [Multi-payload enums](#multi-payload-enums)
- [Strings, formatting, floats & pointers](#strings-formatting-floats--pointers)
- [Testing, CLI & toolchain traps](#testing-cli--toolchain-traps)
- [Memory & platform traps](#memory--platform-traps)

---

## Syntax & parser traps

- **No `*p` pointer dereference:** `radc` rejects `*p` with `E0014`. Read/write raw pointers via indexing (`p[0]`, `p[0] = val`) or `ptr_read(p)` / `ptr_write(p, val)`.
- **No `let mut` or `&mut self`:** use `var x = ...` for mutable locals and `var self` for mutating methods.
- **No leading-dot enum variants:** write `Option::Some(x)` / `Option.Some(x)` / `Option::None` (not `.Some(x)`).
- **Same-line statements need `;`:** newlines separate statements, but two statements on one line trigger `E0011`.
- **Single-argument `as` precedence with `&`:** `&x as *raw f64` can cast before taking the address. For raw byte/float bitcasting, allocate an 8-byte slot with `malloc(8usize)`, write `i64` / `f64`, cast the pointer, read, and `free`.
- **`W0001` false positive on custom iterators:** `var it = Counter { ... }; for v in it { ... }` emits `W0001` even though `Counter.next(var self)` mutates `it` in place. It is a warning only; the code works.

---

## Type, import & LLVM codegen traps

- **Unimported `String` methods fail at `llc` instead of `radc`:** `String.new`, `from_str`, `len`, `capacity`, `is_empty`, `clear`, `push_byte`, `push_str`, `as_ptr`, `to_int`, `parse_int`, and `drop` are built into the compiler header. Methods like `.trim()`, `.starts_with()`, `.contains()`, `.to_upper()`, `.split()` require `import alloc/string;` — or use `import std/str;` free functions (`str_trim`, `str_to_upper`, `str_split`, `str_index_of`). Without the import, `radc` emits bare `@to_upper` / `@contains` and `llc` fails with `use of undefined value`.
- **Chained `Option` method calls lose receiver type:** `parsed.get("lang").is_none()` emits bare `@is_none` instead of `@Option__is_none`. Bind the `Option` to a local first (`let o = parsed.get("lang"); match o { ... }`).
- **Missing `str_len` / `str_eq` / `str_contains` in user code:** those are internal to `radc` and `rad-toml`. In standalone `.rad` files or libraries, either `import std/str;` / use `String` methods, or write tiny local helpers (note: `rad-toml` exports `str_len`/`str_eq`/`str_contains` when imported, which is why some files appear to have them!).
- **Missing `sqrt` in standalone packages:** `sqrt(f64)` needs `std/math` (or a small Newton-Raphson helper); calling it without a `double -> double` declaration emits `call i64 @sqrt(i64 ...)`, which fails `llc`.
- **`Result<JsonValue, String>` from `JsonValue.parse(...)`:** matching directly on `Result::Ok(parsed)` can drop the `JsonValue` struct type of `parsed`. Prefer `json_parse(s)` returning `Option<JsonValue>` and bind `let opt = parsed.get("k")` before matching.
- **`import core/lib; import std/lib;` together:** compiling both full umbrella roots in one module exceeds 1 GB RAM in `radc`. Import only the specific `std/<mod>` or `"rad-<pkg>"` you need.

---

## Multi-payload enums

In `radc v0.2.6`:
- **Built-in `Option<T>` and `Result<T, E>`** use real tagged heap structs (`{ tag, payload }`) and work everywhere.
- **Fieldless `enum Color { Red, Green, Blue }`** lowers to `i64` constants (`0`, `1`, `2`) and matches accurately.
- **Single-payload `enum State { Off, On(i64) }`** (one empty + one scalar payload variant) lowers cleanly.
- **Multi-payload user `enum`** (e.g. `enum Shape { Circle(i64), Square(i64), Dot }`): `match` checks `s != 0` on the first payload arm rather than a variant discriminant, so `Square(5)` silently enters `Circle(r)`! Multi-field variants (`Rect(w, h)`) also fail to bind `w, h` (`E0020`).
- **Workaround:** use a tagged `struct` (`const KIND_A: i32 = 1; struct Shape { kind: i32, a: i64, b: i64 }`) and `match s.kind { ... }`, matching the pattern used across `radc` and `lib/rad/`.

---

## Strings, formatting, floats & pointers

- **Booleans print as `1`/`0` in `f"..."`:** `f"{true}"` prints `1`, not `true`. Format explicitly with `if b { "true" } else { "false" }` when human text matters.
- **`String` vs `str`:** pass `s.as_ptr() as str` where `str` is required.
- **`f64 as i64` is numeric truncation (`fptosi`), not bitcast.**
- **Array/slice bounds traps and div-by-zero traps** abort with `rad runtime panic:` and exit `1`.

---

## Testing, CLI & toolchain traps

- **`radc --test` does not run `#[test]` functions:** it compiles them while keeping `fn main()` as the entry point. Run `rad test` inside a package with `rad.toml` so `rad` generates and executes the `rad_test_main()` harness.
- **No `radc -I <dir>` flag:** legacy docs mention `-I`, but `radc/src/main.rad` does not parse it. Use `import "rad-<pkg>";`, `import std/<mod>;`, or relative `import`.
- **No `std/async_http` or `std/snark`:** use `std/http` and `std/zk` / `"rad-zk"`.
- **`rad --help` omits some active subcommands:** `rad dap`, `rad wasm <file.wasm> [--fn name]`, `rad watch [build|test|run] [--once]`, `rad test -j N`, and `rad doc --serve [PORT] [--once]` are all implemented in `src/tools/rad_pm/src/main.rad`.
- **Tampered `rad.lock` fails `rad build`:** update dependencies through `rad update` / `rad fetch` rather than editing checksums by hand.
- **Shell `pipefail` + `grep -q`:** piping large `rad test` output into `grep -q` can return `141` (`SIGPIPE`). Capture into a variable first (`OUT="$(rad test -j 2)"`).

---

## Memory & platform traps

- **Manual cleanup matters:** `radc` has no GC; call `.drop()` on long-lived `String`/`Vec` values and `free()` on `malloc` buffers. Check with `valgrind --error-exitcode=1 --leak-check=full`.
- **Wayland `SIGPIPE (141)` (`std/gui`):** bind pointer (`caps & 1`) and keyboard (`caps & 2`) only after `wl_seat.capabilities` announces them.
- **`rad dap` is Linux x86_64:** relies on `SYS_ptrace` (`101`) + ELF64 `.symtab`. Yama `ptrace_scope=1` only allows tracing direct children (`rad dap` spawns them itself via `fork` + `PTRACE_TRACEME`).
- **Compiler self-hosting / full-stdlib checks:** run under `systemd-run --user --scope -p MemoryMax=2500M` if system RAM is tight.
