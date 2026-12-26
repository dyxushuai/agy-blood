#!/usr/bin/env python3
"""Honest dual-mode benchmark: warm-cache Node, cold-cache Node, and steady-state MCP vs agy-blood."""
import argparse
import json
import os
import statistics
import subprocess
import tempfile
import time

DEFAULT_NODE_PLUGIN = os.path.expanduser("~/.gemini/config/plugins/agy-dart")
BLOOD_BIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "target", "agy-blood"))
COLD_RUNS = 11
STEADY_RUNS = 20


def p95(values):
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round(0.95 * (len(s) - 1)))))
    return s[idx]


def measure_cmd(cmd, stdin_data, env, cwd=None):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, input=stdin_data, text=True, capture_output=True, env=env, cwd=cwd, timeout=20)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if p.returncode != 0:
        raise RuntimeError(f"bench command failed ({p.returncode}): {cmd}\nstderr={p.stderr}")
    return dt_ms, p.stdout


def interleaved_cli(label, node_cmd, blood_cmd, stdin_data, node_env, blood_env, cwd, verify_fn):
    _, no = measure_cmd(node_cmd, stdin_data, node_env, cwd)
    _, bo = measure_cmd(blood_cmd, stdin_data, blood_env, cwd)
    verify_fn(no, bo)
    n_times, b_times = [], []
    for i in range(COLD_RUNS):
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
    nm, bm = statistics.median(n_times), statistics.median(b_times)
    speedup = nm / bm if bm > 0 else 0.0
    print(f"| {label} | {bm:.2f} / {p95(b_times):.2f} ms | {nm:.2f} / {p95(n_times):.2f} ms | {speedup:.2f}x |")


def run_steady_mcp(label, node_cmd, blood_cmd, init_req, call_req_fn, node_env, blood_env, cwd, seed_req=None):
    n_proc = subprocess.Popen(node_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=node_env)
    b_proc = subprocess.Popen(blood_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=blood_env)
    try:
        def rpc(proc, obj):
            proc.stdin.write(json.dumps(obj) + "\n")
            proc.stdin.flush()
            if "id" not in obj:
                return None
            line = proc.stdout.readline()
            return json.loads(line)

        rpc(n_proc, init_req)
        rpc(b_proc, init_req)
        rpc(n_proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        rpc(b_proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        if seed_req is not None:
            rpc(n_proc, seed_req)
            rpc(b_proc, seed_req)
        # Warmup
        rpc(n_proc, call_req_fn(2))
        rpc(b_proc, call_req_fn(2))

        n_times, b_times = [], []
        for i in range(STEADY_RUNS):
            rid = 10 + i
            req = call_req_fn(rid)
            if i % 2 == 0:
                t0 = time.perf_counter(); rpc(n_proc, req); n_times.append((time.perf_counter() - t0) * 1000.0)
                t0 = time.perf_counter(); rpc(b_proc, req); b_times.append((time.perf_counter() - t0) * 1000.0)
            else:
                t0 = time.perf_counter(); rpc(b_proc, req); b_times.append((time.perf_counter() - t0) * 1000.0)
                t0 = time.perf_counter(); rpc(n_proc, req); n_times.append((time.perf_counter() - t0) * 1000.0)
        nm, bm = statistics.median(n_times), statistics.median(b_times)
        speedup = nm / bm if bm > 0 else 0.0
        print(f"| {label} | {bm:.2f} / {p95(b_times):.2f} ms | {nm:.2f} / {p95(n_times):.2f} ms | {speedup:.2f}x |")
    finally:
        for p in (n_proc, b_proc):
            try:
                p.stdin.close()
                p.terminate()
                p.wait(timeout=3)
            except Exception:
                p.kill()


def assert_eq(a, b, label):
    if a != b:
        raise AssertionError(f"{label} mismatch: node={a!r} blood={b!r}")


def assert_both(needle, n, b):
    if needle not in n or needle not in b:
        raise AssertionError(f"missing {needle!r} in output")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node-plugin", default=DEFAULT_NODE_PLUGIN)
    args = ap.parse_args()
    node_plugin = args.node_plugin

    with tempfile.TemporaryDirectory(prefix="agy-bench-") as tmp:
        with open(os.path.join(tmp, "alpha.blood"), "w") as f:
            f.write("namespace demo\npub fn hello() -> str {\n  \"hello bench world\"\n}\n")
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}
        node_warm_env = {**os.environ, "AGY_DART_DB_PATH": os.path.join(tmp, "node-warm.db")}
        node_cold_env = {**os.environ, "AGY_DART_DISABLE_COMPILE_CACHE": "1", "AGY_DART_DB_PATH": os.path.join(tmp, "node-cold.db")}

        pre_payload = json.dumps({"conversationId": "b1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {}}})
        ss_payload = json.dumps({"conversationId": "b1", "cwd": tmp})
        stop_payload = json.dumps({"conversationId": "b1"})
        init_req = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "bench", "version": "1.0"}}}

        for title, n_env in (
            ("1. Cold Spawn vs Node (compile cache ON, 11 interleaved runs)", node_warm_env),
            ("2. Cold Spawn vs Node (AGY_DART_DISABLE_COMPILE_CACHE=1, 11 interleaved runs)", node_cold_env),
        ):
            print(f"\n### {title}")
            print("| Workload | agy-blood (med / p95) | Node agy-dart (med / p95) | Speedup (med) |")
            print("| --- | ---: | ---: | ---: |")
            interleaved_cli("PreToolUse allow (fast path)", ["node", f"{node_plugin}/hooks/pre-tool-use.mjs"], [BLOOD_BIN, "hook", "pre-tool-use"], pre_payload, n_env, blood_env, tmp, lambda n, b: assert_eq(json.loads(n).get("decision"), json.loads(b).get("decision"), "PreToolUse"))
            interleaved_cli("SessionStart snapshot", ["node", f"{node_plugin}/hooks/session-start.mjs"], [BLOOD_BIN, "hook", "session-start"], ss_payload, n_env, blood_env, tmp, lambda n, b: assert_both("injectSteps", n, b))
            interleaved_cli("Stop hook (no-db fast exit)", ["node", f"{node_plugin}/hooks/stop.mjs"], [BLOOD_BIN, "hook", "stop"], stop_payload, {**n_env, "AGY_DART_DB_PATH": os.path.join(tmp, "none-n.db")}, {**blood_env, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "none-b.db")}, tmp, lambda n, b: assert_eq(json.loads(n).get("decision"), json.loads(b).get("decision"), "Stop"))

        print("\n### 3. Steady-State Persistent MCP Server (20 interleaved calls)")
        print("| Workload | agy-blood (med / p95) | Node agy-dart (med / p95) | Speedup (med) |")
        print("| --- | ---: | ---: | ---: |")
        run_steady_mcp(
            "fast MCP: batch_search",
            ["node", f"{node_plugin}/fast/mcp-server.mjs"],
            [BLOOD_BIN, "mcp", "fast"],
            init_req,
            lambda rid: {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": "batch_search", "arguments": {"cwd": tmp, "queries": [{"type": "text", "pattern": "bench"}]}}},
            node_warm_env,
            blood_env,
            tmp,
        )
        run_steady_mcp(
            "context MCP: ctx_search (indexed)",
            ["node", f"{node_plugin}/context/server.js"],
            [BLOOD_BIN, "mcp", "context"],
            init_req,
            lambda rid: {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "queries": ["HAProxy"]}}},
            node_warm_env,
            blood_env,
            tmp,
            seed_req={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "content": "HAProxy handles external TCP forwarding for the router.", "label": "note.md"}}},
        )


if __name__ == "__main__":
    main()
