#!/usr/bin/env python3
"""Interleaved benchmark comparing Node agy-dart vs native Blood agy-blood."""
import json
import os
import statistics
import subprocess
import tempfile
import time

NODE_PLUGIN = "/home/xus/.gemini/config/plugins/agy-dart"
BLOOD_BIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "target", "agy-blood"))
RUNS = 9


def measure_cmd(cmd, stdin_data, env, cwd=None):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, input=stdin_data, text=True, capture_output=True, env=env, cwd=cwd, timeout=20)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if p.returncode != 0:
        raise RuntimeError(f"bench command failed ({p.returncode}): {cmd}\nstderr={p.stderr}")
    return dt_ms, p.stdout


def interleaved(label, node_cmd, blood_cmd, stdin_data, node_env, blood_env, cwd, verify_fn):
    # 1 warmup each
    _, no = measure_cmd(node_cmd, stdin_data, node_env, cwd)
    _, bo = measure_cmd(blood_cmd, stdin_data, blood_env, cwd)
    verify_fn(no, bo)
    n_times, b_times = [], []
    for i in range(RUNS):
        if i % 2 == 0:
            t, _ = measure_cmd(node_cmd, stdin_data, node_env, cwd)
            n_times.append(t)
            t, _ = measure_cmd(blood_cmd, stdin_data, blood_env, cwd)
            b_times.append(t)
        else:
            t, _ = measure_cmd(blood_cmd, stdin_data, blood_env, cwd)
            b_times.append(t)
            t, _ = measure_cmd(node_cmd, stdin_data, node_env, cwd)
            n_times.append(t)
    nm = statistics.median(n_times)
    bm = statistics.median(b_times)
    speedup = nm / bm if bm > 0 else 0.0
    print(f"| {label} | {bm:.2f} ms | {nm:.2f} ms | {speedup:.2f}x |")
    return {"label": label, "blood_ms": bm, "node_ms": nm, "speedup": speedup}


def main():
    with tempfile.TemporaryDirectory(prefix="agy-bench-") as tmp:
        with open(os.path.join(tmp, "alpha.blood"), "w") as f:
            f.write("namespace demo\npub fn hello() -> str {\n  \"hello bench world\"\n}\n")
        node_env = {**os.environ, "AGY_DART_DISABLE_COMPILE_CACHE": "1", "AGY_DART_DB_PATH": os.path.join(tmp, "node.db")}
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}

        print("| Workload | agy-blood (median) | Node agy-dart (median) | Speedup |")
        print("| --- | ---: | ---: | ---: |")

        # 1. PreToolUse allow fast path
        pre_payload = json.dumps({"conversationId": "b1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {}}})
        interleaved(
            "PreToolUse allow (fast path)",
            ["node", f"{NODE_PLUGIN}/hooks/pre-tool-use.mjs"],
            [BLOOD_BIN, "hook", "pre-tool-use"],
            pre_payload,
            node_env,
            blood_env,
            tmp,
            lambda n, b: assert_eq(json.loads(n).get("decision"), json.loads(b).get("decision"), "PreToolUse decision"),
        )

        # 2. SessionStart snapshot
        ss_payload = json.dumps({"conversationId": "b1", "cwd": tmp})
        interleaved(
            "SessionStart snapshot",
            ["node", f"{NODE_PLUGIN}/hooks/session-start.mjs"],
            [BLOOD_BIN, "hook", "session-start"],
            ss_payload,
            node_env,
            blood_env,
            tmp,
            lambda n, b: assert_both("injectSteps", n, b),
        )

        # 3. Stop hook (no-db)
        stop_payload = json.dumps({"conversationId": "b1"})
        interleaved(
            "Stop hook (no-db fast exit)",
            ["node", f"{NODE_PLUGIN}/hooks/stop.mjs"],
            [BLOOD_BIN, "hook", "stop"],
            stop_payload,
            {**node_env, "AGY_DART_DB_PATH": os.path.join(tmp, "none-n.db")},
            {**blood_env, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "none-b.db")},
            tmp,
            lambda n, b: assert_eq(json.loads(n).get("decision"), json.loads(b).get("decision"), "Stop decision"),
        )

        # 4. fast MCP init + tools/list + batch_search + read_slices
        fast_reqs = "\n".join(json.dumps(r) for r in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "bench", "version": "1.0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "batch_search", "arguments": {"cwd": tmp, "queries": [{"type": "text", "pattern": "bench"}]}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "read_slices", "arguments": {"cwd": tmp, "lineRanges": ["alpha.blood:1-3"]}}},
        ]) + "\n"
        interleaved(
            "fast MCP (init + search + slice)",
            ["node", f"{NODE_PLUGIN}/fast/mcp-server.mjs"],
            [BLOOD_BIN, "mcp", "fast"],
            fast_reqs,
            node_env,
            blood_env,
            tmp,
            lambda n, b: assert_both("alpha.blood", n, b),
        )

        # 5. context MCP init + ctx_index + ctx_search
        ctx_reqs = "\n".join(json.dumps(r) for r in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "bench", "version": "1.0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "content": "HAProxy handles external TCP forwarding.", "label": "note.md"}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "queries": ["HAProxy"]}}},
        ]) + "\n"
        interleaved(
            "context MCP (init + index + search)",
            ["node", f"{NODE_PLUGIN}/context/server.js"],
            [BLOOD_BIN, "mcp", "context"],
            ctx_reqs,
            node_env,
            blood_env,
            tmp,
            lambda n, b: assert_both("HAProxy", n, b),
        )


def assert_eq(a, b, label):
    if a != b:
        raise AssertionError(f"{label} mismatch: node={a!r} blood={b!r}")


def assert_both(needle, n, b):
    if needle not in n or needle not in b:
        raise AssertionError(f"missing {needle!r} in output")


if __name__ == "__main__":
    main()
