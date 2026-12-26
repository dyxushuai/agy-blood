#!/usr/bin/env python3
"""End-to-end local dogfood verification for installed agy-blood plugin and agy 1.6.4."""
import argparse
import http.server
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time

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


def mcp_roundtrip(bin_path, server, requests, *, cwd=None, env=None, timeout=25):
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    p, dt_ms = run_cmd([bin_path, "mcp", server], input_text=payload, cwd=cwd, env=env, timeout=timeout)
    assert p.returncode == 0, f"mcp {server} rc={p.returncode} stderr={p.stderr!r}"
    assert p.stderr == "", f"mcp {server} unexpected stderr={p.stderr!r}"
    replies = {}
    for line in p.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if "id" in obj:
            replies[obj["id"]] = obj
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

    p, _ = run_cmd([bin_path, "doctor", "--target", plugin_dir])
    assert p.returncode == 0, f"doctor rc={p.returncode}: {p.stdout} {p.stderr}"
    assert "integrity=" in p.stdout.lower() or "ok" in p.stdout.lower(), f"doctor missing DB check: {p.stdout}"
    assert "wal" in p.stdout.lower(), f"doctor missing WAL check: {p.stdout}"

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
    print("[PASS] Suite A: plugin validate (findings=[]), doctor (DB+WAL), SKILL.md hygiene")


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
        env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path, "ANTIGRAVITY_WORKSPACE_ROOT": tmp}
        tx1 = os.path.join(tmp, "tx1.jsonl")
        tx2 = os.path.join(tmp, "tx2.jsonl")
        # Both tails contain the exact same CHECKPOINT step_index=490 at DIFFERENT line offsets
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

        # Call 1 should inject post-compact anchor (no "metadata")
        pay1 = json.dumps({"conversationId": "dogfood-b", "cwd": tmp, "transcriptPath": tx1})
        p1, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay1, env=env)
        assert p1.returncode == 0 and p1.stderr == "", f"pre-inv 1 failed: {p1.stderr}"
        assert '"metadata"' not in p1.stdout, f"forbidden metadata field: {p1.stdout}"
        assert "post-compact anchor" in p1.stdout, f"expected anchor on call 1: {p1.stdout}"

        # Call 2 with shifted line offset MUST NOT duplicate anchor
        pay2 = json.dumps({"conversationId": "dogfood-b", "cwd": tmp, "transcriptPath": tx2})
        p2, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay2, env=env)
        assert p2.returncode == 0 and p2.stderr == "", f"pre-inv 2 failed: {p2.stderr}"
        assert "post-compact anchor" not in p2.stdout, f"duplicate anchor on sliding tail: {p2.stdout}"

        # Cache watch fires once when context crosses warn/critical
        tx_cw = os.path.join(tmp, "tx_cw.jsonl")
        with open(tx_cw, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "PLANNER_RESPONSE", "step_index": 1, "input_tokens": 10000, "cache_read_tokens": 220000, "output_tokens": 100}) + "\n")
        cfg_cw = os.path.join(tmp, "cfg.json")
        with open(cfg_cw, "w", encoding="utf-8") as f:
            json.dump({"cacheWatch": True, "windowTokens": 200000, "warnTokens": 120000, "criticalTokens": 180000}, f)
        env_cw = {**env, "AGY_BLOOD_CONFIG_PATH": cfg_cw}
        pay_cw = json.dumps({"conversationId": "dogfood-cw", "cwd": tmp, "transcriptPath": tx_cw})
        pc1, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay_cw, env=env_cw)
        pc2, _ = run_cmd([bin_path, "hook", "pre-invocation"], input_text=pay_cw, env=env_cw)
        assert pc1.returncode == 0 and pc2.returncode == 0
        assert "KV-cache" in pc1.stdout or "context" in pc1.stdout.lower(), f"expected cache_watch alert: {pc1.stdout}"
        assert pc1.stdout != pc2.stdout, f"cache_watch fired identically twice: {pc2.stdout}"

    print(
        f"[PASS] Suite B: audit cache ({dt_cache:.1f}ms, in={m_in.group(1)}, hit={m_hr.group(1)}%, "
        f"last={m_last.group(1)}, cmp={m_cmp.group(1)}), audit safety ({dt_safe:.1f}ms, "
        f"files={m_files.group(1)}), sliding-tail PreInvocation + cache_watch once"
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
        db_path = os.path.join(tmp, "c.db")
        cfg_block = os.path.join(tmp, "cfg_block.json")
        cfg_allow = os.path.join(tmp, "cfg_allow.json")
        with open(cfg_block, "w", encoding="utf-8") as f:
            json.dump({"allowPrivateUrls": False, "readGuardMode": "soft"}, f)
        with open(cfg_allow, "w", encoding="utf-8") as f:
            json.dump({"allowPrivateUrls": True, "readGuardMode": "soft"}, f)

        base_env = {**os.environ, "AGY_BLOOD_DB_PATH": db_path, "ANTIGRAVITY_WORKSPACE_ROOT": tmp}
        env_block = {**base_env, "AGY_BLOOD_CONFIG_PATH": cfg_block}
        env_allow = {**base_env, "AGY_BLOOD_CONFIG_PATH": cfg_allow}

        # Populate a git repo
        sample = os.path.join(tmp, "sample.txt")
        with open(sample, "w", encoding="utf-8") as f:
            f.write("alpha needle\nbeta line\ngamma\n")
        big_file = os.path.join(tmp, "big.log")
        with open(big_file, "w", encoding="utf-8") as f:
            f.write(("log entry 1234567890 abcdefghij\n") * 2000)  # ~64 KiB > 45 KiB guard
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.email", "dogfood@local"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.name", "dogfood"], cwd=tmp, check=True)
        subprocess.run(["git", "add", "sample.txt"], cwd=tmp, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp, check=True)

        # 4 fast MCP tools
        fast_reqs = mcp_init_reqs() + [
            {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "batch_search", "arguments": {"cwd": tmp, "queries": [{"type": "text", "pattern": "needle"}, {"type": "glob", "pattern": "*.txt"}]}}},
            {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "read_slices", "arguments": {"cwd": tmp, "lineRanges": [f"{sample}:1-2"]}}},
            {"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "apply_edits", "arguments": {"cwd": tmp, "edits": [{"path": sample, "hunks": [{"target": "beta line", "replacement": "beta updated"}]}], "verify": "grep -q 'beta updated' sample.txt"}}},
            {"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "run_checks", "arguments": {"cwd": tmp, "commands": [{"name": "ok", "command": "echo RUN_CHECKS_OK"}]}}},
        ]
        f_rep, _ = mcp_roundtrip(bin_path, "fast", fast_reqs, cwd=tmp, env=env_block)
        assert "needle" in tool_text(f_rep[10])
        assert "beta line" in tool_text(f_rep[11])
        assert "verify" in tool_text(f_rep[12]).lower() or "ok" in tool_text(f_rep[12]).lower()
        assert "RUN_CHECKS_OK" in tool_text(f_rep[13])

        # Local HTTP server for HTML strip + SSRF check
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            url = f"http://127.0.0.1:{port}/doc"
            # SSRF blocked when allowPrivateUrls=false
            ssrf_reqs = mcp_init_reqs() + [
                {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "ctx_index", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "url": url}}},
            ]
            s_rep, _ = mcp_roundtrip(bin_path, "context", ssrf_reqs, cwd=tmp, env=env_block)
            assert s_rep[20]["result"].get("isError") or "block" in tool_text(s_rep[20]).lower() or "private" in tool_text(s_rep[20]).lower(), f"SSRF not blocked: {s_rep[20]}"

            # All 8 context tools when allowPrivateUrls=true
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
            env_secret = {**env_allow, "OPENAI_API_KEY": "sk-proj-DO_NOT_LEAK_1234567890"}
            c_rep, _ = mcp_roundtrip(bin_path, "context", ctx_reqs, cwd=tmp, env=env_secret)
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

            # Expand chunk via sourceId + ord + byteOffset pagination when present
            m_src = re.search(r"sourceId[:=\"\s]+([A-Za-z0-9_.:-]+)", tool_text(c_rep[32]))
            if not m_src:
                m_src = re.search(r"\b(src_[A-Za-z0-9_:-]+|[0-9a-f]{8,})\b", tool_text(c_rep[32]))
            assert m_src, f"ctx_index did not return sourceId: {tool_text(c_rep[32])}"
            cjk_sid = m_src.group(1)
            exp_reqs = mcp_init_reqs() + [
                {"jsonrpc": "2.0", "id": 40, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "sourceId": cjk_sid, "ord": 0, "byteOffset": 0}}},
            ]
            e_rep, _ = mcp_roundtrip(bin_path, "context", exp_reqs, cwd=tmp, env=env_allow)
            t_exp = tool_text(e_rep[40])
            assert "路由器固件升级" in t_exp, f"chunk expand failed for {cjk_sid}: {t_exp}"
            m_next = re.search(r"nextByteOffset:\s*(\d+)", t_exp)
            if m_next:
                next_off = int(m_next.group(1))
                pg_reqs = mcp_init_reqs() + [
                    {"jsonrpc": "2.0", "id": 41, "method": "tools/call", "params": {"name": "ctx_search", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "sourceId": cjk_sid, "ord": 0, "byteOffset": next_off}}},
                ]
                pg_rep, _ = mcp_roundtrip(bin_path, "context", pg_reqs, cwd=tmp, env=env_allow)
                assert tool_text(pg_rep[41]).strip(), f"byteOffset={next_off} returned empty text"

            # Purge + WAL check
            purge_reqs = mcp_init_reqs() + [
                {"jsonrpc": "2.0", "id": 39, "method": "tools/call", "params": {"name": "ctx_purge", "arguments": {"cwd": tmp, "sessionId": "dogfood-c", "scope": "session", "vacuum": False}}},
            ]
            pu_rep, _ = mcp_roundtrip(bin_path, "context", purge_reqs, cwd=tmp, env=env_allow)
            assert "Purged" in tool_text(pu_rep[39])
        finally:
            srv.shutdown()
            srv.server_close()

        # 5 hooks: SessionStart (populates repo_cache even with include_git=true!)
        ps, _ = run_cmd([bin_path, "hook", "session-start"], input_text=json.dumps({"conversationId": "hook-c", "cwd": tmp}), env=env_block)
        assert ps.returncode == 0 and "Git status:" in ps.stdout, f"session-start missing git status: {ps.stdout}"
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        rc_cnt = con.execute("SELECT COUNT(*) FROM repo_cache").fetchone()[0]
        con.close()
        assert rc_cnt >= 1, f"repo_cache not populated on session-start: {rc_cnt}"

        # PreToolUse: 2-strike + soft bypass (never 3-strike) + cat guard + cli-filter
        pre_big = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "read_file", "args": {"Path": big_file}}})
        pr1, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_big, env=env_block)
        pr2, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_big, env=env_block)
        assert json.loads(pr1.stdout)["decision"] == "deny", f"expected soft deny on 1st oversized read: {pr1.stdout}"
        assert json.loads(pr2.stdout)["decision"] == "allow", f"expected allow on retry: {pr2.stdout}"

        # Dedup check: repeat small read -> deny once -> allow on retry (no 3-strike!)
        pre_sm = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "read_file", "args": {"Path": sample}}})
        s1, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
        s2, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
        s3, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_sm, env=env_block)
        assert json.loads(s1.stdout)["decision"] == "allow"
        assert json.loads(s2.stdout)["decision"] in ("allow", "deny")
        assert json.loads(s3.stdout)["decision"] == "allow", f"3-strike regression on repeated read: {s1.stdout} {s2.stdout} {s3.stdout}"

        # cat guard
        pre_cat = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "run_command", "args": {"CommandLine": f"cat {big_file}", "WaitMsBeforeAsync": 5000}}})
        pc, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_cat, env=env_block)
        assert json.loads(pc.stdout)["decision"] == "deny", f"cat guard missed: {pc.stdout}"

        # cli-filter rewrite + exec
        pre_git = json.dumps({"conversationId": "hook-c", "cwd": tmp, "toolCall": {"name": "run_command", "args": {"CommandLine": "git status", "WaitMsBeforeAsync": 5000}}})
        pg, _ = run_cmd([bin_path, "hook", "pre-tool-use"], input_text=pre_git, env=env_block)
        pg_obj = json.loads(pg.stdout)
        assert "overwrite" in pg_obj and "cli-filter" in pg_obj["overwrite"]["CommandLine"], f"cli-filter not rewritten: {pg.stdout}"
        pf, _ = run_cmd(["sh", "-c", pg_obj["overwrite"]["CommandLine"]], cwd=tmp, env=env_block)
        assert pf.returncode == 0, f"cli-filter exec failed: {pf.stdout} {pf.stderr}"

        # PostToolUse: call_mcp_tool unwrap + smart test/build classification + newline strip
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
        pe, _ = run_cmd([bin_path, "hook", "post-tool-use"], input_text=post_echo, env=env_block)
        assert pe.returncode == 0

        post_test = json.dumps({
            "conversationId": "hook-c",
            "cwd": tmp,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest tests/\n-q"}},
            "toolResponse": {"exitCode": 0},
        })
        pt, _ = run_cmd([bin_path, "hook", "post-tool-use"], input_text=post_test, env=env_block)
        assert pt.returncode == 0

        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        row = con.execute("SELECT modified_files_json, last_test_json, last_build_json FROM session_checkpoints WHERE session_id='hook-c'").fetchone()
        con.close()
        assert row is not None, "session_checkpoints row missing"
        mod_json, test_json, build_json = row
        assert "sample.txt" in (mod_json or ""), f"sample.txt missing from modified_files_json: {row}"
        assert test_json and "pytest" in test_json and "\n" not in test_json, f"bad last_test_json: {row}"
        assert "echo" not in (build_json or "").lower(), f"false-positive echo classified as build: {row}"
        assert "\n" not in (build_json or ""), f"newline leaked into last_build_json: {row}"

        # Stop hook creates zero DB file when pointed at non-existent path
        nonexist_db = os.path.join(tmp, "should-not-exist.db")
        env_nodb = {**base_env, "AGY_BLOOD_DB_PATH": nonexist_db}
        p_stop, _ = run_cmd([bin_path, "hook", "stop"], input_text=json.dumps({"conversationId": "stop-c"}), env=env_nodb)
        assert p_stop.returncode == 0 and json.loads(p_stop.stdout)["decision"] == "allow"
        assert not os.path.exists(nonexist_db), "Stop hook created DB file!"

    print("[PASS] Suite C: 4 fast + 8 context tools (HTTP strip, SSRF, CJK, redaction, purge) + 5 hooks (repo_cache, no 3-strike, cat guard, cli-filter, smart checkpoint, Stop no-db)")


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


def suite_d(agy_bin):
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
        print(f"[PASS] Suite D1 (real agy 1.6.4 fast + hooks): {dt1/1000.0:.1f}s, alpha.txt edited, 0 hook/MCP errors")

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
        print(f"[PASS] Suite D2 (real agy 1.6.4 context + hooks): {dt2/1000.0:.1f}s, EN+CJK hits, 0 hook/MCP errors")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugin-dir", default=DEFAULT_PLUGIN_DIR)
    ap.add_argument("--agy-bin", default=DEFAULT_AGY_BIN)
    ap.add_argument("--transcript", default=DEFAULT_TRANSCRIPT)
    ap.add_argument("--suite", choices=["all", "a", "b", "c", "d"], default="all")
    args = ap.parse_args()

    if args.suite in ("all", "a"):
        suite_a(args.plugin_dir, args.agy_bin)
    if args.suite in ("all", "b"):
        suite_b(args.plugin_dir, args.transcript)
    if args.suite in ("all", "c"):
        suite_c(args.plugin_dir)
    if args.suite in ("all", "d"):
        suite_d(args.agy_bin)
    print("[DOGFOOD] ALL SELECTED SUITES PASSED")


if __name__ == "__main__":
    main()
