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

DEFAULT_NODE_PLUGIN = os.path.expanduser("~/.gemini/config/plugins/agy-dart")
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
        raise RuntimeError(f"MCP command timed out: {cmd}\nstderr={err}") from None
    replies = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        replies.append(json.loads(line))
    return replies, err, proc.returncode


def check_fast_suite(node_plugin):
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-fast-") as tmp:
        alpha = os.path.join(tmp, "alpha.blood")
        with open(alpha, "w") as f:
            f.write("namespace demo\npub fn hello() -> str {\n  \"hello parity world\"\n}\n")
        older = os.path.join(tmp, "older.txt")
        newer = os.path.join(tmp, "newer.txt")
        with open(older, "w") as f:
            f.write("sortprobe\n")
        with open(newer, "w") as f:
            f.write("sortprobe\n")
        now = time.time()
        os.utime(older, (now - 100, now - 100))
        os.utime(newer, (now, now))
        with open(os.path.join(tmp, ".env"), "w") as f:
            f.write("OPENAI_API_KEY=sk-proj-1234567890abcdefghijklmnop\n")

        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=tmp, check=True)
        subprocess.run(["git", "add", "alpha.blood"], cwd=tmp, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp, check=True)
        with open(alpha, "a") as f:
            f.write("// diff-marker\n")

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
                            {"type": "git", "pattern": "diff"},
                            {"type": "text", "pattern": "hello\n", "multiline": True},
                            {"type": "text", "pattern": "sortprobe", "sortBy": "mtime"},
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
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "apply_edits",
                    "arguments": {
                        "cwd": tmp,
                        "edits": [
                            {"path": "alpha.blood", "hunks": [{"target": "parity", "replacement": "realblood"}]},
                            {"path": "alpha.blood", "hunks": [{"target": "NO_SUCH_TEXT", "replacement": "x"}]},
                        ],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {
                    "name": "apply_edits",
                    "arguments": {
                        "cwd": tmp,
                        "verify": "grep -q realblood alpha.blood",
                        "edits": [
                            {"path": "alpha.blood", "hunks": [{"target": "parity", "replacement": "realblood"}]},
                        ],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "run_checks",
                    "arguments": {
                        "cwd": tmp,
                        "commands": [{"name": "badcwd", "command": "echo bad", "cwd": "does_not_exist"}],
                    },
                },
            },
        ]

        node_env = {**os.environ, "AGY_DART_DB_PATH": os.path.join(tmp, "node.db")}
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}

        n_rep, _, _ = mcp_roundtrip(["node", f"{node_plugin}/fast/mcp-server.mjs"], reqs[:6], cwd=tmp, env=node_env)
        b_rep, b_err, _ = mcp_roundtrip([BLOOD_BIN, "mcp", "fast"], reqs, cwd=tmp, env=blood_env)

        n_by_id = {r["id"]: r for r in n_rep if "id" in r}
        b_by_id = {r["id"]: r for r in b_rep if "id" in r}

        if b_err.strip():
            failures.append(f"blood fast mcp emitted stderr: {b_err!r}")
        for rid in range(1, 10):
            if rid not in b_by_id:
                failures.append(f"missing blood response for id={rid}")
        if 1 in b_by_id and 1 in n_by_id:
            if b_by_id[1]["result"]["protocolVersion"] != n_by_id[1]["result"]["protocolVersion"]:
                failures.append("protocolVersion mismatch")
        if 2 in b_by_id and 2 in n_by_id:
            n_tools = sorted(t["name"] for t in n_by_id[2]["result"]["tools"])
            b_tools = sorted(t["name"] for t in b_by_id[2]["result"]["tools"])
            if n_tools != b_tools:
                failures.append(f"fast tools mismatch: blood={b_tools} node={n_tools}")
        for rid, expected in (
            (3, ["alpha.blood", "parity", "+// diff-marker", "newer.txt"]),
            (4, ["hello", "namespace demo"]),
            (5, ["alpha.blood"]),
            (6, ["check-ok"]),
            (8, ["Applied 1 file edit(s)", "verify (exit=0)"]),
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
        # Query 6 mtime order: newer.txt must appear before older.txt
        if 3 in b_by_id:
            t3 = json.dumps(b_by_id[3].get("result", {}))
            if t3.find("newer.txt") > t3.find("older.txt"):
                failures.append("batch_search sortBy mtime did not put newer.txt before older.txt")
        # Failed batch edit must report isError=true
        if 7 in b_by_id and not b_by_id[7].get("result", {}).get("isError"):
            failures.append(f"apply_edits failed hunk expected isError=true: {b_by_id[7]}")
        # Invalid run_checks cwd must report isError=true
        if 9 in b_by_id and not b_by_id[9].get("result", {}).get("isError"):
            failures.append(f"run_checks invalid cwd expected isError=true: {b_by_id[9]}")
    return failures


def check_context_suite(node_plugin):
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-ctx-") as tmp:
        doc_dir = os.path.join(tmp, "docs")
        os.makedirs(doc_dir)
        doc = os.path.join(doc_dir, "guide.md")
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
                "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "path": doc_dir}},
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
                    "arguments": {"cwd": tmp, "intent": "shell args", "language": "shell", "code": "echo $1:$((20+22))", "args": ["ans"]},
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
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "ctx_execute", "arguments": {"cwd": tmp, "language": "python", "code": "print(6*7)"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {"name": "ctx_execute", "arguments": {"cwd": tmp, "language": "javascript", "code": "console.log(8*9)"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {"name": "ctx_execute", "arguments": {"cwd": tmp, "language": "cmd", "code": "echo hi"}},
            },
        ]
        node_env = {**os.environ, "AGY_DART_DB_PATH": os.path.join(tmp, "node.db")}
        blood_env = {**os.environ, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "blood.db")}
        n_rep, _, _ = mcp_roundtrip(["node", f"{node_plugin}/context/server.js"], reqs[:3], cwd=tmp, env=node_env)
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
        for rid, needle in (
            (3, "1 file(s)"),
            (4, "HAProxy"),
            (4, "路由"),
            (5, "ans:42"),
            (7, "Sources:"),
            (8, "native Blood"),
            (9, "batch-1"),
            (10, "Session Checkpoint"),
            (11, "Purged"),
            (12, "42"),
            (13, "72"),
        ):
            txt = json.dumps(b_by_id.get(rid, {}).get("result", {}), ensure_ascii=False)
            if needle not in txt:
                failures.append(f"context id={rid} missing {needle!r}: {txt[:300]}")
        for rid in (6, 14):
            res = b_by_id.get(rid, {}).get("result", {})
            if not res.get("isError"):
                failures.append(f"context id={rid} expected isError=true: {res}")
    return failures


def check_hooks_suite(node_plugin):
    failures = []
    with tempfile.TemporaryDirectory(prefix="agy-parity-hooks-") as tmp:
        big_file = os.path.join(tmp, "big.txt")
        with open(big_file, "w") as f:
            f.write(("line padding text 0123456789\n") * 2500)
        b_db = os.path.join(tmp, "blood.db")
        n_db = os.path.join(tmp, "node.db")
        b_env = {**os.environ, "AGY_BLOOD_DB_PATH": b_db, "ANTIGRAVITY_WORKSPACE_ROOT": tmp}
        n_env = {**os.environ, "AGY_DART_DB_PATH": n_db, "ANTIGRAVITY_WORKSPACE_ROOT": tmp}

        def run_pair(b_sub, n_script, payload):
            bp = subprocess.run([BLOOD_BIN, "hook", b_sub], input=json.dumps(payload), text=True, capture_output=True, env=b_env, timeout=10)
            np = subprocess.run(["node", f"{node_plugin}/hooks/{n_script}"], input=json.dumps(payload), text=True, capture_output=True, env=n_env, timeout=10)
            if bp.returncode != 0 or bp.stderr:
                failures.append(f"blood hook {b_sub} failed rc={bp.returncode} stderr={bp.stderr!r}")
            return json.loads(bp.stdout), json.loads(np.stdout) if np.returncode == 0 and np.stdout.strip() else {}

        b_ss, n_ss = run_pair("session-start", "session-start.mjs", {"conversationId": "conv-1", "cwd": tmp})
        if "injectSteps" not in b_ss or ("injectSteps" in n_ss and "injectSteps" not in b_ss):
            failures.append(f"session-start parity mismatch: blood={b_ss} node_keys={list(n_ss.keys())}")

        b_al, n_al = run_pair("pre-tool-use", "pre-tool-use.mjs", {"conversationId": "conv-1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {}}})
        if b_al.get("decision") != n_al.get("decision", "allow"):
            failures.append(f"pre-tool-use allow mismatch: blood={b_al} node={n_al}")

        # Soft read guard on fresh DB: 1st call denied, 2nd call allowed (parity with Node 2-strike)
        fresh_b_db = os.path.join(tmp, "fresh-b.db")
        read_payload = {"conversationId": "conv-soft", "cwd": tmp, "toolCall": {"name": "read_file", "args": {"Path": big_file}}}
        p1 = subprocess.run([BLOOD_BIN, "hook", "pre-tool-use"], input=json.dumps(read_payload), text=True, capture_output=True, env={**b_env, "AGY_BLOOD_DB_PATH": fresh_b_db}, timeout=10)
        p2 = subprocess.run([BLOOD_BIN, "hook", "pre-tool-use"], input=json.dumps(read_payload), text=True, capture_output=True, env={**b_env, "AGY_BLOOD_DB_PATH": fresh_b_db}, timeout=10)
        if json.loads(p1.stdout).get("decision") != "deny" or json.loads(p2.stdout).get("decision") != "allow":
            failures.append(f"soft read guard 2-strike failed: r1={p1.stdout!r} r2={p2.stdout!r}")

        # CLI filter rewrite parity
        b_cf, n_cf = run_pair(
            "pre-tool-use",
            "pre-tool-use.mjs",
            {"conversationId": "conv-1", "cwd": tmp, "toolCall": {"name": "run_command", "args": {"CommandLine": "git status", "WaitMsBeforeAsync": 5000}}},
        )
        if "cli-filter" not in b_cf.get("overwrite", {}).get("CommandLine", ""):
            failures.append(f"blood cli-filter overwrite missing: {b_cf}")
        if n_cf.get("overwrite") and not b_cf.get("overwrite"):
            failures.append("node rewrote git status but blood did not")

        b_pt, n_pt = run_pair("post-tool-use", "post-tool-use.mjs", {"conversationId": "conv-1", "cwd": tmp, "toolCall": {"name": "edit_file", "args": {"Path": big_file}}})
        if b_pt != {} or n_pt != {}:
            failures.append(f"post-tool-use mismatch: blood={b_pt} node={n_pt}")

        tx = os.path.join(tmp, "transcript.jsonl")
        with open(tx, "w") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "stepIndex": 7}) + "\n")
        b_pi1, _ = run_pair("pre-invocation", "pre-invocation.mjs", {"conversationId": "conv-1", "cwd": tmp, "transcriptPath": tx})
        pi_str = json.dumps(b_pi1)
        if "post-compact anchor" not in pi_str or '"metadata"' in pi_str:
            failures.append(f"pre-invocation compaction anchor bad: {b_pi1}")
        b_pi2, _ = run_pair("pre-invocation", "pre-invocation.mjs", {"conversationId": "conv-1", "cwd": tmp, "transcriptPath": tx})
        if b_pi2 != {}:
            failures.append(f"pre-invocation duplicate anchor not suppressed: {b_pi2}")

        # Stop with missing DB must not create DB
        missing_b = os.path.join(tmp, "no-b.db")
        missing_n = os.path.join(tmp, "no-n.db")
        sp_b = subprocess.run([BLOOD_BIN, "hook", "stop"], input=json.dumps({"conversationId": "conv-1"}), text=True, capture_output=True, env={**os.environ, "AGY_BLOOD_DB_PATH": missing_b}, timeout=10)
        sp_n = subprocess.run(["node", f"{node_plugin}/hooks/stop.mjs"], input=json.dumps({"conversationId": "conv-1"}), text=True, capture_output=True, env={**os.environ, "AGY_DART_DB_PATH": missing_n}, timeout=10)
        if sp_b.stderr or json.loads(sp_b.stdout).get("decision") != json.loads(sp_n.stdout).get("decision") or os.path.exists(missing_b):
            failures.append(f"stop no-db mismatch: out={sp_b.stdout!r} err={sp_b.stderr!r} exists={os.path.exists(missing_b)}")
    return failures


