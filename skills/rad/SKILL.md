---
name: rad
description: Write, test, build, and debug Rad (.rad) programs using rad and radc, or work on the Rad compiler and bundled pure-Rad packages. Use whenever a task touches .rad files, rad.toml, rad.lock, radc, rad CLI commands, std/* modules, rad-* packages, or Rad diagnostics. Not for .blood files; blood owns those.
license: MIT
metadata:
  vocabulary: house
---

# Rad

Self-hosted systems language producing zero-dependency `static-pie` Linux x86_64 binaries (via bundled musl + embedded LLVM/LLD) and `wasm32` modules.

- **Inner loop:** edit, run `rad test` (or `radc file.rad --check` for standalone scripts; `radc --test` compiles `#[test]` fns but keeps `main()`).
- **Finish gate (once at end):** `rad check` + `rad test -j 4` + `rad build` (plus `rad verify FILE` for contract proofs).
- **Compiler/repo work:** edit `src/compiler/radc/src/` or `src/tools/rad_pm/src/`, register new `.rad` files in `scripts/rad_sources.env`, then run `REQUIRE_VALGRIND=1 make test` and `make self-host-check` (wrap full-stdlib compiles in `systemd-run --user --scope -p MemoryMax=2500M`).

The `v0.2.6` snapshot matches the syntax below.

## Write this

| Write | Not |
|---|---|
| `let x: i64 = 10` (immutable); `var i: i64 = 0; i += 1` | `let mut i = 0` |
| `pub fn f(var self, x: i64)` (mutating method) | `fn f(&mut self, x: i64)` |
| `pub fn add(a: i64, b: i64) -> i64 { a + b }` | assuming `return` is always required |
| `fn main() -> i32 { 0 }` or `fn main() { }` | `pub fn main() -> u8` |
| `fn main(argc: i32, argv: *raw *raw u8) -> i32` (`argv[0]` is program) | `std.os.args()[0]` |
| `p[0]` / `p[0] = v` (`*raw T` / `*raw var T`) | `*p` (`E0014`) |
| `import std/fs;` / `import "rad-json";` / `import local_mod;` | `import std::fs` or `use std::fs` |
| `Option::Some(x)` / `Option.Some(x)` / `Option::None` | `.Some(x)` / `.None` |
| `let o = m.get("k"); match o { Option::Some(v) => ..., Option::None => ... }` | `m.get("k").is_none()` (loses type) |
| tagged `struct { kind: i32, ... }` for multi-variant unions | multi-payload user `enum` (tag bug) |
| `let f = \|x: i64\| x + 1` or `closure(T) -> U` param | `xs.filter { x => ... }` |
| `f"hi {name} ({x + 1})"` (or `println("x={x}")`) | `"hi $name"` |
| `s.as_ptr() as str` when passing `String` to a `str` param | passing `String` bare to `str` |
| `import std/str;` (`str_trim`, `str_split`, `str_to_upper`) | calling `.trim()` / `.to_upper()` unimported |
| `Vec.new()` / `[]` (`v.len` field or `v.len()`), `v.get(i)` | `Vec::new<T>()` |
| `opt ?? fallback`, `x \|> f(a)`, `'outer: for r in 0..n { break 'outer }` | `opt.unwrap_or_else { ... }` |
| `#[derive(Debug, Clone, PartialEq)]`, `#[test]`, `#[bench]`, `#[export]` | `@derive(Copy)` |
| `fn show<T: Debug>(x: T)`, `fn draw(d: dyn Drawable)` | `impl Debug` param syntax |
| `r"C:\a\b"`, `r#"say "hi""#`, `0o755`, `[7; 5]`, `defer { ... }` | `b"..."` |

Comments: `//`, `///` (doc), and `/* ... */`. Semicolons are optional across lines, required between statements on one line (`E0011`). Idioms: default params `fn f(x: i64, off: i64 = 5)`, `if let Option::Some(v) = o { ... }`, `while let`, tuple destructuring `let (q, r) = divmod(a, b)`, duck-typed custom iterators (`pub fn next(var self) -> Option<T>` in `for v in it`), `type Alias = ...`. Only import the specific `std/<mod>` or `"rad-<pkg>"` you need (not `core/lib` + `std/lib` together).

## Everyday `std` & `alloc` signatures

```text
Built into radc header (no import needed):
  print(str) println(str) eprintln(str) panic(str) input(str)->String parse_int(str)->i64
  malloc(usize)->*raw var u8 free(*raw var u8) realloc(*raw var u8,usize)->*raw var u8
  size_of() size_of_val(T) null() null_var() is_null(ptr)->i32 ptr_read(ptr)->i64 ptr_write(ptr,i64)
  read_volatile(ptr)->i64 write_volatile(ptr,i64) offset(ptr,i64)->ptr swap(a,b) syscall0..6(...)
  atomic_{load,store,fetch_add,fetch_sub,swap,compare_exchange}_{i32,i64}
  String: .new() .from_str(str) .len()->usize .capacity()->usize .is_empty()->bool .clear()
          .push_byte(u8) .push_str(str) .as_ptr()->*raw u8 .to_int()->i64 .parse_int()->i64 .drop()
  Vec:    .new() vec_from([]T) .push(T) .pop()->Option<T> .get(usize)->Option<T> .len()->usize
          .clear() .is_empty()->bool .capacity()->usize .reverse() .map(f) .filter(f) .for_each(f) .drop()
  Option: Option::Some(T)/Option::None .is_some()->bool .is_none()->bool .unwrap()->T .unwrap_or(T)->T
  Result: Result::Ok(T)/Result::Err(E) .is_ok()->bool .is_err()->bool .unwrap()->T .unwrap_or(T)->T

