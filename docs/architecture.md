# agy-blood Architecture

## Acyclic 3-package DAG (`v0.3.0` pure C/S)

```text
app (agy-blood CLI, sole production `provide { std.sys.Host, ... }`, daemon/keepalive/install/doctor)
 +-- daemon.blood          (daemon serve|start|stop|restart|status, keepalive CLI, non-loopback auth guard)
 +-- install.blood         (staged Streamable HTTP plugin install/doctor/uninstall)
 +-- main.blood            (strict CLI parser, hook/audit/cli-filter dispatch)
 +-- agy.rt (zero `provide {`, bsqlite, walk, git, regex, fuzzy, diff, http, mcp, jsonrpc)
 |    +-- daemon_state.blood (single-writer DaemonState, outline/repo LRU, hot_chunks, keepalive state)
 |    +-- daemon_http.blood  (3-endpoint HTTP/1.1 poll loop: /health, /mcp/*, /rpc JSON-RPC 2.0)
 |    +-- keepalive_rt.blood (incremental transcript/safety tailing, loopback probe, daemon_tick)
 |    +-- store.blood        (WAL SQLite schema blood-2, FTS5 + BM25 + scoped CJK fallback, cas_meta)
 |    +-- fast_search.blood  (containment, whole-file SIMD batch_search, read_slices, snapshots)
 |    +-- fast_edit.blood    (atomic apply_edits + rollback + verify, concurrent run_checks)
 |    +-- context.blood      (8 ctx_* tools + cache/safety audits)
 |    +-- hooks.blood        (5 lifecycle hooks directly on DaemonState + /rpc cli-filter recorder)
 |    +-- mcp_host.blood     (MCP tool schemas and request handlers for fast/context)
 +-- agy.core (caps: [], pure domain logic, regex, fuzzy, diff [allow_ffi: true, 10 allow_callbacks])
      +-- util.blood         (budgets, UTF-8 truncation, glob/ignore, unified_diff, json crush, html strip)
      +-- security.blood     (hint-guarded secret redaction, IpAddr SSRF checks, shell/CLI filters)
      +-- config.blood       (Config JSON/env parser incl. daemon & keepalive fields + outline extractor)
      +-- proto.blood        (Antigravity/Claude hook codecs, tail-preserving anchors, KV-cache metrics)
      +-- keepalive.blood    (model cache profiles, keepalive guard FSM, transcript/doom-loop/safety deltas)
```

No custom C FFI exists in `agy-blood`. `mcp.stdio` has been removed in `0.3.0`.

## Key design decisions

1. **Single-writer pure C/S Daemon**: `daemon_http.blood` runs a single-threaded poll loop (`serve_daemon_loop`) owning `mut st: DaemonState`. There is zero per-hook `Store.open`/`close` churn, no `Shared<Mutex<...>>`, and no transitive FFI `http.App` layer wiring. Three HTTP endpoints cover the entire daemon surface: `GET /health` (unauthenticated liveness), `POST|DELETE /mcp/fast` and `/mcp/context` (Streamable HTTP MCP), and `POST /rpc` (internal JSON-RPC 2.0 control plane with 8 methods).
2. **Global in-memory caches and `hot_chunks` search**: `DaemonState` owns shared outline LRU, repo snapshot caches, cross-session `read_dedup` invalidation (whole-file reads only), and an in-memory `hot_chunks` cache (up to 2,048 chunks) for instant substring/CJK search without SQLite trigram write amplification.
3. **Pure-Blood BM25, scoped fallback scan, and WAL hygiene**: `pkg/bsqlite` FTS5 supports `porter unicode61 remove_diacritics 2` with external-content triggers. `store.blood` uses `open_db_retry`, enables `PRAGMA wal_autocheckpoint = 200` on file-backed stores, runs passive `PRAGMA wal_checkpoint(PASSIVE)` on `purge` and daily TTL maintenance, and falls back to a scoped `chunk_bodies` scan (`LIMIT 2048`) with BM25+RRF for CJK/substring queries.
4. **Real-time telemetry and opt-in KV-cache TTL keepalive**: `keepalive_rt.blood` incrementally tails `transcript.jsonl` and `cli-*.log` tails on byte offsets (`analyze_transcript_delta` uses structured JSON metadata fields for doom-loop detection to avoid false positives from file contents). Opt-in keepalive (`keepalive.blood`) enforces model ROI thresholds, idle anchors, cooldowns, max pings, subagent/active-run/archived guards, and loopback-only Antigravity `ConversationService/GetConversation` probing.
5. **Formal state-machine invariants (`everystate 0.4.13`)**:
   - `7` TLA+ specs (`EXIT=0`): `AtomicEdits`, `DaemonAsyncWorker`, `HotCacheCoherence`, `InstallLifecycle`, `KeepaliveStateMachine`, `ReadGuardStateMachine`, and `StoreIndexPurge`, paired with `8` negative-control mutants (`EXIT=12`).
   - `ReadGuardStateMachine.tla` (`EXIT=0`): `read_dedup` with `bypass_armed == true` consumes bypass and immediately returns `allow`. Concurrent `PreInvocation` anchor and `cache_watch` delivery use `Store.cas_meta` inside `transaction_immediate`.
   - `StoreIndexPurge.tla` (`EXIT=0`): session-hashed `source_id` prevents cross-session PK collision, and worktree purge removes `chunk_bodies` and `sources` consistently.
   - `InstallLifecycle.tla` (`EXIT=0`): `cmd_install` stages and validates all 3 JSON manifests in `${target}.agy-install-stage` before moving `target -> backup_dir`.
   - `AtomicEdits.tla` (`EXIT=0`): all-or-nothing rollback on write errors; `AtomicEditsCrash.tla` documents the POSIX multi-file hard-crash torn-write boundary.
6. **Seeded property tests, static gates, and dogfood**: `26` seeded property suites (`blood test -k 'seeded' --seeds 0:64` = `1,664` cases), `scripts/check-gates.sh` (`<= 720` lines per non-test file, zero `.unwrap(`, zero `std.Unsafe`, `provide {` restricted to `app/` and `*_tests.blood`, `agy/core` `caps: []`), `scripts/stress-test.py` (8x5 concurrent hooks `/rpc` + Streamable HTTP MCP), and `scripts/dogfood-e2e.py` (including headless `agy` sessions).

See [README](../README.md), [CLI and MCP reference](cli-and-mcp.md), [Comparison](comparison.md), and [llms.txt](../llms.txt).
