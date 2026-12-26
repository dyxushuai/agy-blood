#!/usr/bin/env python3
"""8-way concurrent SQLite WAL stress test for agy-blood hooks and context MCP."""
import concurrent.futures
import json
import os
import subprocess
import tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLOOD_BIN = os.path.abspath(os.path.join(REPO_ROOT, "target", "agy-blood"))
WORKERS = 8
ROUNDS = 5


def worker_task(worker_id, db_path, workdir):
    env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path, "ANTIGRAVITY_WORKSPACE_ROOT": workdir}
    sample_file = os.path.join(workdir, f"w{worker_id}.txt")
    with open(sample_file, "w") as f:
        f.write(f"worker {worker_id} content\n" * 10)

    # Interleave hook writes/reads and persistent MCP indexing/searching against one shared WAL DB.
    for r in range(ROUNDS):
        post_payload = json.dumps({
            "conversationId": f"stress-{worker_id}",
            "cwd": workdir,
            "toolCall": {"name": "edit_file", "args": {"Path": sample_file}},
        })
        p1 = subprocess.run([BLOOD_BIN, "hook", "post-tool-use"], input=post_payload, text=True, capture_output=True, env=env, timeout=20)
        assert p1.returncode == 0, f"w{worker_id}r{r} post rc={p1.returncode} err={p1.stderr!r}"
        assert p1.stderr == "", f"w{worker_id}r{r} post stderr={p1.stderr!r}"
        assert json.loads(p1.stdout) == {}

        pre_payload = json.dumps({
            "conversationId": f"stress-{worker_id}",
            "cwd": workdir,
            "toolCall": {"name": "read_file", "args": {"Path": sample_file}},
        })
        p2 = subprocess.run([BLOOD_BIN, "hook", "pre-tool-use"], input=pre_payload, text=True, capture_output=True, env=env, timeout=20)
        assert p2.returncode == 0, f"w{worker_id}r{r} pre rc={p2.returncode} err={p2.stderr!r}"
        assert p2.stderr == "", f"w{worker_id}r{r} pre stderr={p2.stderr!r}"
        json.loads(p2.stdout)

    # Run a persistent MCP session with index + search + stats
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "stress", "version": "1.0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    ]
    for r in range(ROUNDS):
        reqs.append({
            "jsonrpc": "2.0",
            "id": 10 + r * 2,
            "method": "tools/call",
            "params": {"name": "ctx_index", "arguments": {"cwd": workdir, "sessionId": f"stress-{worker_id}", "content": f"stress token_w{worker_id}_r{r} wal concurrency check", "label": f"w{worker_id}_r{r}"}},
        })
        reqs.append({
            "jsonrpc": "2.0",
            "id": 11 + r * 2,
            "method": "tools/call",
            "params": {"name": "ctx_search", "arguments": {"cwd": workdir, "sessionId": f"stress-{worker_id}", "queries": [f"token_w{worker_id}_r{r}"]}},
        })
    reqs.append({"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "ctx_stats", "arguments": {"cwd": workdir, "sessionId": f"stress-{worker_id}"}}})
    p3 = subprocess.run([BLOOD_BIN, "mcp", "context"], input="\n".join(json.dumps(x) for x in reqs) + "\n", text=True, capture_output=True, env=env, timeout=30)
    assert p3.returncode == 0, f"w{worker_id} mcp rc={p3.returncode} err={p3.stderr!r}"
    assert p3.stderr == "", f"w{worker_id} mcp stderr={p3.stderr!r}"
    reps = {json.loads(line)["id"]: json.loads(line) for line in p3.stdout.splitlines() if line.strip()}
    for r in range(ROUNDS):
        assert f"token_w{worker_id}_r{r}" in json.dumps(reps[11 + r * 2]["result"]), f"w{worker_id}r{r} search missed own doc"
    return worker_id


def main():
    with tempfile.TemporaryDirectory(prefix="agy-wal-stress-") as tmp:
        db_path = os.path.join(tmp, "shared.db")
        # Pre-initialize DB cleanly before spawning parallel contenders
        init_env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path}
        subprocess.run([BLOOD_BIN, "hook", "session-start"], input=json.dumps({"conversationId": "init", "cwd": tmp}), text=True, check=True, capture_output=True, env=init_env)

        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(worker_task, wid, db_path, tmp) for wid in range(WORKERS)]
            for f in concurrent.futures.as_completed(futs):
                f.result()

        # Verify integrity via doctor against a temporary staged plugin install
        plugin_dir = os.path.join(tmp, "plugin")
        subprocess.run(
            [BLOOD_BIN, "install", "--target", plugin_dir, "--repo-root", REPO_ROOT],
            text=True,
            check=True,
            capture_output=True,
            env=init_env,
            timeout=15,
        )
        doc = subprocess.run([BLOOD_BIN, "doctor", "--target", plugin_dir], text=True, capture_output=True, env=init_env, timeout=10)
        assert doc.returncode == 0, f"doctor failed: {doc.stdout} {doc.stderr}"
        assert "sources=40" in doc.stdout, f"expected 40 indexed sources in shared WAL DB, got: {doc.stdout}"
        if subprocess.run(["which", "sqlite3"], capture_output=True).returncode == 0:
            chk = subprocess.run(["sqlite3", db_path, "PRAGMA integrity_check;"], text=True, capture_output=True, timeout=10)
            assert chk.returncode == 0 and chk.stdout.strip() == "ok", f"sqlite3 integrity_check failed: {chk.stdout} {chk.stderr}"
        print(f"[stress] PASS: {WORKERS} workers x {ROUNDS} rounds (hooks + MCP WAL), {doc.stdout.splitlines()[3].strip()}")


if __name__ == "__main__":
    main()