core/option, core/result (extra methods when imported):
  Option: .expect(str) .ok_or(E) .map(closure) .and_then(closure) .unwrap_or_else(closure) .filter(closure) .contains(T)
  Result: .expect(str) .unwrap_err() .ok()->Option<T> .err()->Option<E> .map(closure) .map_err(closure) .and_then(closure)

alloc/string (methods beyond radc header; or use std/str free functions):
  .from_raw(*raw u8,usize) .push_char(char) .get_byte(usize)->Option<u8> .clone_str()->String
  .equals(str) .starts_with(str) .ends_with(str) .contains(str) .index_of(str)->i64
  .substring(usize,usize) .trim() .trim_start() .trim_end() .to_upper() .to_lower() .replace(str,str) .split(str) .lines()

alloc/hash:
  HashMap<K,V>: .new() .insert_entry(K,V)->Option<V> .get_val(K)->Option<V> .contains_key(K)->bool .free_hashmap()
  HashSet<T>:   .new() .insert_item(T)->bool .contains(T)->bool .free_hashset()
  StringHashMap<V>: .new() .put(str,V)->Option<V> .lookup(str)->Option<V> .has_key(str)->bool .len() .is_empty() .free_strmap()

std/str (free functions, take str):
  str_trim(str)->String str_trim_start str_trim_end str_to_upper str_to_lower str_substr(str,usize,usize)
  str_index_of(str,str)->i64 str_last_index_of str_count str_replace str_split(str,str)->Vec<String>
  str_lines(str)->Vec<String> str_join(Vec<String>,str)->String str_repeat str_pad_left str_pad_right str_reverse str_cmp

std/fs:
  read_file(str)->Option<String> write_file(str,str)->bool remove_file(str)->bool
  exists(str)->bool is_dir(str)->bool is_file(str)->bool make_dir(str)->bool make_dir_p(str)->bool remove_dir(str)->bool
  File: .open(str,str) .create(str) .open_read(str) .open_write(str) .open_append(str) .write_str(str) .read_to_string() .flush() .close()
  Fs: .exists .is_dir .is_file .make_dir .make_dir_p .remove_file .remove_dir .copy_file .read_file .write_file .temp_dir .metadata .read_dir .walk_dir

std/io, std/env, std/process, std/time:
  std/io: print(str) println(str) eprint(str) eprintln(str) | Stdin.read_byte()->Option<u8> Stdout/Stderr.write_{str,line}
  std/env: get(str)->Option<String> set(str,str)->bool vars()->Vec<String>
  std/process: Command.new(str) .arg(str) .args([]str) .current_dir(str) .env(str,str) .stdin_piped() .stdout_captured() .stderr_captured() .spawn()->Option<ChildProcess>
               ChildProcess: .id()->i32 .wait()->i32 .kill(i32)->bool .write_stdin(str)->i64 .close_stdin() .read_stdout()->String
  std/time: Duration.{zero,from_nanos,from_micros,from_millis,from_secs} .as_{nanos,micros,millis,secs,secs_f64} | Instant .elapsed() | sleep(Duration) sleep_ms(u64)

std/net, std/http, std/ini, std/glob:
  std/net: lookup_host(str)->Option<String> | TcpStream.connect(str,u16)->Option<TcpStream> .write_str(str) .read(*raw var u8,usize)->i64 .close()
           TcpListener.bind(str,u16)->Option<TcpListener> .accept()->Option<TcpStream> | UdpSocket.bind/connect/send_to/recv
  std/http: parse_http_request(str)->Option<HttpRequest> parse_http_response(str)->Option<HttpResponse>
            HttpResponse.{ok,json,html,not_found,bad_request,internal_error} .to_wire() | HttpRouter.{new,add_route,get,post,match_route}
  std/ini: IniDoc.parse(str)->IniDoc .set(sec,k,v) .get(sec,k)->Option<String> .get_bool(sec,k,bool)->bool .to_string()->String
  std/glob: glob_match(pat:str,text:str)->bool glob_filter(pat:str,Vec<String>)->Vec<String>