def check_install_suite():
    failures = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    with tempfile.TemporaryDirectory(prefix="agy-parity-install-") as tmp:
        target = os.path.join(tmp, "installed-plugin")
        p = subprocess.run([BLOOD_BIN, "install", "--target", target, "--repo-root", repo_root], capture_output=True, text=True, timeout=20)
        if p.returncode != 0:
            return [f"install failed rc={p.returncode}: stderr={p.stderr!r}"]
        doc_p = subprocess.run([os.path.join(target, "bin", "agy-blood"), "doctor", "--target", target], capture_output=True, text=True, timeout=10)
        if doc_p.returncode != 0:
            failures.append(f"doctor failed rc={doc_p.returncode}: {doc_p.stdout} {doc_p.stderr}")
        for fname in ("plugin.json", "mcp_config.json", "hooks.json"):
            with open(os.path.join(target, fname)) as f:
                json.load(f)
        with open(os.path.join(target, "hooks.json")) as f:
            hooks = json.load(f)["agy-blood-lifecycle"]
        hook_env = {**os.environ, "PLUGIN_ROOT": target, "AGY_BLOOD_DB_PATH": os.path.join(tmp, "h.db")}
        for ev, entries in hooks.items():
            for entry in entries:
                cmds = [h["command"] for h in entry["hooks"]] if "hooks" in entry else [entry["command"]]
                for cmd in cmds:
                    hp = subprocess.run(["sh", "-c", cmd], input=json.dumps({"conversationId": "i1", "cwd": tmp}), text=True, capture_output=True, env=hook_env, timeout=10)
                    if hp.returncode != 0 or hp.stderr:
                        failures.append(f"hook {ev} failed rc={hp.returncode} stderr={hp.stderr!r} cmd={cmd}")
                    else:
                        json.loads(hp.stdout)
        with open(os.path.join(target, "mcp_config.json")) as f:
            servers = json.load(f)["mcpServers"]
        for sname, expected_cnt in (("fast", 4), ("context", 8)):
            spec = servers[sname]
            if "${PLUGIN_ROOT}" in spec["command"] or "${PLUGIN_DATA}" in spec["command"]:
                failures.append(f"mcp_config server {sname} command contains unexpanded placeholder: {spec['command']}")
            cmd = [spec["command"]] + [a.replace("${PLUGIN_ROOT}", target) for a in spec.get("args", [])]
            reqs = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "inst-check", "version": "1.0"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ]
            reps, err, rc = mcp_roundtrip(cmd, reqs, cwd=tmp, env=hook_env)
            if rc != 0 or err:
                failures.append(f"installed mcp {sname} failed rc={rc} stderr={err!r}")
            by_id = {r["id"]: r for r in reps if "id" in r}
            if len(by_id.get(2, {}).get("result", {}).get("tools", [])) != expected_cnt:
                failures.append(f"installed mcp {sname} tool count mismatch")
        agy_bin = shutil.which("agy") or os.path.expanduser("~/.local/bin/agy")
        if os.path.exists(agy_bin):
            vp = subprocess.run([agy_bin, "plugin", "validate", target, "--strict", "--json"], capture_output=True, text=True, timeout=15)
            if vp.returncode != 0:
                failures.append(f"agy plugin validate --strict failed rc={vp.returncode}: {vp.stdout} {vp.stderr}")
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="fast")
    ap.add_argument("--node-plugin", default=DEFAULT_NODE_PLUGIN)
    args = ap.parse_args()
    suites = ["fast", "context", "hooks", "install"] if args.suite == "all" else [s.strip() for s in args.suite.split(",")]
    all_failures = []
    for s in suites:
        t0 = time.monotonic()
        if s == "fast":
            f = check_fast_suite(args.node_plugin)
        elif s == "context":
            f = check_context_suite(args.node_plugin)
        elif s == "hooks":
            f = check_hooks_suite(args.node_plugin)
        elif s == "install":
            f = check_install_suite()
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
