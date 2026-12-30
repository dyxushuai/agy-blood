#!/usr/bin/env python3
"""End-to-end local dogfood verification for installed agy-blood v0.3.0 pure C/S plugin and agy CLI."""
import argparse
import contextlib
import http.server
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

DEFAULT_PLUGIN_DIR = os.path.expanduser("~/.gemini/config/plugins/agy-blood")
DEFAULT_AGY_BIN = shutil.which("agy") or os.path.expanduser("~/.local/bin/agy")
DEFAULT_TRANSCRIPT = ""


def run_cmd(cmd, *, input_text=None, cwd=None, env=None, timeout=60):
    t0 = time.monotonic()
    p = subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        cwd=cwd,
        env=env,
        timeout=timeout,
    )
    dt_ms = (time.monotonic() - t0) * 1000.0
    return p, dt_ms


def _binary_version(bin_path):
    p, _ = run_cmd([bin_path, "--version"])
    assert p.returncode == 0, f"--version failed rc={p.returncode}: {p.stdout} {p.stderr}"
    m = re.fullmatch(r"agy-blood\s+(\S+)", p.stdout.strip())
    assert m, f"unexpected --version output: {p.stdout!r}"
    return m.group(1)


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _http_json(url, *, method="GET", body=None, headers=None, timeout=10):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.headers.items()), raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        return e.code, dict(e.headers.items()), raw


@contextlib.contextmanager
def temp_daemon(bin_path, db_path, *, cfg_path=None, cwd=None, extra_env=None, token=None):
    port = find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path, "AGY_BLOOD_DAEMON_PORT": str(port)}
    if cfg_path:
        env["AGY_BLOOD_CONFIG_PATH"] = cfg_path
    if token:
        env["AGY_BLOOD_DAEMON_TOKEN"] = token
    if extra_env:
        env.update(extra_env)
    cmd = [bin_path, "daemon", "serve", "--host", "127.0.0.1", "--port", str(port)]
    if token:
        cmd.extend(["--token", token])
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 3.0
    ready = False
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"temp daemon exited early rc={proc.returncode}: {err}")
        try:
            code, _, _ = _http_json(f"{base_url}/health", timeout=1.0)
            if code == 200:
                ready = True
                break
        except Exception:
            time.sleep(0.05)
    if not ready:
        proc.terminate()
        raise RuntimeError(f"temp daemon did not become ready at {base_url}")
    try:
        yield port, base_url, env
    finally:
        try:
            sh_hdrs = {"Authorization": f"Bearer {token}"} if token else None
            _http_json(f"{base_url}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "daemon.shutdown"}, headers=sh_hdrs, timeout=2.0)
        except Exception:
            pass
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=3.0)


def mcp_http_roundtrip(base_url, surface, requests, *, cwd=None, headers=None, timeout=25):
    t0 = time.monotonic()
    url = f"{base_url}/mcp/{surface}"
    sid = None
    replies = {}
    for req_obj in requests:
        hdrs = {"Accept": "application/json, text/event-stream", **(headers or {})}
        if sid:
            hdrs["Mcp-Session-Id"] = sid
        if cwd:
            hdrs["X-Agy-Cwd"] = cwd
        code, resp_hdrs, raw = _http_json(url, method="POST", body=req_obj, headers=hdrs, timeout=timeout)
        if code == 202:
            continue
        assert code == 200, f"mcp {surface} HTTP {code}: {raw}"
        for k, v in resp_hdrs.items():
            if k.lower() == "mcp-session-id":
                sid = v.strip()
        if raw.strip():
            obj = json.loads(raw)
            if "id" in obj:
                replies[obj["id"]] = obj
    if sid:
        del_hdrs = {"Mcp-Session-Id": sid, **(headers or {})}
        code, _, raw = _http_json(url, method="DELETE", headers=del_hdrs, timeout=timeout)
        assert code == 204, f"mcp {surface} DELETE HTTP {code}: {raw}"
    dt_ms = (time.monotonic() - t0) * 1000.0
    return replies, dt_ms