Bundled package APIs (import "<pkg>";):
  "rad-args": ArgParser.new(prog,desc) .add_flag(s,l,d) .add_opt(s,l,d,def) .add_subcommand(n,d) .parse(argc,argv)->bool .get_flag .get_opt .get_positional .print_help
  "rad-json": JsonValue.{null,bool,number,string,array,object} .set(k,v) .add(v) .get(k)->Option<JsonValue> .get_str/get_i64/get_bool .stringify() .stringify_pretty(n) | json_parse(str)->Option<JsonValue>
  "rad-toml": TomlValue.parse(str)->TomlValue .get(path)->Option<TomlValue> .get_str(path)->str .as_{str,int,float,bool}()
  "rad-http": parse_url(str) http_get(str)->Option<HttpResponse> http_post(url,body,ct) | HttpServer.bind(port) .accept_client() .send_response(fd,code,text,ct,body)
  "rad-wasm": WasmModule.decode(Vec<u8>)->Option<WasmModule> | WasmVm.instantiate(m) .set_args(Vec<String>) .call(name,Vec<i64>)->Option<i64> .get_stdout()->String
```

## Already Exists

Import `"rad-<name>"` (bundled under `lib/rad/`) or `std/<mod>` instead of reimplementing (43 `rad-*` packages, zero external deps except optional `rad-sqlite` static `libsqlite3.a`):

- **CLI, test & logging:** `rad-args`, `rad-test`, `rad-log`, `rad-diff`
- **Formats & docs:** `rad-json`, `rad-toml`, `rad-yaml`, `rad-xml`, `rad-csv` (`std/csv`), `rad-msgpack`, `rad-proto`, `rad-markdown`, `rad-tmpl`, `rad-pdf`, `rad-svg` | `std/ini`, `std/dotenv`, `std/base32`, `std/base64`, `std/hex`
- **Data, storage & search:** `rad-sql`, `rad-sqlite`, `rad-parquet`, `rad-table`, `rad-search`, `rad-graph`, `rad-crdt`, `rad-zip` | `std/kv`, `std/arrow`, `std/tar`, `std/compress`, `std/bitset`, `std/bloom`, `std/ringbuf`, `std/heap`, `std/sort`
- **Net, web & distributed:** `rad-http`, `rad-raft` | `std/net`, `std/http`, `std/tls`, `std/url`, `std/dom`, `std/event`, `std/cluster`, `std/cron` (`rad-cron`)
- **UI, graphics, physics & audio:** `rad-gui`, `rad-tui`, `rad-gfx`, `rad-gpu`, `rad-image`, `rad-font`, `rad-sound`, `rad-dsp`, `rad-physics` | `std/gui`, `std/gpu`, `std/terminal`, `std/keyboard`, `std/console`
- **Security, VM, AI & systems:** `rad-crypto`, `rad-pki`, `rad-zk`, `rad-wasm`, `rad-eval`, `rad-ml`, `rad-ecs`, `rad-regex`, `rad-math` | `std/sha256`, `std/uuid`, `std/semver`, `std/metrics`, `std/random`, `std/simd`, `std/smt`, `std/mir`, `std/jit`, `std/elf`, `std/macho`, `std/pe`, `std/wasm_vm`, `std/kernel`, `std/actor`, `std/arc`, `std/async`, `std/task`, `std/thread`, `std/channel`, `std/sync`, `std/effect`, `std/glob`, `std/path`, `std/unicode`, `std/datetime`, `std/stats`

## A project

Start: `rad new app && cd app && rad test` (library: `rad new mylib --lib`). Minimal `rad.toml`:

```toml
[package]
name = "app"
version = "0.1.0"
edition = "2026"

