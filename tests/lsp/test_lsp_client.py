#!/usr/bin/env python3
"""
tests/lsp/test_lsp_client.py — Comprehensive Automated Test Suite for `rad lsp`
Validates stdio JSON-RPC 2.0 protocol, capabilities, diagnostics, completion,
hover, definition, document symbols, formatting, and lifecycle methods.
"""

import json
import subprocess
import sys
import time

def send_rpc(proc, msg_dict):
    content = json.dumps(msg_dict).encode("utf-8")
    header = f"Content-Length: {len(content)}\r\n\r\n".encode("utf-8")
    proc.stdin.write(header + content)
    proc.stdin.flush()

def read_rpc(proc, timeout=3.0):
    start = time.time()
    header_line = b""
    content_len = 0
    # Read headers
    while True:
        if time.time() - start > timeout:
            raise TimeoutError("Timed out waiting for LSP response header")
        line = proc.stdout.readline()
        if not line:
            return None
        line_str = line.decode("utf-8")
        if line_str.startswith("Content-Length:"):
            content_len = int(line_str.split(":")[1].strip())
        elif line_str in ("\r\n", "\n"):
            break

    if content_len == 0:
        return None

    # Read body
    body = proc.stdout.read(content_len)
    return json.loads(body.decode("utf-8"))