def mcp_init_reqs():
    return [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "dogfood-e2e", "version": "1.0.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    ]


def tool_text(reply):
    assert "error" not in reply, f"MCP error reply: {reply}"
    content = reply["result"]["content"]
    return "\n".join(c.get("text", "") for c in content if c.get("type") == "text")


def suite_a(plugin_dir, agy_bin):
    bin_path = os.path.join(plugin_dir, "bin", "agy-blood")
    assert os.path.isfile(bin_path) and os.access(bin_path, os.X_OK), f"missing binary: {bin_path}"

    p, _ = run_cmd([agy_bin, "plugin", "list"])
    assert p.returncode == 0 and "agy-blood (enabled" in p.stdout, f"plugin list failed: {p.stdout} {p.stderr}"

    p, _ = run_cmd([agy_bin, "plugin", "validate", plugin_dir, "--strict", "--json"])
    assert p.returncode == 0, f"plugin validate rc={p.returncode}: {p.stdout} {p.stderr}"
    val = json.loads(p.stdout)
    assert val.get("findings") == [], f"plugin validate findings: {val}"
    assert val.get("components", {}).get("mcpServers") == 2, f"unexpected mcpServers count: {val}"

    expected_ver = _binary_version(bin_path)
    p, _ = run_cmd([bin_path, "daemon", "status", "--json"])
    assert p.returncode == 0, f"daemon status rc={p.returncode}: {p.stdout} {p.stderr}"
    ds = json.loads(p.stdout)
    assert ds.get("running") is True and ds.get("health", {}).get("version") == expected_ver, f"unexpected daemon status: {ds}"

    p, _ = run_cmd([bin_path, "doctor", "--target", plugin_dir])
    assert p.returncode == 0, f"doctor rc={p.returncode}: {p.stdout} {p.stderr}"
    assert "daemon (" in p.stdout and ": ok (" in p.stdout, f"doctor daemon not ok: {p.stdout}"
    assert "db (" in p.stdout and ("ok" in p.stdout.lower() or "not yet created" in p.stdout.lower()), f"doctor missing DB check: {p.stdout}"

    skill_path = os.path.join(plugin_dir, "skills", "agy-blood", "SKILL.md")
    with open(skill_path, "r", encoding="utf-8") as f:
        skill = f.read()
    banned = [
        "install.mjs",
        "sidecar://",
        "prefix:budget",
        "references/error-playbook.md",
        "references/memory-consolidate-playbook.md",
    ]
    hits = [b for b in banned if b in skill]
    assert not hits, f"stale Node references in SKILL.md: {hits}"
    print(f"[PASS] Suite A: plugin validate (findings=[]), daemon v{expected_ver} running, doctor (daemon+DB), SKILL.md hygiene")


def suite_b(plugin_dir, transcript_path):
    bin_path = os.path.join(plugin_dir, "bin", "agy-blood")
    cache_cmd = [bin_path, "audit", "cache", transcript_path] if transcript_path else [bin_path, "audit", "cache"]
    p, dt_cache = run_cmd(cache_cmd)
    assert p.returncode == 0, f"audit cache failed: {p.stdout} {p.stderr}"
    m_in = re.search(r"Input tokens:\s*(\d+)", p.stdout)
    m_hr = re.search(r"hit rate:\s*(\d+)%", p.stdout)
    m_last = re.search(r"Last context:\s*(\d+)", p.stdout)
    m_cmp = re.search(r"Compactions:\s*(\d+)", p.stdout)
    assert m_in and int(m_in.group(1)) > 0, f"audit cache Input tokens==0: {p.stdout}"
    assert m_hr and int(m_hr.group(1)) > 0, f"audit cache hit rate==0: {p.stdout}"
    assert m_last and int(m_last.group(1)) > 0, f"audit cache Last context==0: {p.stdout}"
    assert m_cmp and (int(m_cmp.group(1)) >= 2 if transcript_path else int(m_cmp.group(1)) >= 0), f"audit cache Compactions unexpected: {p.stdout}"

    p, dt_safe = run_cmd([bin_path, "audit", "safety"])
    assert p.returncode == 0, f"audit safety failed: {p.stdout} {p.stderr}"
    m_files = re.search(r"Files scanned:\s*(\d+)", p.stdout)
    assert m_files and int(m_files.group(1)) >= 1, f"audit safety scanned 0 files: {p.stdout}"
    assert dt_safe < 500.0, f"audit safety too slow: {dt_safe:.1f}ms"

    with tempfile.TemporaryDirectory(prefix="agy-dogfood-b-") as tmp:
        db_path = os.path.join(tmp, "b.db")
        cfg_cw = os.path.join(tmp, "cfg.json")
        with open(cfg_cw, "w", encoding="utf-8") as f:
            json.dump({"cacheWatch": True, "windowTokens": 200000, "warnTokens": 120000, "criticalTokens": 180000}, f)
        with temp_daemon(bin_path, db_path, cfg_path=cfg_cw, cwd=tmp) as (_port, _base, env):
            tx1 = os.path.join(tmp, "tx1.jsonl")
            tx2 = os.path.join(tmp, "tx2.jsonl")
            pad = "".join(
                json.dumps({"type": "PLANNER_RESPONSE", "step_index": i, "input_tokens": 2000, "cache_read_tokens": 180000, "output_tokens": 100}) + "\n"
                for i in range(480, 490)
            )
            cp = json.dumps({"type": "CHECKPOINT", "step_index": 490, "created_at": "2026-12-26T13:51:02Z"}) + "\n"
            after = json.dumps({"type": "PLANNER_RESPONSE", "step_index": 491, "input_tokens": 3000, "cache_read_tokens": 190000, "output_tokens": 150}) + "\n"
            with open(tx1, "w", encoding="utf-8") as f:
                f.write(pad + cp + after)
            with open(tx2, "w", encoding="utf-8") as f:
                f.write(cp + after)

            pay1 = json.dumps({"conversationId": "dogfood-b", "cwd": tmp, "transcriptPath": tx1})
            p1, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay1, env=env)
            assert p1.returncode == 0 and p1.stderr == "", f"pre-inv 1 failed: {p1.stderr}"
            assert '"metadata"' not in p1.stdout, f"forbidden metadata field: {p1.stdout}"
            assert "post-compact anchor" in p1.stdout, f"expected anchor on call 1: {p1.stdout}"

            pay2 = json.dumps({"conversationId": "dogfood-b", "cwd": tmp, "transcriptPath": tx2})
            p2, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay2, env=env)
            assert p2.returncode == 0 and p2.stderr == "", f"pre-inv 2 failed: {p2.stderr}"
            assert "post-compact anchor" not in p2.stdout, f"duplicate anchor on sliding tail: {p2.stdout}"

            tx_cw = os.path.join(tmp, "tx_cw.jsonl")
            with open(tx_cw, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "step_index": 1, "input_tokens": 10000, "cache_read_tokens": 220000, "output_tokens": 100}) + "\n")
            pay_cw = json.dumps({"conversationId": "dogfood-cw", "cwd": tmp, "transcriptPath": tx_cw})
            pc1, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay_cw, env=env)
            pc2, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay_cw, env=env)
            assert pc1.returncode == 0 and pc2.returncode == 0
            assert "cache-watch" in pc1.stdout.lower() or "context" in pc1.stdout.lower(), f"expected cache_watch alert: {pc1.stdout}"
            assert pc1.stdout != pc2.stdout, f"cache_watch fired identically twice: {pc2.stdout}"

            # Keepalive enable + status over /rpc
            pk1, _ = run_cmd([bin_path, "keepalive", "enable", "dogfood-b"], env=env)
            assert pk1.returncode == 0, f"keepalive enable failed: {pk1.stdout} {pk1.stderr}"
            pk2, _ = run_cmd([bin_path, "keepalive", "status", "--json"], env=env)
            assert pk2.returncode == 0, f"keepalive status failed: {pk2.stdout} {pk2.stderr}"
            ka = json.loads(pk2.stdout)
            assert any(s.get("convId") == "dogfood-b" and s.get("enabled") is True for s in ka.get("sessions", [])), f"keepalive session missing: {ka}"

    print(
        f"[PASS] Suite B: audit cache ({dt_cache:.1f}ms, in={m_in.group(1)}, hit={m_hr.group(1)}%, "
        f"last={m_last.group(1)}, cmp={m_cmp.group(1)}), audit safety ({dt_safe:.1f}ms, "
        f"files={m_files.group(1)}), sliding-tail PreInvocation + cache_watch once + keepalive /rpc"
    )


