# Rad Compiler Diagnostics (`radc v0.2.6`)

Every diagnostic code emitted by `src/compiler/radc/src/`.

## Contents

- [JSON diagnostic format](#json-diagnostic-format)
- [Diagnostic codes (`E0001`–`E0034`, `W0001`)](#diagnostic-codes)
- [Runtime panics](#runtime-panics)

---

## JSON diagnostic format

`radc file.rad --check --error-format=json` emits one JSON object per line:

```json
{"code":"E0020","severity":"error","message":"...","file":"...","line":2,"col":5,"end_line":2,"end_col":6,"source_line":"..."}
```

Pass `--color never` (or `auto`/`always`) for plain-text output. `rad lsp` forwards these directly to `textDocument/publishDiagnostics`.

---

## Diagnostic codes

| Code | Severity | Source | Meaning & fix |
|---|---|---|---|
| `E0001` | error | lexer / parser | Unexpected character or invalid token; check stray symbols or encoding |
| `E0002` | error | lexer | Unterminated string literal; add closing `"` (or use `r#"..."#`) |
| `E0003` | error | lexer | Unterminated character literal; add closing `'` |
| `E0004` | error | lexer | Unterminated block comment; add closing `*/` |
| `E0005` | error | lexer / expr | Invalid hex escape sequence, or use of moved value (re-bind or borrow instead of consuming twice) |
| `E0010` | error | parser | Expected closing delimiter (e.g. `}`, `)`, `]`) before `EOF` |
| `E0011` | error | parser | Missing separator (`,` / `;` / newline) between statements or struct fields on the same line |
| `E0012` | error | parser | Unexpected token at top level (expected `fn`, `struct`, `actor`, `trait`, `impl`, `enum`, `const`, `import`, `mod`, or `type`) |
| `E0013` | error | parser | Expected token mismatch reported by `expect_tok` |
| `E0014` | error | parser | Malformed expression/statement (e.g., `*p` deref, `if` expression missing `else`, invalid compound-assignment target, loop label on non-loop, bad lambda header) |
| `E0020` | error | sema / codegen | Unresolved identifier or undeclared assignment target (check spelling, imports, or declare with `let`/`var`) |
| `E0021` | error | parser | Assigning to an immutable `let` binding (including compound assignment `+=`); change `let` to `var` |
| `E0022` | error | codegen | Missing required struct field in initializer literal |
| `E0023` | error | codegen | Type mismatch, invalid binary operator operand types, or nonexistent struct field (`no field 'x'`) |
| `E0025` | error | codegen | `break` or `continue` outside a loop, or referencing an unknown loop label |
| `E0027` | error | parser | Redefinition of a function with a body in the same source file |
| `E0028` | error | codegen | Duplicate or invalid label/control-flow declaration |
| `E0029` | error | sema | Ownership / use-after-move error reported by semantic pass |
| `E0030` | error | match parser | Wildcard `_` pattern is not the last arm in `match` |
| `E0031` | error | match parser | Non-exhaustive `match` (add missing arm or `_ => { ... }`) |
| `E0032` | error | decl parser | `impl Trait for Type` is missing a required trait method |
| `E0033` | error | codegen | Generic call argument does not satisfy `<T: Trait>` bound (implement the trait or add `#[derive(...)]`) |
| `E0034` | error | codegen | Calling a non-`pub` function across an external `lib/rad/` package boundary (mark the target `pub`) |
| `W0001` | warning | sema | `var` binding appears unmutated (consider `let`); can false-positive on `var it` mutated by a custom `for..in` iterator or passed by raw pointer |

---

## Runtime panics

All runtime panics print to `stderr` (with ELF64 `.symtab` backtrace when compiled with `-g`) and exit `1`:

| Message | Cause & fix |
|---|---|
| `rad runtime panic: index out of bounds: index N >= len M` | Checked slice/array indexing past end; guard with `if i < a.len` or use `vec.get(i)` |
| `rad runtime panic: attempt to divide by zero` | Integer `/` or `%` by `0`; check divisor first |
| `called Option.unwrap() on a None value` | `.unwrap()` on `Option::None`; use `match`, `if let`, or `??` |
| `contract violation` | Runtime `requires` assertion failed on entry |
