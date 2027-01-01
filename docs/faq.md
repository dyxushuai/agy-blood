# Frequently asked questions

These concise answers explain what `agy-blood` provides, where it keeps state, and where its technical limits lie.

## What makes agy-blood different from stdio MCP plugins?

One persistent single-writer Blood (`0.0.30`) daemon powered by `http.BoundServer` serves every concurrent agent session over dual-era Streamable HTTP MCP (`/mcp`, `/mcp/unified`, `/mcp/fast`, and `/mcp/context`, supporting `2025-*` sessions with `GET` SSE and `2026-07-28` stateless `POST` with SEP-2663 tasks and live `POST` SSE progress), plus `5` lifecycle hooks over `POST /rpc` and `cli-filter`. It shares `walk_lru`, `outline_lru`, `hot_chunks`, and SQLite WAL (schema `blood-2`) across dozens of sessions with automatic rehydration after restarts.

## How can batch_search over HTTP MCP be faster than ripgrep?

The daemon offloads `batch_search` to parallel workers that reuse per-worker byte buffers, scan raw bytes directly with AVX2 `fast_lit` and `fast_icase` prefilters, skip UTF-8 conversion on non-matching files, and reuse validated directory walks across queries.

## What is fast-eager tool loading?

`fast-eager` exposes the 6 highest-frequency tools (`batch_search`, `read_slices`, `apply_edits`, `run_checks`, `ctx_execute`, and `ctx_search`) directly to the model while keeping the remaining 6 management tools lazy to conserve initial prompt tokens.

## How does overflow indexing prevent losing details?

`cli_filter`, `run_checks`, and `ctx_execute` redact secrets first, return a compact summary with failure anchors, and spill full text into SQLite FTS5 plus in-memory `hot_chunks` for CJK search (schema `blood-2` dropped `chunk_trigrams` to eliminate trigram write amplification). The agent retrieves exact passages on demand with `ctx_search`.

## Does agy-blood require Node.js or custom C FFI?

No. `agy-blood` ships as a single native Blood binary with zero Node.js dependency and zero custom C FFI (the only FFI entry in `package.lock` is `pkg/diff` with `10` allowlisted callbacks). Production code has zero unwrap calls and zero unsafe blocks. State-machine invariants are checked by `everystate 0.4.13` across 8 TLA+ specifications (`EXIT=0`) and 9 negative-control mutants (`EXIT=12`), alongside 27 seeded property suites.

## Where does agy-blood store state and configuration?

Everything stays self-contained under `~/.agy-blood/`: database at `~/.agy-blood/context.db`, config at `~/.agy-blood/config.json`, and installer backups under `~/.agy-blood/backups/`. Set `AGY_BLOOD_CONFIG_PATH` or `AGY_BLOOD_DB_PATH` to override paths.

## How do I roll back safely?

Run `agy-blood uninstall --target ~/.gemini/config/plugins/agy-blood --restore-backup <backup-dir>`. Every install stages and validates the binary and all 3 JSON manifests inside `${target}.agy-install-stage` before touching the live directory.

## What is intentionally out of scope?

`agy-blood` omits a Sidecar web dashboard GUI, macOS and Windows Dynamic Island popouts, Stall Watchdog, and Memory Bank distillation to keep the daemon minimal, fast, and auditable. Opt-in KV-cache TTL keepalive is built into the daemon (`agy-blood keepalive`). See [How agy-blood compares](comparison.md) for tradeoffs.
