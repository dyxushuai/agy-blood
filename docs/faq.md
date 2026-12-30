# Frequently asked questions

These concise answers explain what `agy-blood` provides, where it keeps state, and where its technical limits lie.

## What is agy-blood?

`agy-blood` is a self-contained native Blood (`0.0.27`) C/S MCP daemon, lifecycle-hook runtime, and audit CLI for Google Antigravity, Claude Code, Codex CLI, and Pi. It compiles to one multicall binary providing `12` Streamable HTTP MCP tools (`4` fast on `/mcp/fast` and `8` context on `/mcp/context`), `5` lifecycle hooks forwarded via `POST /rpc` plus `cli-filter`, shared LRU and `hot_chunks` caches, opt-in KV-cache TTL keepalive, SQLite WAL storage (schema `blood-2`) with FTS5 and CJK substring search, and Antigravity `1.6.4` cache and safety audits.

## Does agy-blood require Node.js or custom C FFI?

No. The compiled binary runs with zero Node.js runtime dependency and zero custom C FFI. The only FFI entry in `package.lock` is `pkg/diff` with `10` explicit allowlisted callbacks.

## Where does agy-blood store state and configuration?

Everything stays self-contained under `~/.agy-blood/`: database at `~/.agy-blood/context.db`, config at `~/.agy-blood/config.json`, and installer backups under `~/.agy-blood/backups/`. Set `AGY_BLOOD_CONFIG_PATH` or `AGY_BLOOD_DB_PATH` to override paths.

## How do I roll back safely if something breaks?

Run `./target/agy-blood uninstall --target ~/.gemini/config/plugins/agy-blood --restore-backup <backup-dir>`. The installer stages and validates the binary and all 3 JSON manifests inside `${target}.agy-install-stage` before moving the existing plugin into `--backup-dir`.

## Why does agy-blood run as a persistent C/S daemon?

Starting in `0.3.0`, a single-writer daemon owns the SQLite WAL store, global outline and repo LRU caches, in-memory `hot_chunks` cache, real-time transcript/safety tailing, and opt-in KV-cache TTL keepalive. Hooks forward through `POST /rpc` without per-call DB open/close churn, while MCP clients connect over Streamable HTTP (`/mcp/fast` and `/mcp/context`).

## Why is ctx_index slower than C SQLite on 89 KiB documents?

The historical `8f0c8b3` benchmark measured an earlier schema that maintained `chunk_trigrams` in pure Blood using 16-row batched prepared statements (`11.88 ms` vs `6.22 ms` in C `node:sqlite`). Schema `blood-2` dropped `chunk_trigrams` in favor of the in-memory `hot_chunks` cache plus a scoped `chunk_bodies` fallback scan to eliminate SQLite trigram write amplification.

## What did formal verification and property testing catch?

`everystate 0.4.13` checks 7 TLA+ specifications (`EXIT=0`) and 8 negative-control mutants (`EXIT=12`). Modeling uncovered and fixed 4 real defects: a 3-strike read-guard lockout when `bypass_armed` fell through, concurrent `PreInvocation` double-anchor races (fixed via transactional `Store.cas_meta`), cross-session same-ms `source_id` collisions, and non-staged plugin replacement crashes. Twenty-six seeded property suites (`64` seeds each, `1,664` cases) guard those invariants continuously.

## What is intentionally out of scope for agy-blood?

`agy-blood` does not include a Sidecar web dashboard GUI, macOS and Windows Dynamic Island popouts, Stall Watchdog, or Memory Bank distillation. Opt-in KV-cache TTL keepalive is built into the daemon (`agy-blood keepalive`). See [How agy-blood compares](comparison.md) for tradeoffs.