class _QuietHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = (
            "<!DOCTYPE html><html><head><style>.h{display:none}</style></head>"
            "<body><script>var bad='SECRET_JS';</script>"
            "<h1>Dogfood HTTP Heading &amp; Docs</h1>"
            "<p>Needle TOKEN_HTML_999 rendered cleanly.</p></body></html>"
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def suite_c(plugin_dir):
    bin_path = os.path.join(plugin_dir, "bin", "agy-blood")
    with tempfile.TemporaryDirectory(prefix="agy-dogfood-c-") as tmp:
        db_block = os.path.join(tmp, "block.db")
        db_allow = os.path.join(tmp, "allow.db")
        cfg_block = os.path.join(tmp, "cfg_block.json")
        cfg_allow = os.path.join(tmp, "cfg_allow.json")
        with open(cfg_block, "w", encoding="utf-8") as f:
            json.dump({"allowPrivateUrls": False, "readGuardMode": "soft"}, f)
        with open(cfg_allow, "w", encoding="utf-8") as f:
            json.dump({"allowPrivateUrls": True, "readGuardMode": "soft"}, f)

        sample = os.path.join(tmp, "sample.txt")
        with open(sample, "w", encoding="utf-8") as f:
            f.write("alpha needle\nbeta line\ngamma\n")
        big_file = os.path.join(tmp, "big.log")
        with open(big_file, "w", encoding="utf-8") as f:
            f.write(("log entry 1234567890 abcdefghij\n") * 2000)
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.email", "dogfood@local"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.name", "dogfood"], cwd=tmp, check=True)
        subprocess.run(["git", "add", "sample.txt"], cwd=tmp, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp, check=True)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
        http_port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            url = f"http://127.0.0.1:{http_port}/doc"
            with temp_daemon(bin_path, db_block, cfg_path=cfg_block, cwd=tmp) as (_p, base_block, env_block):
                fast_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "batch_search", "arguments": {"cwd": tmp, "queries": [{"type": "text", "pattern": "needle"}, {"type": "glob", "pattern": "*.txt"}]}}},
                    {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "read_slices", "arguments": {"cwd": tmp, "lineRanges": [f"{sample}:1-2"]}}},
                    {"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "apply_edits", "arguments": {"cwd": tmp, "edits": [{"path": sample, "hunks": [{"target": "beta line", "replacement": "beta updated"}]}], "verify": "grep -q 'beta updated' sample.txt"}}},
                    {"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "run_checks", "arguments": {"cwd": tmp, "commands": [{"name": "ok", "command": "echo RUN_CHECKS_OK"}]}}},
                ]
                f_rep, _ = mcp_http_roundtrip(base_block, "fast", fast_reqs, cwd=tmp)
                assert "needle" in tool_text(f_rep[10])
                assert "beta line" in tool_text(f_rep[11])
                assert "verify" in tool_text(f_rep[12]).lower() or "ok" in tool_text(f_rep[12]).lower()
                assert "RUN_CHECKS_OK" in tool_text(f_rep[13])

                ssrf_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "url": url}}},
                ]
                s_rep, _ = mcp_http_roundtrip(base_block, "context", ssrf_reqs, cwd=tmp)
                assert s_rep[20]["result"].get("isError") or "block" in tool_text(s_rep[20]).lower() or "private" in tool_text(s_rep[20]).lower(), f"SSRF not blocked: {s_rep[20]}"

                # 5 hooks over /rpc
                ps, _ = run_cmd([bin_path, "hook", "session-start"], input_text=json.dumps({"conversationId": "hook-c", "cwd": tmp}), env=env_block)
                assert ps.returncode == 0 and "Git status:" in ps.stdout, f"session-start missing git status: {ps.stdout}"
                con = sqlite3.connect(f"file:{db_block}?mode=ro", uri=True)
                rc_cnt = con.execute("SELECT COUNT(*) FROM repo_cache").fetchone()[0]
                con.close()
                assert rc_cnt >= 1, f"repo_cache not populated on session-start: {rc_cnt}"

                pre_big = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "read_file", "args": {"Path": big_file}}})
                pr1, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_big, env=env_block)
                pr2, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_big, env=env_block)
                assert json.loads(pr1.stdout)["decision"] == "deny", f"expected soft deny on 1st oversized read: {pr1.stdout}"
                assert json.loads(pr2.stdout)["decision"] == "allow", f"expected allow on retry: {pr2.stdout}"

                pre_sm = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "read_file", "args": {"Path": sample}}})
                s1, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
                s2, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
                s3, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
                assert json.loads(s1.stdout)["decision"] == "allow"
                assert json.loads(s2.stdout)["decision"] in ("allow", "deny")
                assert json.loads(s3.stdout)["decision"] == "allow", f"3-strike regression: {s1.stdout} {s2.stdout} {s3.stdout}"

                pre_cat = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "run_command", "args": {"CommandLine": f"cat {big_file}", "WaitMsBeforeAsync": 5000}}})
                pc, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_cat, env=env_block)
                assert json.loads(pc.stdout)["decision"] == "deny", f"cat guard missed: {pc.stdout}"

                pre_git = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "run_command", "args": {"CommandLine": "git status", "WaitMsBeforeAsync": 5000}}})
                pg, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_git, env=env_block)
                pg_obj = json.loads(pg.stdout)
                assert "overwrite" in pg_obj and "cli-filter" in pg_obj["overwrite"]["CommandLine"], f"cli-filter not rewritten: {pg.stdout}"
                pf, _ = run_cmd(["sh", "-c", pg_obj["overwrite"]["CommandLine"]], cwd=tmp, env=env_block)
                assert pf.returncode == 0, f"cli-filter exec failed: {pf.stdout} {pf.stderr}"

                post_mcp = json.dumps({
                    "conversationId": "hook-c",
                    "cwd": tmp,
                    "toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "agy-blood_fast", "ToolName": "apply_edits", "Arguments": {"edits": [{"path": sample}]}}},
                    "toolResponse": {"isError": False},
                })
                pm, _ = run_cmd([bin_path, "hook", "post-tool-use"], input_text=post_mcp, env=env_block)
                assert pm.returncode == 0 and json.loads(pm.stdout) == {}

                post_echo = json.dumps({
                    "conversationId": "hook-c",
                    "cwd": tmp,
                    "toolCall": {"name": "run_command", "args": {"CommandLine": "echo '=== BUILD CHECK ===' && ls -la"}},
                    "toolResponse": {"exitCode": 0},
                })
                assert run_cmd([bin_path, "hook", "post-tool-use"], input_text=post_echo, env=env_block)[0].returncode == 0

                post_test = json.dumps({
                    "conversationId": "hook-c",
                    "cwd": tmp,
                    "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest tests/\n-q"}},
                    "toolResponse": {"exitCode": 0},
                })
                assert run_cmd([bin_path, "hook", "post-tool-use"], input_text=post_test, env=env_block)[0].returncode == 0

                con = sqlite3.connect(f"file:{db_block}?mode=ro", uri=True)
                row = con.execute("SELECT modified_files_json, last_test_json, last_build_json FROM session_checkpoints WHERE session_id='hook-c'").fetchone()
                con.close()
                assert row is not None, "session_checkpoints row missing"
                mod_json, test_json, build_json = row
                assert "sample.txt" in (mod_json or ""), f"sample.txt missing from modified_files_json: {row}"
                assert test_json and "pytest" in test_json and "\n" not in test_json, f"bad last_test_json: {row}"
                assert "echo" not in (build_json or "").lower(), f"false-positive echo classified as build: {row}"
                assert "\n" not in (build_json or ""), f"newline leaked into last_build_json: {row}"

                # Stop hook updates keepalive idleAnchorMs
                p_stop, _ = run_cmd([bin_path, "hook", "stop"], input_text=json.dumps({"conversationId": "stop-c"}), env=env_block)
                assert p_stop.returncode == 0 and json.loads(p_stop.stdout)["decision"] == "allow"
                pk, _ = run_cmd([bin_path, "keepalive", "status", "--json"], env=env_block)
                ka = json.loads(pk.stdout)
                assert any(s.get("convId") == "stop-c" and s.get("idleAnchorMs", 0) > 0 for s in ka.get("sessions", [])), f"stop did not set idleAnchorMs: {ka}"

            # Offline fail-open check (unused port + non-existent DB)
            dead_port = find_free_port()
            nonexist_db = os.path.join(tmp, "should-not-exist.db")
            env_offline = {**os.environ, "AGY_BLOOD_DAEMON_PORT": str(dead_port), "AGY_BLOOD_DB_PATH": nonexist_db}
            p_off, _ = run_cmd([bin_path, "hook", "stop"], input_text=json.dumps({"conversationId": "off-c"}), env=env_offline)
            assert p_off.returncode == 0 and json.loads(p_off.stdout)["decision"] == "allow"
            assert not os.path.exists(nonexist_db), "Offline Stop hook created DB file!"

            # All 8 context tools via Streamable HTTP
            with temp_daemon(bin_path, db_allow, cfg_path=cfg_allow, cwd=tmp, extra_env={"OPENAI_API_KEY": "sk-proj-DO_NOT_LEAK_1234567890"}) as (_p2, base_allow, _env_allow):
                long_cjk = ("路由器固件升级与安全检查记录。\n" * 60) + "UNIQUE_CJK_路由表_777\n" + ("尾部补齐文字内容测试分页偏移。\n" * 40)
                ctx_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 30, "method": "tools/call", "params": {"name": "ctx_doctor", "arguments": {"cwd": tmp}}},
                    {"jsonrpc": "2.0", "id": 31, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "url": url, "label": "http-doc"}}},
                    {"jsonrpc": "2.0", "id": 32, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "content": long_cjk, "label": "cjk-doc"}}},
                    {"jsonrpc": "2.0", "id": 33, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "queries": ["TOKEN_HTML_999"]}}},
                    {"jsonrpc": "2.0", "id": 34, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "queries": ["路由表"]}}},
                    {"jsonrpc": "2.0", "id": 35, "method": "tools/call", "params": {"name": "ctx_execute", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "intent": "verify env secret redaction and json crush", "language": "python", "code": "import os, json\nprint(json.dumps({'has_key': 'OPENAI_API_KEY' in os.environ, 'items': [{'id': i, 'v': 'x'*20} for i in range(120)]}))"}}},
                    {"jsonrpc": "2.0", "id": 36, "method": "tools/call", "params": {"name": "ctx_batch", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "commands": ["echo BATCH_OK"], "queries": ["BATCH_OK"]}}},
                    {"jsonrpc": "2.0", "id": 37, "method": "tools/call", "params": {"name": "ctx_stats", "arguments": {"cwd": tmp, "sessionId": "dogfood-c"}}},
                    {"jsonrpc": "2.0", "id": 38, "method": "tools/call", "params": {"name": "ctx_resume", "arguments": {"cwd": tmp, "sessionId": "dogfood-c"}}},
                ]
                c_rep, _ = mcp_http_roundtrip(base_allow, "context", ctx_reqs, cwd=tmp)
                assert "native Blood (zero Node.js)" in tool_text(c_rep[30])
                t_html = tool_text(c_rep[33])
                assert "TOKEN_HTML_999" in t_html and "SECRET_JS" not in t_html, f"HTML strip failed: {t_html}"
                assert "路由表" in tool_text(c_rep[34]), f"CJK search failed: {tool_text(c_rep[34])}"
                t_exec = tool_text(c_rep[35])
                assert '"has_key": false' in t_exec.lower() or "false" in t_exec.lower(), f"env secret leaked: {t_exec}"
                assert "DO_NOT_LEAK" not in t_exec
                assert "BATCH_OK" in tool_text(c_rep[36]), f"ctx_batch missed BATCH_OK: {tool_text(c_rep[36])}"
                assert "Sources:" in tool_text(c_rep[37])
                assert "dogfood-c" in tool_text(c_rep[38]) or "resume" in tool_text(c_rep[38]).lower()

                m_src = re.search(r"\b(src_[A-Za-z0-9_:-]+|[0-9a-f]{8,})\b", tool_text(c_rep[32]))
                assert m_src, f"ctx_index did not return sourceId: {tool_text(c_rep[32])}"
                cjk_sid = m_src.group(1)
                exp_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 40, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "sourceId": cjk_sid, "ord": 0, "byteOffset": 0}}},
                ]
                e_rep, _ = mcp_http_roundtrip(base_allow, "context", exp_reqs, cwd=tmp)
                t_exp = tool_text(e_rep[40])
                assert "路由器固件升级" in t_exp, f"chunk expand failed for {cjk_sid}: {t_exp}"
                m_next = re.search(r"nextByteOffset:\s*(\d+)", t_exp)
                if m_next:
                    next_off = int(m_next.group(1))
                    pg_reqs = mcp_init_reqs() + [
                        {"jsonrpc": "2.0", "id": 41, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "sourceId": cjk_sid, "ord": 0, "byteOffset": next_off}}},
                    ]
                    pg_rep, _ = mcp_http_roundtrip(base_allow, "context", pg_reqs, cwd=tmp)
                    assert tool_text(pg_rep[41]).strip(), f"byteOffset={next_off} returned empty text"

                purge_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 39, "method": "tools/call", "params": {"name": "ctx_purge", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "scope": "session", "vacuum": False}}},
                ]
                pu_rep, _ = mcp_http_roundtrip(base_allow, "context", purge_reqs, cwd=tmp)
                assert "Purged" in tool_text(pu_rep[39])
        finally:
            srv.shutdown()
            srv.server_close()

    print("[PASS] Suite C: 4 fast + 8 context Streamable HTTP tools + 5 /rpc hooks + offline fail-open")


