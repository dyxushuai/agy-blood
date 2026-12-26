#!/usr/bin/env python3
"""Continuous local runtime health monitor for agy-blood across all clients."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tomllib

DEFAULT_PLUGIN_DIR = os.path.expanduser("~/.gemini/config/plugins/agy-blood")
DEFAULT_DB_PATH = os.path.expanduser("~/.agy-blood/context.db")
DEFAULT_LOG_DIR = os.path.expanduser("~/.gemini/antigravity-cli/log")
DEFAULT_HEALTH_LOG = os.path.expanduser("~/.agy-blood/dogfood-health.jsonl")

LOG_TS_RE = re.compile(r"^[IWEF](\d{2})(\d{2}) (\d{2}):(\d{2}):(\d{2})\.(\d+)")
NODE_MARKERS = ("mcp-server.mjs", "context/server.js")
WARN_TERMS = ("error", "warn", "fail", "panic", "timeout", "disconnect", "closed")
TABLES = (
    "sources",
    "chunks",
    "events",
    "file_reads",
    "file_snapshots",
    "repo_cache",
    "ghost_interceptions",
    "session_checkpoints",
    "outline_cache",
    "meta",
)


def _check_doctor(bin_path: str, plugin_dir: str) -> tuple[bool, str, str]:
    if not (os.path.isfile(bin_path) and os.access(bin_path, os.X_OK)):
        return False, f"missing binary: {bin_path}", ""
    p = subprocess.run(
        [bin_path, "doctor", "--target", plugin_dir],
        text=True,
        capture_output=True,
        timeout=15,
    )
    ok = p.returncode == 0 and "manifests: ok" in p.stdout and "): ok (" in p.stdout
    return ok, "" if ok else f"doctor rc={p.returncode}: {p.stdout.strip()} {p.stderr.strip()}", p.stdout


def _check_db(db_path: pathlib.Path, max_wal_kib: int) -> tuple[bool, list[str], dict]:
    failures: list[str] = []
    info: dict = {"exists": db_path.exists(), "wal_kib": 0, "db_kib": 0, "counts": {}, "cli_filter_saved_bytes": 0}
    if not db_path.exists():
        return True, failures, info

    wal_path = pathlib.Path(f"{db_path}-wal")
    info["db_kib"] = db_path.stat().st_size // 1024
    info["wal_kib"] = (wal_path.stat().st_size // 1024) if wal_path.exists() else 0
    if info["wal_kib"] > max_wal_kib:
        failures.append(f"wal size {info['wal_kib']}KiB exceeds limit {max_wal_kib}KiB")

    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        try:
            ic = con.execute("PRAGMA integrity_check").fetchall()
            info["integrity_check"] = ic[0][0] if ic else "unknown"
            if info["integrity_check"] != "ok":
                failures.append(f"integrity_check={info['integrity_check']}")
            for tbl in TABLES:
                try:
                    info["counts"][tbl] = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                except sqlite3.Error:
                    info["counts"][tbl] = None
            row = con.execute(
                "SELECT COALESCE(SUM(MAX(0, sandbox_bytes - returned_bytes)), 0) "
                "FROM events WHERE kind='cli_filter'"
            ).fetchone()
            info["cli_filter_saved_bytes"] = int(row[0] or 0) if row else 0
        finally:
            con.close()
    except sqlite3.Error as exc:
        failures.append(f"sqlite read error: {exc}")
    return len(failures) == 0, failures, info


def _audit_clients(plugin_dir: str) -> tuple[bool, list[str], dict[str, str]]:
    home = pathlib.Path.home()
    checks = {
        "antigravity": pathlib.Path(plugin_dir) / "mcp_config.json",
        "claude": home / ".claude.json",
        "codex": home / ".codex" / "config.toml",
        "pi": home / ".pi" / "agent" / "mcp.json",
    }
    failures: list[str] = []
    states: dict[str, str] = {}
    for name, path in checks.items():
        if not path.exists():
            states[name] = "absent"
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".toml":
                data = tomllib.loads(text)
                servers = data.get("mcp_servers", {})
            else:
                data = json.loads(text)
                servers = data.get("mcpServers", {})
        except (OSError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
            states[name] = "parse_error"
            failures.append(f"client {name} ({path}) parse error: {exc}")
            continue

        stale: list[str] = []
        blood: list[str] = []
        for sname, cfg in servers.items():
            if not isinstance(cfg, dict):
                continue
            blob = json.dumps(cfg)
            if any(m in blob for m in NODE_MARKERS) or "agy-dart" in sname or "agy_dart" in sname:
                stale.append(sname)
            elif "agy-blood" in blob:
                blood.append(sname)
        if stale:
            states[name] = f"stale_legacy({','.join(stale)})"
            failures.append(f"client {name} still has legacy agy-dart entry: {stale}")
        elif blood:
            states[name] = f"agy-blood({len(blood)})"
        else:
            states[name] = "unconfigured"
    return len(failures) == 0, failures, states


def _run_audit(bin_path: str, kind: str) -> tuple[str, str]:
    p = subprocess.run([bin_path, "audit", kind], text=True, capture_output=True, timeout=15)
    if p.returncode != 0:
        return "error", f"audit {kind} rc={p.returncode}: {p.stderr.strip()}"
    return "ok", p.stdout


def _parse_log_line_ts(line: str, year: int) -> float | None:
    m = LOG_TS_RE.match(line)
    if not m:
        return None
    month, day, hour, minute, second, frac = m.groups()
    try:
        parsed = dt.datetime(
            year,
            int(month),
            int(day),
            int(hour),
            int(minute),
            int(second),
            int((frac + "000000")[:6]),
        )
    except ValueError:
        return None
    return parsed.timestamp()


def _scan_recent_cli_logs(log_dir: pathlib.Path, bin_mtime: float) -> tuple[bool, list[str]]:
    if not log_dir.is_dir():
        return True, []
    logs = sorted(log_dir.glob("cli-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:4]
    now_year = dt.datetime.now().year
    warnings: list[str] = []
    for log_path in logs:
        try:
            with log_path.open("rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 524288))
                tail = f.read().decode("utf-8", errors="replace")
        except OSError:
            continue
        for line in tail.splitlines():
            low = line.lower()
            if ("agy-dart" not in low and "agy-blood" not in low) or not any(t in low for t in WARN_TERMS):
                continue
            ts = _parse_log_line_ts(line, now_year)
            if ts is not None and ts <= bin_mtime:
                continue
            warnings.append(f"{log_path.name}: {line[:180]}")
    return len(warnings) == 0, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Check live agy-blood health across DB, logs, and clients.")
    ap.add_argument("--plugin-dir", default=DEFAULT_PLUGIN_DIR)
    ap.add_argument("--db-path", default=DEFAULT_DB_PATH)
    ap.add_argument("--log-dir", default=DEFAULT_LOG_DIR)
    ap.add_argument("--max-wal-kib", type=int, default=16384)
    ap.add_argument("--health-log", default=DEFAULT_HEALTH_LOG)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    bin_path = os.path.join(args.plugin_dir, "bin", "agy-blood")
    failures: list[str] = []

    doc_ok, doc_err, _ = _check_doctor(bin_path, args.plugin_dir)
    if not doc_ok:
        failures.append(doc_err)

    db_ok, db_errs, db_info = _check_db(pathlib.Path(args.db_path), args.max_wal_kib)
    failures.extend(db_errs)

    clients_ok, client_errs, client_states = _audit_clients(args.plugin_dir)
    failures.extend(client_errs)

    safety_status = "unknown"
    safety_hits = {}
    cache_summary = {}
    if os.path.isfile(bin_path) and os.access(bin_path, os.X_OK):
        s_state, s_out = _run_audit(bin_path, "safety")
        if s_state == "ok":
            m_st = re.search(r"Status:\s*(\w+)", s_out)
            safety_status = m_st.group(1) if m_st else "unknown"
            for key, pat in (("precheck", r"Precheck hits:\s*(\d+)"), ("escalation", r"Escalation hits:\s*(\d+)"), ("sticky", r"Sticky hits:\s*(\d+)")):
                mk = re.search(pat, s_out)
                safety_hits[key] = int(mk.group(1)) if mk else 0
            if safety_status == "alert":
                failures.append(f"safety audit status=alert ({safety_hits})")
        else:
            failures.append(s_out)

        c_state, c_out = _run_audit(bin_path, "cache")
        if c_state == "ok":
            for key, pat in (("hit_rate_pct", r"hit rate:\s*(\d+)%"), ("last_context", r"Last context:\s*(\d+)"), ("compactions", r"Compactions:\s*(\d+)")):
                mk = re.search(pat, c_out)
                if mk:
                    cache_summary[key] = int(mk.group(1))

    bin_mtime = os.path.getmtime(bin_path) if os.path.isfile(bin_path) else 0.0
    logs_ok, log_warnings = _scan_recent_cli_logs(pathlib.Path(args.log_dir), bin_mtime)
    if not logs_ok:
        failures.append(f"{len(log_warnings)} new agy-dart/agy-blood CLI log warning(s) since binary install")

    report = {
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "ok": len(failures) == 0,
        "doctor_ok": doc_ok,
        "db": db_info,
        "clients": client_states,
        "safety": {"status": safety_status, "hits": safety_hits},
        "cache": cache_summary,
        "new_cli_warnings": log_warnings[:10],
        "failures": failures,
    }

    if args.record:
        hl_path = pathlib.Path(args.health_log)
        hl_path.parent.mkdir(parents=True, exist_ok=True)
        with hl_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        badge = "OK" if report["ok"] else "FAIL"
        print(
            f"[dogfood-watch] {badge} | db={db_info.get('integrity_check', 'none')} "
            f"({db_info['db_kib']}KiB, wal={db_info['wal_kib']}KiB, "
            f"sources={db_info['counts'].get('sources', 0)}, "
            f"repo_cache={db_info['counts'].get('repo_cache', 0)}, "
            f"cli_saved={db_info['cli_filter_saved_bytes']}B) | "
            f"safety={safety_status} | "
            f"cache_hit={cache_summary.get('hit_rate_pct', '?')}% | "
            f"clients={client_states}"
        )
        for fail in failures:
            print(f"  - {fail}", file=sys.stderr)
        for w in log_warnings[:5]:
            print(f"  ! {w}", file=sys.stderr)

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
