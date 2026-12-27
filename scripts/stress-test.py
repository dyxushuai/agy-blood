#!/usr/bin/env python3
"""8-way concurrent stress test for agy-blood v0.3.0 C/S daemon hooks and Streamable HTTP MCP."""
import concurrent.futures
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLOOD_BIN = os.path.abspath(os.path.join(REPO_ROOT, "target", "agy-blood"))
WORKERS = 8
ROUNDS = 5


def pick_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_health(base_url, timeout_sec=10.0):
    deadline = time.monotonic() + timeout_sec
    last_err = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            time.sleep(0.05)
    raise RuntimeError(f"daemon health check timed out at {base_url}: {last_err}")


def mcp_post(url, payload, session_id=None, timeout=20.0):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["MCP-Session-Id"] = session_id
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        sid = resp.headers.get("MCP-Session-Id") or session_id
        return resp.status, sid, json.loads(body) if body.strip() else None


def mcp_delete(url, session_id, timeout=10.0):
    headers = {"MCP-Session-Id": session_id} if session_id else {}
    req = urllib.request.Request(url, headers=headers, method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code


def worker_task(worker_id, base_url, port, db_path, workdir):
    env = {
        **os.environ,
        "AGY_BLOOD_DB_PATH": db_path,
        "AGY_BLOOD_DAEMON_HOST": "127.0.0.1",
        "AGY_BLOOD_DAEMON_PORT": str(port),
        "ANTIGRAVITY_WORKSPACE_ROOT": workdir,
    }
    sample_file = os.path.join(workdir, f"w{worker_id}.txt")
    with open(sample_file, "w") as f:
        f.write(f"worker {worker_id} content\n" * 10)

    # Interleave hook writes/reads forwarded via /rpc to the shared daemon.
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

    # Run an isolated Streamable HTTP MCP session against /mcp/context.
    mcp_url = f"{base_url}/mcp/context"
    st, sid, _ = mcp_post(mcp_url, {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "stress", "version": "1.0"},
        },
    })
    assert st == 200 and sid, f"w{worker_id} init failed: status={st} sid={sid!r}"
    try:
        mcp_post(mcp_url, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, session_id=sid)
        for r in range(ROUNDS):
            idx_st, _, idx_rep = mcp_post(mcp_url, {
                "jsonrpc": "2.0",
                "id": 10 + r * 2,
                "method": "tools/call",
                "params": {
                    "name": "ctx_index",
                    "arguments": {
                        "cwd": workdir,
                        "sessionId": f"stress-{worker_id}",
                        "content": f"stress token_w{worker_id}_r{r} cs daemon concurrency check",
                        "label": f"w{worker_id}_r{r}",
                    },
                },
            }, session_id=sid)
            assert idx_st == 200 and "result" in idx_rep, f"w{worker_id}r{r} ctx_index failed: {idx_rep}"

            s_st, _, s_rep = mcp_post(mcp_url, {
                "jsonrpc": "2.0",
                "id": 11 + r * 2,
                "method": "tools/call",
                "params": {
                    "name": "ctx_search",
                    "arguments": {
                        "cwd": workdir,
                        "sessionId": f"stress-{worker_id}",
                        "queries": [f"token_w{worker_id}_r{r}"],
                    },
                },
            }, session_id=sid)
            assert s_st == 200 and f"token_w{worker_id}_r{r}" in json.dumps(s_rep["result"]), (
                f"w{worker_id}r{r} search missed own doc: {s_rep}"
            )

        st_code, _, st_rep = mcp_post(mcp_url, {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "ctx_stats", "arguments": {"cwd": workdir, "sessionId": f"stress-{worker_id}"}},
        }, session_id=sid)
        assert st_code == 200 and "result" in st_rep, f"w{worker_id} ctx_stats failed: {st_rep}"
    finally:
        mcp_delete(mcp_url, sid)
    return worker_id


def main():
    with tempfile.TemporaryDirectory(prefix="agy-cs-stress-") as tmp:
        db_path = os.path.join(tmp, "shared.db")
        port = pick_free_port()
        base_url = f"http://127.0.0.1:{port}"
        daemon_env = {
            **os.environ,
            "AGY_BLOOD_DB_PATH": db_path,
            "AGY_BLOOD_DAEMON_HOST": "127.0.0.1",
            "AGY_BLOOD_DAEMON_PORT": str(port),
        }
        proc = subprocess.Popen(
            [BLOOD_BIN, "daemon", "serve", "--host", "127.0.0.1", "--port", str(port)],
            env=daemon_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_health(base_url)
            subprocess.run(
                [BLOOD_BIN, "hook", "session-start"],
                input=json.dumps({"conversationId": "init", "cwd": tmp}),
                text=True,
                check=True,
                capture_output=True,
                env=daemon_env,
                timeout=10,
            )

            with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                futs = [ex.submit(worker_task, wid, base_url, port, db_path, tmp) for wid in range(WORKERS)]
                for f in concurrent.futures.as_completed(futs):
                    f.result()

            plugin_dir = os.path.join(tmp, "plugin")
            subprocess.run(
                [BLOOD_BIN, "install", "--target", plugin_dir, "--repo-root", REPO_ROOT],
                text=True,
                check=True,
                capture_output=True,
                env=daemon_env,
                timeout=15,
            )
            doc = subprocess.run([BLOOD_BIN, "doctor", "--target", plugin_dir], text=True, capture_output=True, env=daemon_env, timeout=10)
            assert doc.returncode == 0, f"doctor failed: {doc.stdout} {doc.stderr}"
            assert "sources=40" in doc.stdout, f"expected 40 indexed sources in shared DB, got: {doc.stdout}"
            db_line = next((ln.strip() for ln in doc.stdout.splitlines() if "sources=" in ln), doc.stdout.strip())
        finally:
            subprocess.run(
                [BLOOD_BIN, "daemon", "stop", "--port", str(port)],
                env=daemon_env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

        if shutil.which("sqlite3"):
            chk = subprocess.run(["sqlite3", db_path, "PRAGMA integrity_check;"], text=True, capture_output=True, timeout=10)
            assert chk.returncode == 0 and chk.stdout.strip() == "ok", f"sqlite3 integrity_check failed: {chk.stdout} {chk.stderr}"
        print(f"[stress] PASS: {WORKERS} workers x {ROUNDS} rounds (hooks /rpc + Streamable HTTP MCP), {db_line}")


if __name__ == "__main__":
    main()