def main():
    print("==> Launching `rad lsp` process...")
    proc = subprocess.Popen(
        ["./bin/rad", "lsp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    try:
        # 1. Test `initialize`
        print("==> [1/7] Testing `initialize` request...")
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "processId": None,
                "rootUri": "file:///workspace",
                "capabilities": {}
            }
        }
        send_rpc(proc, init_req)
        init_resp = read_rpc(proc)
        print("    Initialize response:", json.dumps(init_resp, indent=2))
        assert init_resp is not None, "No initialize response received"
        assert init_resp.get("id") == 1
        capabilities = init_resp.get("result", {}).get("capabilities", {})
        assert capabilities.get("textDocumentSync") == 1, "textDocumentSync capability missing"
        assert capabilities.get("hoverProvider") is True, "hoverProvider missing"
        assert "signatureHelpProvider" in capabilities, "signatureHelpProvider missing"
        assert capabilities.get("definitionProvider") is True, "definitionProvider missing"
        assert capabilities.get("referencesProvider") is True, "referencesProvider missing"
        assert capabilities.get("documentSymbolProvider") is True, "documentSymbolProvider missing"
        assert capabilities.get("documentFormattingProvider") is True, "documentFormattingProvider missing"
        assert "completionProvider" in capabilities, "completionProvider missing"
        print("    [✓] `initialize` returned correct server capabilities")

        # 2. Test `initialized` notification
        print("==> [2/7] Testing `initialized` notification...")
        send_rpc(proc, {"jsonrpc": "2.0", "method": "initialized", "params": {}})

        # 3. Test `textDocument/didOpen` diagnostics
        print("==> [3/7] Testing `textDocument/didOpen` & diagnostics...")
        valid_rad_code = "fn main() {\n    let msg = \"Hello Rad!\";\n    println(\"{}\", msg);\n}\n"
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///workspace/test.rad",
                    "languageId": "rad",
                    "version": 1,
                    "text": valid_rad_code
                }
            }
        })
        diag_notif = read_rpc(proc)
        print("    Diagnostics notification:", json.dumps(diag_notif, indent=2))
        assert diag_notif is not None
        assert diag_notif.get("method") == "textDocument/publishDiagnostics"
        diags = diag_notif.get("params", {}).get("diagnostics", [])
        assert len(diags) == 0, f"Expected 0 diagnostics for valid code, got: {diags}"
        print("    [✓] `textDocument/publishDiagnostics` emitted 0 diagnostics for clean code")

        # 3a. Test full semantic tokens (regression: String/str ABI mismatch)
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "textDocument/semanticTokens/full",
            "params": {"textDocument": {"uri": "file:///workspace/test.rad"}}
        })
        semantic_resp = read_rpc(proc)
        assert semantic_resp.get("id") == 15
        semantic_data = semantic_resp.get("result", {}).get("data", [])
        assert len(semantic_data) > 0 and len(semantic_data) % 5 == 0, (
            f"Expected encoded semantic tokens, got: {semantic_resp}"
        )
        print("    [✓] `textDocument/semanticTokens/full` returned encoded tokens")

        # 3b. Test inlay hints (same String/str ABI regression class)
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 16,
            "method": "textDocument/inlayHint",
            "params": {"textDocument": {"uri": "file:///workspace/test.rad"}}
        })
        inlay_resp = read_rpc(proc)
        assert inlay_resp.get("id") == 16
        inlay_hints = inlay_resp.get("result", [])
        assert any(hint.get("label") == ": str" for hint in inlay_hints), (
            f"Expected inferred string type hint, got: {inlay_resp}"
        )
        print("    [✓] `textDocument/inlayHint` returned inferred type hints")

        # 4. Test `textDocument/hover`
        print("==> [4/7] Testing `textDocument/hover`...")
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "textDocument/hover",
            "params": {
                "textDocument": {"uri": "file:///workspace/test.rad"},
                "position": {"line": 0, "character": 1} # on 'fn'
            }
        })
        hover_resp = read_rpc(proc)
        print("    Hover response:", json.dumps(hover_resp, indent=2))
        assert hover_resp.get("id") == 2
        hover_contents = hover_resp.get("result", {}).get("contents", {})
        assert "Keyword `fn`" in hover_contents.get("value", "")
        print("    [✓] `textDocument/hover` returned valid markdown documentation")

        # 5. Test `textDocument/completion`
        print("==> [5/7] Testing `textDocument/completion`...")
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/completion",
            "params": {
                "textDocument": {"uri": "file:///workspace/test.rad"},
                "position": {"line": 1, "character": 4}
            }
        })
        comp_resp = read_rpc(proc)
        assert comp_resp.get("id") == 3
        res_data = comp_resp.get("result", [])
        if isinstance(res_data, list):
            items = res_data
        else:
            items = res_data.get("items", [])
        labels = [item.get("label") for item in items]
        print(f"    Completions count: {len(labels)}, sample: {labels[:8]}")
        assert "fn" in labels
        assert "let" in labels
        assert "var" in labels
        assert "println" in labels
        assert "i64" in labels
        print("    [✓] `textDocument/completion` returned standard keywords and types")

        # 6. Test `textDocument/documentSymbol`
        print("==> [6/7] Testing `textDocument/documentSymbol`...")
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "textDocument/documentSymbol",
            "params": {
                "textDocument": {"uri": "file:///workspace/test.rad"}
            }
        })
        sym_resp = read_rpc(proc)
        assert sym_resp.get("id") == 4
        symbols = sym_resp.get("result", [])
        sym_names = [s.get("name") for s in symbols]
        print("    Document symbols:", sym_names)
        assert "main" in sym_names
        print("    [✓] `textDocument/documentSymbol` returned symbol outline")

        # 7. Test `textDocument/formatting`
        print("==> [7/7] Testing `textDocument/formatting`...")
        unformatted_code = "fn   add(a:i64,b:i64)->i64\n{\nreturn a+b;\n}\n"
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": "file:///workspace/test.rad", "version": 2},
                "contentChanges": [{"text": unformatted_code}]
            }
        })
        # Did change might trigger diagnostics
        # Send formatting request
        send_rpc(proc, {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "textDocument/formatting",
            "params": {
                "textDocument": {"uri": "file:///workspace/test.rad"},
                "options": {"tabSize": 4, "insertSpaces": True}
            }
        })
        # Consume any publishDiagnostics notification before reading response 5
        resp = read_rpc(proc)
        while resp.get("method") == "textDocument/publishDiagnostics":
            resp = read_rpc(proc)

        assert resp.get("id") == 5
        edits = resp.get("result", [])
        print("    Formatting edits count:", len(edits))
        assert len(edits) > 0
        new_text = edits[0].get("newText", "")
        print("    Formatted text from LSP:\n" + new_text)
        assert "fn add(a: i64, b: i64) -> i64 {" in new_text
        print("    [✓] `textDocument/formatting` returned correctly formatted text")

        # 8. Test multi-file `textDocument/definition` & multiline `///` `textDocument/hover`
        print("==> [8/8] Testing multi-file `textDocument/definition` & docstring `textDocument/hover`...")
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            helper_path = os.path.join(tmpdir, "helper.rad")
            main_path = os.path.join(tmpdir, "main.rad")
            with open(helper_path, "w") as hf:
                hf.write(
                    "/// Computes the sum of two integers.\n"
                    "/// Returns a + b.\n"
                    "pub fn compute_sum(a: i64, b: i64) -> i64 {\n"
                    "    return a + b\n"
                    "}\n"
                    "pub fn compute_sum_extra() -> i64 { return 0 }\n"
                )
            main_code = (
                "import helper;\n"
                "/// Local greeting helper.\n"
                "fn greet_user() -> i64 { return 1 }\n"
                "fn greet_user_v2() -> i64 { return 2 }\n"
                "fn main() {\n"
                "    let x = helper::compute_sum(1, 2)\n"
                "    let y = greet_user()\n"
                "}\n"
            )
            with open(main_path, "w") as mf:
                mf.write(main_code)

            main_uri = f"file://{main_path}"
            helper_uri = f"file://{helper_path}"
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": main_uri,
                        "languageId": "rad",
                        "version": 1,
                        "text": main_code
                    }
                }
            })
            diag_m = read_rpc(proc)
            assert diag_m.get("method") == "textDocument/publishDiagnostics"

            # 8a. Cross-file definition for `helper::compute_sum` on line 5
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "textDocument/definition",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 5, "character": 22}
                }
            })
            def_resp = read_rpc(proc)
            assert def_resp.get("id") == 7
            def_res = def_resp.get("result")
            assert def_res is not None, f"Expected definition result, got None"
            assert def_res.get("uri") == helper_uri, f"Expected {helper_uri}, got {def_res.get('uri')}"
            assert def_res.get("range", {}).get("start", {}).get("line") == 2
            print("    [✓] Multi-file `textDocument/definition` resolved `helper::compute_sum`")

            # 8b. Cross-file multiline docstring hover for `helper::compute_sum`
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "textDocument/hover",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 5, "character": 22}
                }
            })
            h_cross = read_rpc(proc)
            assert h_cross.get("id") == 8
            h_cross_val = h_cross.get("result", {}).get("contents", {}).get("value", "")
            assert "Computes the sum of two integers." in h_cross_val
            assert "Returns a + b." in h_cross_val
            assert "pub fn compute_sum(a: i64, b: i64) -> i64" in h_cross_val
            print("    [✓] Cross-file `textDocument/hover` returned multiline docstrings & signature")

            # 8c. Local hover with word-boundary check (`greet_user` vs `greet_user_v2`)
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "textDocument/hover",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 6, "character": 14}
                }
            })
            h_local = read_rpc(proc)
            assert h_local.get("id") == 9
            h_local_val = h_local.get("result", {}).get("contents", {}).get("value", "")
            assert "Local greeting helper." in h_local_val
            assert "fn greet_user()" in h_local_val
            assert "greet_user_v2" not in h_local_val
            print("    [✓] Local `textDocument/hover` respected word boundaries")

            # 8d. Cross-file `textDocument/references` for `compute_sum`
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "textDocument/references",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 5, "character": 22}
                }
            })
            ref_resp = read_rpc(proc)
            assert ref_resp.get("id") == 10
            refs = ref_resp.get("result", [])
            ref_uris = [r.get("uri") for r in refs]
            assert main_uri in ref_uris and helper_uri in ref_uris, f"Expected both URIs in refs, got {ref_uris}"
            print("    [✓] `textDocument/references` found cross-file occurrences")

            # 8e. `textDocument/documentSymbol` includes `pub fn` and `enum`
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": helper_uri,
                        "languageId": "rad",
                        "version": 1,
                        "text": (
                            "pub enum Mode { Fast, Safe }\n"
                            "pub fn compute_sum(a: i64, b: i64) -> i64 { return a + b }\n"
                        )
                    }
                }
            })
            _ = read_rpc(proc)
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "textDocument/documentSymbol",
                "params": {"textDocument": {"uri": helper_uri}}
            })
            hsym_resp = read_rpc(proc)
            assert hsym_resp.get("id") == 11
            hsym_names = [s.get("name") for s in hsym_resp.get("result", [])]
            assert "Mode" in hsym_names and "compute_sum" in hsym_names, f"Missing symbols: {hsym_names}"
            print("    [✓] `textDocument/documentSymbol` reported `pub enum` and `pub fn`")

            # 8f. Qualified `helper::` completion
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "textDocument/completion",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 5, "character": 20}
                }
            })
            qcomp_resp = read_rpc(proc)
            assert qcomp_resp.get("id") == 12
            qcomp_labels = [it.get("label") for it in qcomp_resp.get("result", [])]
            assert "compute_sum" in qcomp_labels and "compute_sum_extra" in qcomp_labels
            print("    [✓] Qualified `helper::` `textDocument/completion` returned module symbols")

            # 8g. Cross-file `textDocument/signatureHelp` inside `helper::compute_sum(1, 2)`
            send_rpc(proc, {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "textDocument/signatureHelp",
                "params": {
                    "textDocument": {"uri": main_uri},
                    "position": {"line": 5, "character": 34}
                }
            })
            sig_resp = read_rpc(proc)
            assert sig_resp.get("id") == 13
            sig_res = sig_resp.get("result")
            assert sig_res is not None, "Expected signatureHelp result"
            assert sig_res.get("activeParameter") == 1, f"Expected activeParameter=1, got {sig_res}"
            sigs = sig_res.get("signatures", [])
            assert len(sigs) == 1
            assert "pub fn compute_sum(a: i64, b: i64) -> i64" in sigs[0].get("label", "")
            assert len(sigs[0].get("parameters", [])) == 2
            print("    [✓] Cross-file `textDocument/signatureHelp` returned parameter hints & activeParameter")

        # Shutdown & exit
        print("==> Testing `shutdown` and `exit`...")
        send_rpc(proc, {"jsonrpc": "2.0", "id": 14, "method": "shutdown", "params": {}})
        shut_resp = read_rpc(proc)
        assert shut_resp.get("id") == 14
        assert shut_resp.get("result") is None

        send_rpc(proc, {"jsonrpc": "2.0", "method": "exit", "params": {}})
        proc.wait(timeout=2.0)
        assert proc.returncode == 0
        print("    [✓] Clean LSP server exit code 0")

        print("\n=======================================================")
        print("ALL 8 RAD LANGUAGE SERVER (LSP) TESTS PASSED CLEANLY!")
        print("=======================================================")

    finally:
        if proc.poll() is None:
            proc.kill()

if __name__ == "__main__":
    main()