def _check_agy_log_clean(log_path, label):
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read()
    bad_hits = []
    for i, line in enumerate(txt.splitlines(), 1):
        low = line.lower()
        if ("agy-dart" in low or "agy-blood" in low) and (
            "panic" in low or "hook error" in low or "failed to execute hook" in low
            or "mcp error" in low or "invalid json" in low or "connection closed" in low
        ):
            bad_hits.append(f"L{i}: {line[:200]}")
    assert not bad_hits, f"{label} had hook/MCP errors in {log_path}: {bad_hits[:5]}"


def suite_d(plugin_dir, agy_bin):
    bin_path = os.path.join(plugin_dir, "bin", "agy-blood")

    def _get_live_reqs():
        ps, _ = run_cmd([bin_path, "daemon", "status", "--json"])
        assert ps.returncode == 0, f"daemon status failed: {ps.stdout} {ps.stderr}"
        obj = json.loads(ps.stdout)
        return obj.get("stats", {}).get("reqsTotal", 0)

    reqs_before = _get_live_reqs()
    with tempfile.TemporaryDirectory(prefix="agy-dogfood-d1-") as tmp1:
        f_alpha = os.path.join(tmp1, "alpha.txt")
        with open(f_alpha, "w", encoding="utf-8") as f:
            f.write("DOGFOOD_SEARCH_TAG\nhello_before\nend\n")
        f_big = os.path.join(tmp1, "oversized.log")
        with open(f_big, "w", encoding="utf-8") as f:
            f.write(("noise line 0123456789 abcdefghij\n") * 2000)
        subprocess.run(["git", "init", "-q"], cwd=tmp1, check=True)
        subprocess.run(["git", "config", "user.email", "d1@local"], cwd=tmp1, check=True)
        subprocess.run(["git", "config", "user.name", "d1"], cwd=tmp1, check=True)
        subprocess.run(["git", "add", "alpha.txt"], cwd=tmp1, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp1, check=True)

        log1 = os.path.join(tmp1, "agy-d1.log")
        prompt1 = (
            f"Do these exact steps in workspace {tmp1}, using the agy-blood_fast MCP tools (pass cwd={tmp1!r}):\n"
            f"1. Call mcp_agy-blood_fast_batch_search for text 'DOGFOOD_SEARCH_TAG'.\n"
            f"2. Call mcp_agy-blood_fast_read_slices on '{f_alpha}:1-3'.\n"
            f"3. Call mcp_agy-blood_fast_apply_edits to replace 'hello_before' with 'hello_after_dogfood' in '{f_alpha}' with verify=\"grep -q hello_after_dogfood alpha.txt\".\n"
            f"4. Call mcp_agy-blood_fast_run_checks with command \"echo D1_CHECK_OK\".\n"
            f"5. Call run_command with CommandLine=\"git status\" and WaitMsBeforeAsync=5000.\n"
            f"6. Try read_file on '{f_big}' (if denied once by read guard, use read_slices or stop retrying).\n"
            "Reply concisely with the word D1_DONE."
        )
        p1, dt1 = run_cmd(
            [agy_bin, "--dangerously-skip-permissions", "--no-server", "--output-format", "json", "--log-file", log1, f"--print={prompt1}"],
            cwd=tmp1,
            timeout=180,
        )
        assert p1.returncode == 0, f"D1 rc={p1.returncode}: stdout={p1.stdout[-400:]} stderr={p1.stderr[-400:]}"
        with open(f_alpha, "r", encoding="utf-8") as f:
            alpha_after = f.read()
        assert "hello_after_dogfood" in alpha_after, f"D1 edit did not apply: {alpha_after!r}"
        _check_agy_log_clean(log1, "Suite D1")
        print(f"[PASS] Suite D1 (real agy fast Streamable HTTP + /rpc hooks): {dt1/1000.0:.1f}s, alpha.txt edited, 0 hook/MCP errors")

    with tempfile.TemporaryDirectory(prefix="agy-dogfood-d2-") as tmp2:
        f_doc = os.path.join(tmp2, "notes.md")
        with open(f_doc, "w", encoding="utf-8") as f:
            f.write("# Dogfood Retrieval Note\n\nSecret sentinel: ALPHA_RETRIEVAL_4242\n中文检索词：路由器安全基线\n")
        log2 = os.path.join(tmp2, "agy-d2.log")
        prompt2 = (
            f"Do these exact steps in workspace {tmp2} using call_mcp_tool on ServerName='agy-blood_context' (pass cwd={tmp2!r}):\n"
            "1. Call ctx_doctor and confirm the output mentions 'native Blood (zero Node.js)'.\n"
            f"2. Call ctx_index with path='{f_doc}' and label='dogfood-notes'.\n"
            "3. Call ctx_search with queries=['ALPHA_RETRIEVAL_4242', '路由器安全基线'].\n"
            "4. Call ctx_execute with intent='print marker', language='python', code=\"print('EXEC_D2_OK')\".\n"
            "5. Call ctx_stats.\n"
            "Reply concisely with the exact sentinel, the Chinese phrase, EXEC_D2_OK, whether native Blood appeared, and D2_DONE."
        )
        p2, dt2 = run_cmd(
            [agy_bin, "--dangerously-skip-permissions", "--no-server", "--output-format", "json", "--log-file", log2, f"--print={prompt2}"],
            cwd=tmp2,
            timeout=180,
        )
        assert p2.returncode == 0, f"D2 rc={p2.returncode}: stdout={p2.stdout[-400:]} stderr={p2.stderr[-400:]}"
        out2 = p2.stdout
        assert "ALPHA_RETRIEVAL_4242" in out2, f"D2 missed English sentinel: {out2[-500:]}"
        assert "路由器安全基线" in out2, f"D2 missed CJK phrase: {out2[-500:]}"
        assert "EXEC_D2_OK" in out2, f"D2 missed EXEC_D2_OK: {out2[-500:]}"
        assert "native Blood" in out2 or "zero Node" in out2, f"D2 missed native Blood marker: {out2[-500:]}"
        _check_agy_log_clean(log2, "Suite D2")
        print(f"[PASS] Suite D2 (real agy context Streamable HTTP + /rpc hooks): {dt2/1000.0:.1f}s, EN+CJK hits, 0 hook/MCP errors")

    reqs_after = _get_live_reqs()
    assert reqs_after > reqs_before, f"live daemon reqsTotal did not increase during Suite D: {reqs_before} -> {reqs_after}"
    print(f"[PASS] Suite D live-daemon traffic verified: reqsTotal {reqs_before} -> {reqs_after}")