[dependencies]
```

Layout: `src/main.rad` (binary), `src/lib.rad` (library), `tests/*.rad` (integration tests), `benches/*.rad` (`#[bench]`), `rad.lock` (SHA-256 checksums), `target/`. Workspaces use `[workspace]` with `members = ["crates/*"]`. `radc` has **no `-I` flag**; resolve bundled packages with `import "rad-<name>";` and stdlib with `import std/<mod>;`.

## Ownership

- **Zero-GC manual + scoped drops:** `String` and `Vec<T>` are 24-byte `{ ptr, cap, len }` heap structs. Move tracking flags use-after-move (`E0005` / `E0029`); `defer { ... }` runs cleanup on structured exits. Call `.drop()` / `free()` in loops or long-lived code; verify leaks with `valgrind --error-exitcode=1 --leak-check=full`.
- **Sharing & raw memory:** `std/arc` provides atomic RC; `atomic_*` intrinsics provide `seq_cst` ops. Raw pointers `*raw T` / `*raw var T` are unchecked; dynamic slices `[]T` and arrays trap on OOB and `/ 0` / `% 0`.
- **Visibility:** `pub` marks exports; calling a non-`pub` function in an external `lib/rad/` module emits `E0034`.

## Pitfalls

- **Unimported methods compile to undefined LLVM symbols:** `String.trim()`/`.to_upper()`/`.contains()`/`.split()` need `import alloc/string;` or use `std/str` free functions (`str_trim`, `str_to_upper`, `str_split`).
- **Chained `Option` calls lose receiver type:** bind `let o = map.get("k")` before `.is_none()` / `.unwrap()` / `match`.
- **Multi-payload user `enum`s:** `match` checks `s != 0` on the first payload arm (so variant 1 hits variant 0's arm); use a tagged `struct` with `kind: i32` for multi-variant unions. Built-in `Option`/`Result`, fieldless enums, and 1-payload enums (`enum State { Off, On(i64) }`) work cleanly.
- **`f"{ok}"` prints `1`/`0`** for `bool` (not `true`/`false`). `f64 as i64` does `fptosi`, not IEEE-754 bitcast.
- **`radc --test` keeps `main()`:** use `rad test` to generate and run the `#[test]` runner harness.
- **`W0001` false positive on `var it`** passed into a custom iterator `for v in it`; harmless warning.
- **`import core/lib; import std/lib;` together** uses >1 GB RAM during codegen; import only needed modules.
- **No `std/async_http` or `std/snark`** (use `std/http`, `std/zk`/`"rad-zk"`). No `radc -I`. [traps.md](references/traps.md).

## The CLI

`radc --help` / `rad --help`. Also active in `rad_pm/src/main.rad` (even where omitted from `rad --help`): `dap`, `wasm`, `watch`, `test -j`, `doc --serve`.

| Question | Command |
|---|---|
| Start, inspect, doctor | `rad new <name> [--lib]` / `rad init` / `rad doctor` / `rad --version` / `radc --version` |
| Check & format | `rad check` / `radc file.rad --check [--error-format=json]` / `rad fmt [--check \| --stdout]` |
| Build & run | `rad build [--release]` / `rad run [--release \| --jit]` / `radc f.rad -O0\|-O2\|-O3\|-Oz [-flto] [-s] [-g] [-c \| --emit-llvm] [--target=wasm32-unknown-unknown\|wasm32-wasi] [-o out]` |
| Test & bench | `rad test [-j N] [--filter S] [--junit PATH] [--json] [--doc]` / `rad bench [--json] [--save-baseline N] [--baseline N]` |
| Docs, verify, REPL, Wasm | `rad doc [--output DIR] [--open] [--serve [PORT] [--once]]` / `rad verify <file> [--smt2]` / `rad repl` / `rad wasm <file.wasm> [--fn name]` / `rad watch [build\|test\|run] [--once]` |
| Debug & IDE | `rad lsp` (stdio JSON-RPC, call hierarchy) / `rad dap` (Linux x86_64 `ptrace` + ELF64 `.symtab`) |
| Packages & audit | `rad add\|remove\|update\|fetch\|install [-g] [--locked]\|search\|info\|list\|tree\|outdated\|publish [--confirm]` / `rad cache [list\|clean]` / `rad audit` / `rad toolchain` |

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/GamerxIOEPB/rad-lang/main/install.sh | sh
export PATH="$HOME/.rad/bin:$PATH"
radc --version && rad --version && rad doctor
```

Installs self-contained `radc`, `rad`, musl sysroot, and bundled `lib/rad/` into `~/.rad`. From a repo checkout: `make radc rad && make install` (requires `clang++`, `llvm-dev`, `lld`; `REQUIRE_VALGRIND=1 make test` verifies leaks).

## Where to read next

| Need | Read |
|---|---|
| Full syntax, types, generics, traits, closures, GUI, GPU, syscalls | [references/language.md](references/language.md) |
| Compiler error & warning codes (`E0001`–`E0034`, `W0001`) | [references/errors.md](references/errors.md) |
| Real parser/codegen/runtime/CLI traps & workarounds | [references/traps.md](references/traps.md) |
| Verified runnable programs | `examples/{hello,idioms,collections,io_and_data,testing}.rad`, `examples/cli/main.rad` |
