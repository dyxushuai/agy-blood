#!/usr/bin/env python3
"""Differential parity suite comparing Node agy-dart vs native Blood agy-blood."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

NODE_PLUGIN = "/home/xus/.gemini/config/plugins/agy-dart"
BLOOD_BIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "target", "agy-blood"))


def mcp_roundtrip(cmd, requests, cwd=None, env=None, timeout=20):
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd,
        env=env,
    )
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    try:
        out, err = proc.communicate(payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        raise RuntimeError(f"MCP command timed out: {cmd}\nstderr={err}")
    replies = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        replies.append(json.loads(line))
    return replies, err, proc.returncode


def check_fast_suite():
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-fast-") as tmp:
        with open(os.path.join(tmp, "alpha.blood"), "w") as f:
            f.write("namespace demo\npub fn hello() -> str {\n  \"hello parity world\"\n}\n")
        with open(os.path.join(tmp, ".env"), "w") as f:
            f.write("OPENAI_API_KEY=sk-proj-1234567890abcdefghijklmnop\n")

        reqs = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "parity-client", "version": "1.0.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "batch_search",
                    "arguments": {
                        "cwd": tmp,
                        "queries": [
                            {"type": "text", "pattern": "parity"},
                            {"type": "glob", "pattern": "*.blood"},
                            {"type": "fuzzy", "pattern": "alph"},
                        ],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "read_slices",
                    "arguments": {"cwd": tmp, "outlines": ["alpha.blood"], "lineRanges": ["alpha.blood:1-3"]},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "apply_edits",
                    "arguments": {
                        "cwd": tmp,
                        "dryRun": True,
                        "edits": [{"path": "alpha.blood", "hunks": [{"target": "parity", "replacement": "blood"}]}],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "run_checks",
                    "arguments": {
                        "cwd": tmp,
                        "commands": [{"name": "echo", "command": "echo check-ok"}],
                    },
                },
            },
        ]

        node_env = {**os.environ, "AGY_DART_DISABLE_COMPILE_CACHE": "1", "AGY_DART_DB_PATH": os.path.join(tmp, "node.db")}
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}

        n_rep, n_err, _ = mcp_roundtrip(["node", f"{NODE_PLUGIN}/fast/mcp-server.mjs"], reqs, cwd=tmp, env=node_env)
        b_rep, b_err, _ = mcp_roundtrip([BLOOD_BIN, "mcp", "fast"], reqs, cwd=tmp, env=blood_env)

        n_by_id = {r["id"]: r for r in n_rep if "id" in r}
        b_by_id = {r["id"]: r for r in b_rep if "id" in r}

        if b_err.strip():
            failures.append(f"blood fast mcp emitted stderr: {b_err!r}")
        for rid in (1, 2, 3, 4, 5, 6):
            if rid not in b_by_id:
                failures.append(f"missing blood response for id={rid}")
        if 1 in b_by_id and 1 in n_by_id:
            if b_by_id[1]["result"]["protocolVersion"] != n_by_id[1]["result"]["protocolVersion"]:
                failures.append(
                    f"protocolVersion mismatch: blood={b_by_id[1]['result']['protocolVersion']} node={n_by_id[1]['result']['protocolVersion']}"
                )
        if 2 in b_by_id and 2 in n_by_id:
            n_tools = sorted(t["name"] for t in n_by_id[2]["result"]["tools"])
            b_tools = sorted(t["name"] for t in b_by_id[2]["result"]["tools"])
            if n_tools != b_tools:
                failures.append(f"fast tools mismatch: blood={b_tools} node={n_tools}")
        for rid, expected in (
            (3, ["alpha.blood", "parity"]),
            (4, ["hello", "namespace demo"]),
            (5, ["alpha.blood"]),
            (6, ["check-ok"]),
        ):
            if rid in b_by_id:
                txt = json.dumps(b_by_id[rid].get("result", {}))
                if len(txt.encode("utf-8")) > 9200:
                    failures.append(f"fast tool id={rid} exceeded budget: {len(txt.encode('utf-8'))}B")
                for needle in expected:
                    if needle not in txt:
                        failures.append(f"fast tool id={rid} missing {needle!r}: {txt[:300]}")
                if "sk-proj-1234567890" in txt:
                    failures.append(f"fast tool id={rid} leaked secret")
    return failures


def check_context_suite():
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-ctx-") as tmp:
        doc = os.path.join(tmp, "guide.md")
        with open(doc, "w") as f:
            f.write("# Router Rules\nUse HAProxy for external destinations.\n\n路由器防火墙规则配置指南。\n")

        reqs = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "parity-client", "version": "1.0.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "path": doc, "label": "guide.md"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "queries": ["HAProxy", "路由"]}},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "ctx_execute",
                    "arguments": {"cwd": tmp, "intent": "sum check", "language": "shell", "code": "echo $((20+22))"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "url": "http://127.0.0.1:9999/secret"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "ctx_stats", "arguments": {"cwd": tmp}},
            },
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {"name": "ctx_doctor", "arguments": {"cwd": tmp}},
            },
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "ctx_batch", "arguments": {"cwd": tmp, "commands": ["echo batch-1"]}},
            },
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "ctx_resume", "arguments": {"cwd": tmp}},
            },
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "ctx_purge", "arguments": {"cwd": tmp, "scope": "session"}},
            },
        ]
        node_env = {**os.environ, "AGY_DART_DISABLE_COMPILE_CACHE": "1", "AGY_DART_DB_PATH": os.path.join(tmp, "node.db")}
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}
        n_rep, _, _ = mcp_roundtrip(["node", f"{NODE_PLUGIN}/context/server.js"], reqs, cwd=tmp, env=node_env)
        b_rep, b_err, _ = mcp_roundtrip([BLOOD_BIN, "mcp", "context"], reqs, cwd=tmp, env=blood_env)

        n_by_id = {r["id"]: r for r in n_rep if "id" in r}
        b_by_id = {r["id"]: r for r in b_rep if "id" in r}
        if b_err.strip():
            failures.append(f"blood context mcp emitted stderr: {b_err!r}")
        if 2 in b_by_id and 2 in n_by_id:
            n_tools = sorted(t["name"] for t in n_by_id[2]["result"]["tools"])
            b_tools = sorted(t["name"] for t in b_by_id[2]["result"]["tools"])
            if n_tools != b_tools:
                failures.append(f"context tools mismatch: blood={b_tools} node={n_tools}")
        for rid, needle in ((4, "HAProxy"), (4, "路由"), (5, "42"), (9, "batch-1")):
            txt = json.dumps(b_by_id.get(rid, {}).get("result", {}), ensure_ascii=False)
            if needle not in txt:
                failures.append(f"context id={rid} missing {needle!r}: {txt[:300]}")
        ssrf_res = b_by_id.get(6, {}).get("result", {})
        if not ssrf_res.get("isError") and "Blocked" not in json.dumps(ssrf_res):
            failures.append(f"SSRF check did not block 127.0.0.1: {ssrf_res}")
    return failures


def check_hooks_suite():
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-hooks-") as tmp:
        big_file = os.path.join(tmp, "big.txt")
        with open(big_file, "w") as f:
            f.write(("line padding text 0123456789\n") * 2500)
        db_path = os.path.join(tmp, "blood.db")
        env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path, "ANTIGRAVITY_WORKSPACE_ROOT": tmp}

        def run_hook(sub, payload):
            p = subprocess.run(
                [BLOOD_BIN, "hook", sub],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                env=env,
                timeout=10,
            )
            if p.returncode != 0:
                failures.append(f"hook {sub} exited {p.returncode}: stderr={p.stderr!r}")
            if p.stderr:
                failures.append(f"hook {sub} emitted stderr: {p.stderr!r}")
            return json.loads(p.stdout)

        ss = run_hook("session-start", {"conversationId": "conv-1", "cwd": tmp})
        if "injectSteps" not in ss:
            failures.append(f"session-start missing injectSteps: {ss}")

        # PreToolUse allow small/non-intercepted
        allow = run_hook("pre-tool-use", {"conversationId": "conv-1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {}}})
        if allow.get("decision") != "allow":
            failures.append(f"pre-tool-use edit_file expected allow: {allow}")

        # PreToolUse cli-filter rewrite
        cf = run_hook(
            "pre-tool-use",
            {
                "conversationId": "conv-1",
                "cwd": tmp,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "git status", "WaitMsBeforeAsync": 5000}},
            },
        )
        if not cf.get("overwrite", {}).get("CommandLine", "").startswith(BLOOD_BIN) and "cli-filter" not in cf.get("overwrite", {}).get("CommandLine", ""):
            failures.append(f"pre-tool-use git status expected cli-filter overwrite: {cf}")

        # PostToolUse
        pt = run_hook("post-tool-use", {"conversationId": "conv-1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {"Path": big_file}}})
        if pt != {}:
            failures.append(f"post-tool-use expected {{}}: {pt}")

        # PreInvocation with compaction transcript
        tx = os.path.join(tmp, "transcript.jsonl")
        with open(tx, "w") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "stepIndex": 7}) + "\n")
        pi1 = run_hook("pre-invocation", {"conversationId": "conv-1", "cwd": tmp, "transcriptPath": tx})
        pi_str = json.dumps(pi1)
        if "post-compact anchor" not in pi_str or '"metadata"' in pi_str:
            failures.append(f"pre-invocation compaction anchor bad: {pi1}")
        # One-shot dedup
        pi2 = run_hook("pre-invocation", {"conversationId": "conv-1", "cwd": tmp, "transcriptPath": tx})
        if pi2 != {}:
            failures.append(f"pre-invocation duplicate anchor not suppressed: {pi2}")

        # Stop with missing DB must not create DB
        missing_db = os.path.join(tmp, "does-not-exist.db")
        stop_p = subprocess.run(
            [BLOOD_BIN, "hook", "stop"],
            input=json.dumps({"conversationId": "conv-1"}),
            text=True,
            capture_output=True,
            env={**os.environ, "AGY_BLOOD_DB_PATH": missing_db},
            timeout=10,
        )
        if stop_p.stderr or json.loads(stop_p.stdout).get("decision") != "allow" or os.path.exists(missing_db):
            failures.append(f"stop no-db invariant violated: out={stop_p.stdout!r} err={stop_p.stderr!r} exists={os.path.exists(missing_db)}")
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="fast")
    args = ap.parse_args()
    suites = ["fast", "context", "hooks"] if args.suite == "all" else [s.strip() for s in args.suite.split(",")]
    all_failures = []
    for s in suites:
        t0 = time.monotonic()
        if s == "fast":
            f = check_fast_suite()
        elif s == "context":
            f = check_context_suite()
        elif s == "hooks":
            f = check_hooks_suite()
        else:
            print(f"unknown suite: {s}", file=sys.stderr)
            return 2
        dt = (time.monotonic() - t0) * 1000
        status = "PASS" if not f else f"FAIL ({len(f)})"
        print(f"[parity] {s}: {status} ({dt:.0f} ms)")
        for msg in f:
            print(f"  - {msg}")
        all_failures.extend(f)
    return 1 if all_failures else 0


if __name__ == "__main__":
    sys.exit(main())