def _rpc_result(base_url, method, params=None, headers=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    code, _, raw = _http_json(f"{base_url}/rpc", method="POST", body=body, headers=headers)
    assert code == 200, f"rpc {method} HTTP {code}: {raw}"
    obj = json.loads(raw)
    assert "result" in obj, f"rpc {method} missing result: {obj}"
    return obj["result"]


def suite_e(plugin_dir):
    bin_path = os.path.join(plugin_dir, "bin", "agy-blood")

    # 1. CLI strictness & non-loopback fail-closed guards
    p_leg, _ = run_cmd([bin_path, "mcp", "fast"])
    assert p_leg.returncode == 2, f"legacy 'mcp fast' should exit 2, got {p_leg.returncode}: {p_leg.stderr}"
    for bad_cmd in ([bin_path, "daemon", "status", "--bogus"], [bin_path, "keepalive", "status", "--bogus"]):
        pb, _ = run_cmd(bad_cmd)
        assert pb.returncode == 2, f"{bad_cmd} should exit 2, got {pb.returncode}: {pb.stdout} {pb.stderr}"
    for help_cmd in ([bin_path, "daemon", "--help"], [bin_path, "keepalive", "--help"]):
        ph, _ = run_cmd(help_cmd)
        assert ph.returncode == 0, f"{help_cmd} should exit 0, got {ph.returncode}: {ph.stderr}"
    nl_port = find_free_port()
    p_nl, _ = run_cmd([bin_path, "daemon", "serve", "--host", "0.0.0.0", "--port", str(nl_port)])
    assert p_nl.returncode == 2 and "token" in p_nl.stderr.lower(), f"non-loopback bind without token must fail closed: rc={p_nl.returncode} err={p_nl.stderr!r}"

    with tempfile.TemporaryDirectory(prefix="agy-dogfood-e-") as tmp:
        fake_home = os.path.join(tmp, "home")
        os.makedirs(fake_home, exist_ok=True)
        # 2. Real daemon start (setsid detachment) -> status -> idempotent start -> restart -> idempotent stop
        lc_port = find_free_port()
        lc_db = os.path.join(tmp, "lifecycle.db")
        lc_env = {**os.environ, "HOME": fake_home, "AGY_BLOOD_DB_PATH": lc_db, "AGY_BLOOD_DAEMON_PORT": str(lc_port)}
        try:
            ps, _ = run_cmd([bin_path, "daemon", "start", "--port", str(lc_port), "--json"], env=lc_env)
            assert ps.returncode == 0 and json.loads(ps.stdout).get("ok") is True, f"daemon start failed: rc={ps.returncode} out={ps.stdout} err={ps.stderr}"
            pst, _ = run_cmd([bin_path, "daemon", "status", "--port", str(lc_port), "--json"], env=lc_env)
            assert pst.returncode == 0, f"daemon status failed: {pst.stdout} {pst.stderr}"
            expected_ver = _binary_version(bin_path)
            st_obj = json.loads(pst.stdout)
            assert st_obj.get("running") is True and st_obj.get("health", {}).get("version") == expected_ver, f"unexpected status: {st_obj}"
            ps2, _ = run_cmd([bin_path, "daemon", "start", "--port", str(lc_port), "--json"], env=lc_env)
            assert ps2.returncode == 0 and json.loads(ps2.stdout).get("alreadyRunning") is True, f"second daemon start failed: {ps2.stdout}"
            pke1, _ = run_cmd([bin_path, "keepalive", "enable", "--port", str(lc_port)], env=lc_env)
            assert pke1.returncode == 0, f"keepalive enable global failed: {pke1.stdout} {pke1.stderr}"
            pkd1, _ = run_cmd([bin_path, "keepalive", "disable", "conv-persist-e2e", "--port", str(lc_port)], env=lc_env)
            assert pkd1.returncode == 0, f"keepalive disable session failed: {pkd1.stdout} {pkd1.stderr}"
            pr, _ = run_cmd([bin_path, "daemon", "restart", "--port", str(lc_port), "--json"], env=lc_env)
            assert pr.returncode == 0 and json.loads(pr.stdout).get("ok") is True, f"daemon restart failed: {pr.stdout} {pr.stderr}"
            hcode, _, _ = _http_json(f"http://127.0.0.1:{lc_port}/health")
            assert hcode == 200, f"health after restart returned {hcode}"
            # Auto-rehydration: stale pre-restart Mcp-Session-Id succeeds with 200 instead of 404
            rh_code, _, rh_raw = _http_json(
                f"http://127.0.0.1:{lc_port}/mcp/fast",
                method="POST",
                body={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                headers={"Accept": "application/json, text/event-stream", "Mcp-Session-Id": "mcp_pre_restart_stale_e2e"},
            )
            assert rh_code == 200 and "batch_search" in rh_raw, f"MCP session auto-rehydrate failed: HTTP {rh_code}: {rh_raw}"
            rh_stats = _rpc_result(f"http://127.0.0.1:{lc_port}", "daemon.stats")
            assert rh_stats.get("sessionRehydrates", 0) >= 1, f"expected sessionRehydrates >= 1: {rh_stats}"
            pks, _ = run_cmd([bin_path, "keepalive", "status", "--port", str(lc_port), "--json"], env=lc_env)
            assert pks.returncode == 0, f"keepalive status after restart failed: {pks.stdout} {pks.stderr}"
            ka_after = json.loads(pks.stdout)
            assert ka_after.get("globalEnabled") is True, f"keepalive globalEnabled did not persist across restart: {ka_after}"
            assert any(s.get("convId") == "conv-persist-e2e" and s.get("enabled") is False for s in ka_after.get("sessions", [])), (
                f"keepalive session override did not persist across restart: {ka_after}"
            )
            pstop1, _ = run_cmd([bin_path, "daemon", "stop", "--port", str(lc_port), "--json"], env=lc_env)
            assert pstop1.returncode == 0 and json.loads(pstop1.stdout).get("stopped") is True, f"daemon stop 1 failed: {pstop1.stdout}"
            pstop2, _ = run_cmd([bin_path, "daemon", "stop", "--port", str(lc_port), "--json"], env=lc_env)
            assert pstop2.returncode == 0 and json.loads(pstop2.stdout).get("alreadyStopped") is True, f"daemon stop 2 not idempotent: {pstop2.stdout}"
            pst_off, _ = run_cmd([bin_path, "daemon", "status", "--port", str(lc_port), "--json"], env=lc_env)
            assert pst_off.returncode == 1 and json.loads(pst_off.stdout).get("running") is False, f"daemon status after stop unexpected: rc={pst_off.returncode} out={pst_off.stdout}"
        finally:
            run_cmd([bin_path, "daemon", "stop", "--port", str(lc_port)], env=lc_env)

        # 3. Bearer auth, Origin guard, JSON-RPC 2.0 protocol contract & /mcp/unified
        tok = "e2e-secret-tok"
        tok_db = os.path.join(tmp, "tok.db")
        with temp_daemon(bin_path, tok_db, cwd=tmp, token=tok) as (tok_port, tok_base, _tok_env):
            auth_hdr = {"Authorization": f"Bearer {tok}"}
            bad_hdr = {"Authorization": "Bearer wrong-tok"}
            assert _http_json(f"{tok_base}/health")[0] == 200
            assert _http_json(f"{tok_base}/health", method="POST")[0] == 401
            assert _http_json(f"{tok_base}/health", method="POST", headers=auth_hdr)[0] == 405
            assert _http_json(f"{tok_base}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "daemon.stats"})[0] == 401
            assert _http_json(f"{tok_base}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "daemon.stats"}, headers=bad_hdr)[0] == 401
            assert _http_json(f"{tok_base}/mcp/fast", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "initialize"})[0] == 401
            assert _http_json(f"{tok_base}/rpc", method="GET", headers=auth_hdr)[0] == 405

            bad_json_req = urllib.request.Request(
                f"{tok_base}/rpc",
                data=b"{not-json",
                headers={"Content-Type": "application/json", **auth_hdr},
                method="POST",
            )
            try:
                with urllib.request.urlopen(bad_json_req, timeout=5) as resp:
                    bj_raw = resp.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                bj_raw = e.read().decode("utf-8")
            assert json.loads(bj_raw).get("error", {}).get("code") == -32700, f"expected -32700 parse error: {bj_raw}"

            _, _, unk_raw = _http_json(f"{tok_base}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 9, "method": "no.such.method"}, headers=auth_hdr)
            assert json.loads(unk_raw).get("error", {}).get("code") == -32601, f"expected -32601 method not found: {unk_raw}"

            ptok_st, _ = run_cmd([bin_path, "daemon", "status", "--port", str(tok_port), "--token", tok, "--json"])
            assert ptok_st.returncode == 0 and json.loads(ptok_st.stdout).get("running") is True, f"authed daemon status failed: {ptok_st.stdout} {ptok_st.stderr}"

        # 4. Origin guard, /mcp/unified, P1 caches, cross-session read_dedup invalidation, async trigrams & doom-loop
        repo_dir = os.path.join(tmp, "repo")
        os.makedirs(repo_dir, exist_ok=True)
        big_py = os.path.join(repo_dir, "big_mod.py")
        with open(big_py, "w", encoding="utf-8") as f:
            f.write("def alpha():\n    return 1\n\ndef beta():\n    return 2\n" + ("# padding line 1234567890 abcdefghij\n" * 1700))
        shared_txt = os.path.join(repo_dir, "shared.txt")
        with open(shared_txt, "w", encoding="utf-8") as f:
            f.write("line_one_original\n" + ("shared payload content 0123456789\n" * 200))
        subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
        subprocess.run(["git", "config", "user.email", "e2e@local"], cwd=repo_dir, check=True)
        subprocess.run(["git", "config", "user.name", "e2e"], cwd=repo_dir, check=True)
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=repo_dir, check=True)

        p1_db = os.path.join(tmp, "p1.db")
        with temp_daemon(bin_path, p1_db, cwd=repo_dir) as (p1_port, p1_base, p1_env):
            assert _http_json(f"{p1_base}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "daemon.stats"}, headers={"Origin": "https://evil.example.com"})[0] == 403
            assert _http_json(f"{p1_base}/rpc", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": "daemon.stats"}, headers={"Origin": f"http://127.0.0.1:{p1_port}"})[0] == 200

            uni_rep, _ = mcp_http_roundtrip(
                p1_base,
                "unified",
                mcp_init_reqs() + [{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}],
                cwd=repo_dir,
            )
            uni_tools = uni_rep[2]["result"].get("tools", [])
            assert len(uni_tools) == 12, f"expected 12 unified tools, got {len(uni_tools)}: {[t.get('name') for t in uni_tools]}"

            # Outline LRU hit across two sessions
            for sid in ("sess-o1", "sess-o2"):
                po, _ = run_cmd(
                    [bin_path, "hook", "pre-tool-use"],
                    input_text=json.dumps({"conversationId": sid, "cwd": repo_dir, "toolCall": {"name": "read_file", "args": {"Path": big_py}}}),
                    env=p1_env,
                )
                assert po.returncode == 0 and json.loads(po.stdout)["decision"] == "deny", f"expected outline deny for {sid}: {po.stdout}"

            # Repo snapshot cache hit
            for sid in ("sess-r1", "sess-r2"):
                prs, _ = run_cmd(
                    [bin_path, "hook", "session-start"],
                    input_text=json.dumps({"conversationId": sid, "cwd": repo_dir}),
                    env=p1_env,
                )
                assert prs.returncode == 0 and "Git status:" in prs.stdout

            stats_p1 = _rpc_result(p1_base, "daemon.stats")
            assert stats_p1.get("outlineHits", 0) >= 1, f"expected outlineHits >= 1: {stats_p1}"
            assert stats_p1.get("repoHits", 0) >= 1, f"expected repoHits >= 1: {stats_p1}"
            # MCP read_slices({outlines}) also hits global outline_lru
            ol_before = stats_p1.get("outlineHits", 0)
            mcp_http_roundtrip(
                p1_base,
                "fast",
                mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "read_slices", "arguments": {"cwd": repo_dir, "outlines": ["big_mod.py"]}}},
                    {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "read_slices", "arguments": {"cwd": repo_dir, "outlines": ["big_mod.py"]}}},
                ],
                cwd=repo_dir,
            )
            stats_ol = _rpc_result(p1_base, "daemon.stats")
            assert stats_ol.get("outlineHits", 0) >= ol_before + 2, f"read_slices outlines did not hit outline_lru: {ol_before} -> {stats_ol}"

            # Cross-session read_dedup invalidation
            rd_pay = json.dumps({"conversationId": "sess-a", "cwd": repo_dir, "toolCall": {"name": "read_file", "args": {"Path": shared_txt}}})
            ra1, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=rd_pay, env=p1_env)
            assert json.loads(ra1.stdout)["decision"] == "allow", f"first read should allow: {ra1.stdout}"
            rap, _ = run_cmd([bin_path, "hook", "post-tool-use"], input_text=rd_pay, env=p1_env)
            assert rap.returncode == 0
            ra2, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=rd_pay, env=p1_env)
            assert json.loads(ra2.stdout)["decision"] == "deny", f"second read should dedup deny: {ra2.stdout}"

            mcp_http_roundtrip(
                p1_base,
                "fast",
                mcp_init_reqs() + [{
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "apply_edits",
                        "arguments": {
                            "cwd": repo_dir,
                            "sessionId": "sess-b",
                            "edits": [{"path": shared_txt, "hunks": [{"target": "line_one_original", "replacement": "line_one_edited_by_b"}]}],
                        },
                    },
                }],
                cwd=repo_dir,
            )
            ra3, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=rd_pay, env=p1_env)
            assert json.loads(ra3.stdout)["decision"] == "allow", f"cross-session invalidation failed: {ra3.stdout}"

            # Async trigram indexing queue
            mcp_http_roundtrip(
                p1_base,
                "context",
                mcp_init_reqs() + [{
                    "jsonrpc": "2.0",
                    "id": 20,
                    "method": "tools/call",
                    "params": {
                        "name": "ctx_index",
                        "arguments": {
                            "cwd": repo_dir,
                            "sessionId": "sess-tri",
                            "content": "Async trigram payload: prefix_async_trigram_xyz_789_suffix\n",
                            "label": "tri-doc",
                        },
                    },
                }],
                cwd=repo_dir,
            )
            # Immediate substring search & default-session worktree fallback
            tri_rep, _ = mcp_http_roundtrip(
                p1_base,
                "context",
                mcp_init_reqs() + [{
                    "jsonrpc": "2.0",
                    "id": 21,
                    "method": "tools/call",
                    "params": {"name": "ctx_search", "arguments": {"cwd": repo_dir, "sessionId": "sess-tri", "queries": ["trigram_xyz"]}},
                }, {
                    "jsonrpc": "2.0",
                    "id": 22,
                    "method": "tools/call",
                    "params": {"name": "ctx_search", "arguments": {"cwd": repo_dir, "queries": ["trigram_xyz"]}},
                }],
                cwd=repo_dir,
            )
            assert "trigram_xyz" in tool_text(tri_rep[21]), f"substring search missed: {tool_text(tri_rep[21])}"
            assert "trigram_xyz" in tool_text(tri_rep[22]), f"default-session worktree search missed: {tool_text(tri_rep[22])}"

            # 5. Real-time incremental transcript tailing & doom-loop E2E
            tx_doom = os.path.join(tmp, "tx_doom.jsonl")
            with open(tx_doom, "w", encoding="utf-8") as f:
                for _ in range(5):
                    f.write(json.dumps({"type": "GENERIC", "status": "DONE", "content": "error: failed in file body"}) + "\n")
            doom_pay = json.dumps({"conversationId": "doom-e2e", "cwd": repo_dir, "transcriptPath": tx_doom})
            pd0, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=doom_pay, env=p1_env)
            assert pd0.returncode == 0 and "doom-loop" not in pd0.stdout
            time.sleep(2.3)
            pd1, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=doom_pay, env=p1_env)
            assert pd1.returncode == 0 and "doom-loop" not in pd1.stdout, f"false-positive doom-loop on content text: {pd1.stdout}"

            with open(tx_doom, "a", encoding="utf-8") as f:
                for _ in range(3):
                    f.write(json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "mcp_agy-blood_fast_apply_edits"}]}) + "\n")
                    f.write(json.dumps({"type": "GENERIC", "status": "DONE", "exit_code": 1}) + "\n")
            time.sleep(2.3)
            pd2, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=doom_pay, env=p1_env)
            assert pd2.returncode == 0 and "[agy-blood doom-loop]" in pd2.stdout, f"expected doom-loop alert: {pd2.stdout}"
            pd3, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=doom_pay, env=p1_env)
            assert pd3.returncode == 0 and "[agy-blood doom-loop]" not in pd3.stdout, f"duplicate doom-loop alert: {pd3.stdout}"

            # 6. Non-blocking slow worker pool: 2s run_checks must NOT block /health, /rpc, or batch_search
            slow_out = {}

            def _run_slow():
                rep, dt = mcp_http_roundtrip(
                    p1_base,
                    "fast",
                    mcp_init_reqs() + [{
                        "jsonrpc": "2.0",
                        "id": 99,
                        "method": "tools/call",
                        "params": {"name": "run_checks", "arguments": {"cwd": repo_dir, "commands": [{"name": "slow", "command": "sleep 2 && echo SLOW_WORKER_OK"}]}},
                    }],
                    cwd=repo_dir,
                    timeout=15,
                )
                slow_out["text"] = tool_text(rep[99])
                slow_out["dt"] = dt

            t_slow = threading.Thread(target=_run_slow)
            t_slow.start()
            time.sleep(0.25)
            fast_times = []
            for _ in range(2):
                t0 = time.monotonic()
                hc, _, _ = _http_json(f"{p1_base}/health", timeout=2)
                assert hc == 200
                fast_times.append((time.monotonic() - t0) * 1000.0)
                t0 = time.monotonic()
                _rpc_result(p1_base, "daemon.stats")
                fast_times.append((time.monotonic() - t0) * 1000.0)
                t0 = time.monotonic()
                brep, _ = mcp_http_roundtrip(
                    p1_base,
                    "fast",
                    mcp_init_reqs() + [{"jsonrpc": "2.0", "id": 50, "method": "tools/call", "params": {"name": "batch_search", "arguments": {"cwd": repo_dir, "queries": [{"type": "glob", "pattern": "*.py"}]}}}],
                    cwd=repo_dir,
                    timeout=2,
                )
                assert "big_mod.py" in tool_text(brep[50])
                fast_times.append((time.monotonic() - t0) * 1000.0)
            t_slow.join(timeout=10)
            assert not t_slow.is_alive() and "SLOW_WORKER_OK" in slow_out.get("text", ""), f"slow worker failed: {slow_out}"
            assert max(fast_times) < 500.0, f"reactor blocked by slow run_checks! fast_times_ms={fast_times}"
            stats_sw = _rpc_result(p1_base, "daemon.stats")
            assert stats_sw.get("slowJobsOffloaded", 0) >= 1 and stats_sw.get("slowJobsInFlight", -1) == 0, f"unexpected slow job stats: {stats_sw}"
            assert stats_sw.get("maxMs", 0) >= 1500, f"expected maxMs >= 1500 after 2s slow job: {stats_sw}"

            # Modern 2026-07-28 stateless POST (server/discover & tools/list without Mcp-Session-Id)
            mod_hdrs = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28"}
            mc1, mh1, mr1 = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body={"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}},
                headers=mod_hdrs,
            )
            assert mc1 == 200 and not any(k.lower() == "mcp-session-id" for k in mh1), f"2026-07-28 server/discover failed: HTTP {mc1} {mh1} {mr1}"
            assert "io.modelcontextprotocol/tasks" in mr1, f"server/discover missing tasks extension: {mr1}"

            # Modern 2026-07-28 mcp.tasks async offload: create -> poll -> completed, and create -> cancel -> cancelled
            task_meta = {
                "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientCapabilities": {"extensions": {"io.modelcontextprotocol/tasks": {}}},
            }
            t_start = time.monotonic()
            tc1, _, tr1 = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body={
                    "jsonrpc": "2.0",
                    "id": 300,
                    "method": "tools/call",
                    "params": {
                        "name": "run_checks",
                        "arguments": {"cwd": repo_dir, "commands": [{"name": "t1", "command": "sleep 1 && echo TASK_ASYNC_OK"}]},
                        "_meta": task_meta,
                    },
                },
                headers=mod_hdrs,
                timeout=5,
            )
            t_create_ms = (time.monotonic() - t_start) * 1000.0
            t1_obj = json.loads(tr1).get("result", {})
            assert tc1 == 200 and t_create_ms < 500.0 and t1_obj.get("resultType") == "task" and t1_obj.get("status") == "working", (
                f"expected immediate working task: HTTP {tc1} {t_create_ms:.1f}ms {tr1}"
            )
            tid1 = t1_obj["taskId"]
            t1_done = None
            for _ in range(30):
                gc, _, gr = _http_json(
                    f"{p1_base}/mcp/fast",
                    method="POST",
                    body={"jsonrpc": "2.0", "id": 301, "method": "tasks/get", "params": {"taskId": tid1, "_meta": task_meta}},
                    headers={**mod_hdrs, "Mcp-Name": tid1},
                )
                assert gc == 200, f"tasks/get failed: HTTP {gc} {gr}"
                g_res = json.loads(gr).get("result", {})
                if g_res.get("status") == "completed":
                    t1_done = g_res
                    break
                time.sleep(0.15)
            assert t1_done is not None and "TASK_ASYNC_OK" in json.dumps(t1_done), f"task-1 did not complete with TASK_ASYNC_OK: {t1_done}"

            tc2, _, tr2 = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body={
                    "jsonrpc": "2.0",
                    "id": 302,
                    "method": "tools/call",
                    "params": {
                        "name": "run_checks",
                        "arguments": {"cwd": repo_dir, "commands": [{"name": "t2", "command": "sleep 2 && echo SHOULD_NOT_WIN"}]},
                        "_meta": task_meta,
                    },
                },
                headers=mod_hdrs,
                timeout=5,
            )
            tid2 = json.loads(tr2).get("result", {})["taskId"]
            cc, _, cr = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body={"jsonrpc": "2.0", "id": 303, "method": "tasks/cancel", "params": {"taskId": tid2, "_meta": task_meta}},
                headers={**mod_hdrs, "Mcp-Name": tid2},
            )
            assert cc == 200, f"tasks/cancel failed: HTTP {cc} {cr}"
            gc2, _, gr2 = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body={"jsonrpc": "2.0", "id": 304, "method": "tasks/get", "params": {"taskId": tid2, "_meta": task_meta}},
                headers={**mod_hdrs, "Mcp-Name": tid2},
            )
            assert gc2 == 200 and json.loads(gr2).get("result", {}).get("status") == "cancelled", f"expected cancelled task-2: {gr2}"
            # Concurrent same-session slow tool + fast tools/list must NOT trigger spurious sessionRehydrates
            init_c, init_h, _ = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body=mcp_init_reqs()[0],
                headers={"Accept": "application/json, text/event-stream"},
            )
            assert init_c == 200
            conc_sid = next(v.strip() for k, v in init_h.items() if k.lower() == "mcp-session-id")
            conc_hdrs = {"Accept": "application/json, text/event-stream", "Mcp-Session-Id": conc_sid}
            assert _http_json(f"{p1_base}/mcp/fast", method="POST", body=mcp_init_reqs()[1], headers=conc_hdrs)[0] == 202
            rehyd_before = _rpc_result(p1_base, "daemon.stats").get("sessionRehydrates", 0)
            conc_slow = {}
            def _run_conc_slow():
                sc, _, sr = _http_json(
                    f"{p1_base}/mcp/fast",
                    method="POST",
                    body={"jsonrpc": "2.0", "id": 200, "method": "tools/call", "params": {"name": "run_checks", "arguments": {"cwd": repo_dir, "commands": [{"name": "c", "command": "sleep 1 && echo CONC_OK"}]}}},
                    headers=conc_hdrs,
                    timeout=10,
                )
                conc_slow["code"] = sc
                conc_slow["raw"] = sr
            tc = threading.Thread(target=_run_conc_slow)
            tc.start()
            time.sleep(0.15)
            fc, _, fr = _http_json(f"{p1_base}/mcp/fast", method="POST", body={"jsonrpc": "2.0", "id": 201, "method": "tools/list", "params": {}}, headers=conc_hdrs, timeout=2)
            assert fc == 200 and "batch_search" in fr, f"concurrent same-session tools/list failed: HTTP {fc} {fr}"
            tc.join(timeout=10)
            assert conc_slow.get("code") == 200 and "CONC_OK" in conc_slow.get("raw", ""), f"concurrent slow call failed: {conc_slow}"
            rehyd_after = _rpc_result(p1_base, "daemon.stats").get("sessionRehydrates", 0)
            assert rehyd_after == rehyd_before, f"concurrent same-session calls triggered spurious rehydrate: {rehyd_before} -> {rehyd_after}"
            assert _http_json(f"{p1_base}/mcp/fast", method="DELETE", headers={"Mcp-Session-Id": conc_sid})[0] == 204

            # Phase 2 SSE: (1) live POST notifications/progress streaming, (2) legacy GET SSE listen + DELETE teardown
            import http.client as _http_client
            s_ic, s_ih, _ = _http_json(
                f"{p1_base}/mcp/fast",
                method="POST",
                body=mcp_init_reqs()[0],
                headers={"Accept": "application/json, text/event-stream"},
            )
            assert s_ic == 200
            sse_sid = next(v.strip() for k, v in s_ih.items() if k.lower() == "mcp-session-id")
            sse_hdrs = {"Accept": "application/json, text/event-stream", "Mcp-Session-Id": sse_sid}
            assert _http_json(f"{p1_base}/mcp/fast", method="POST", body=mcp_init_reqs()[1], headers=sse_hdrs)[0] == 202

            # (1) POST with progressToken returns chunked SSE with progress notifications + final JSON-RPC reply
            pc = _http_client.HTTPConnection("127.0.0.1", p1_port, timeout=10)
            pc.request(
                "POST",
                "/mcp/fast",
                body=json.dumps({
                    "jsonrpc": "2.0",
                    "id": 400,
                    "method": "tools/call",
                    "params": {
                        "name": "run_checks",
                        "arguments": {"cwd": repo_dir, "commands": [{"name": "s", "command": "sleep 1 && echo SSE_PROG_OK"}]},
                        "_meta": {"progressToken": "tok-e2e-1"},
                    },
                }),
                headers={"Content-Type": "application/json", **sse_hdrs},
            )
            pr = pc.getresponse()
            assert pr.status == 200 and "text/event-stream" in (pr.getheader("Content-Type") or ""), f"expected SSE response: {pr.status} {pr.getheaders()}"
            sse_body = pr.read().decode("utf-8")
            pc.close()
            events = []
            for block in sse_body.split("\n\n"):
                for ln in block.splitlines():
                    if ln.startswith("data: "):
                        events.append(json.loads(ln[6:]))
            prog_msgs = [e.get("params", {}).get("message", "") for e in events if e.get("method") == "notifications/progress" and e.get("params", {}).get("progressToken") == "tok-e2e-1"]
            assert len(prog_msgs) >= 2 and any("started" in m for m in prog_msgs) and any("executing" in m for m in prog_msgs), f"missing SSE progress events: {events}"
            final_replies = [e for e in events if e.get("id") == 400]
            assert len(final_replies) == 1 and "SSE_PROG_OK" in json.dumps(final_replies[0]), f"missing final SSE reply: {events}"

            # (2) GET /mcp/fast opens chunked SSE listen stream and DELETE closes it cleanly with EOF
            sse_get_state = {}
            def _open_get_sse():
                gc = _http_client.HTTPConnection("127.0.0.1", p1_port, timeout=5)
                gc.request("GET", "/mcp/fast", headers={"Accept": "text/event-stream", "Mcp-Session-Id": sse_sid})
                gr = gc.getresponse()
                sse_get_state["status"] = gr.status
                sse_get_state["ct"] = gr.getheader("Content-Type") or ""
                sse_get_state["first_line"] = gr.readline().decode("utf-8")
                sse_get_state["rest"] = gr.read().decode("utf-8")
                sse_get_state["eof"] = True
                gc.close()
            tg = threading.Thread(target=_open_get_sse)
            tg.start()
            deadline = time.monotonic() + 2.0
            while "first_line" not in sse_get_state and time.monotonic() < deadline:
                time.sleep(0.05)
            assert sse_get_state.get("status") == 200 and "text/event-stream" in sse_get_state.get("ct", ""), f"GET SSE failed: {sse_get_state}"
            assert ": keepalive" in sse_get_state.get("first_line", ""), f"expected initial keepalive comment: {sse_get_state}"
            assert _http_json(f"{p1_base}/mcp/fast", method="DELETE", headers={"Mcp-Session-Id": sse_sid})[0] == 204
            tg.join(timeout=3.0)
            assert not tg.is_alive() and sse_get_state.get("eof") is True, f"GET SSE did not close on DELETE: {sse_get_state}"

    print("[PASS] Suite E: CLI guards, daemon lifecycle, Bearer/Origin/JSON-RPC, /mcp/unified(12), P1 LRU/locks/trigrams, doom-loop, slow worker pool")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugin-dir", default=DEFAULT_PLUGIN_DIR)
    ap.add_argument("--agy-bin", default=DEFAULT_AGY_BIN)
    ap.add_argument("--transcript", default=DEFAULT_TRANSCRIPT)
    ap.add_argument("--suite", choices=["all", "a", "b", "c", "d", "e"], default="all")
    args = ap.parse_args()

    if args.suite in ("all", "a"):
        suite_a(args.plugin_dir, args.agy_bin)
    if args.suite in ("all", "b"):
        suite_b(args.plugin_dir, args.transcript)
    if args.suite in ("all", "c"):
        suite_c(args.plugin_dir)
    if args.suite in ("all", "e"):
        suite_e(args.plugin_dir)
    if args.suite in ("all", "d"):
        suite_d(args.plugin_dir, args.agy_bin)
    print("[DOGFOOD] ALL SELECTED SUITES PASSED")


if __name__ == "__main__":
    main()
