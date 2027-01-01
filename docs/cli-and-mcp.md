# CLI, MCP, and configuration reference

This reference lists every Streamable HTTP MCP endpoint, daemon RPC method, hook subcommand, CLI command, and environment variable implemented by `agy-blood` `0.4.10`.

## Daemon HTTP surface

`agy-blood daemon serve` listens on `127.0.0.1:47891` by default and exposes 3 HTTP endpoints:

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | none | Liveness probe returning `ok`, `version`, `uptimeSec`, `dbPath`, and `mcpSessions`. |
| `POST`, `GET`, `DELETE` | `/mcp/fast`, `/mcp/context`, `/mcp/unified` | bearer token when set | Dual-era Streamable HTTP MCP endpoints (`2025-*` sessions + `GET` SSE listen, `2026-07-28` stateless `POST`/`server/discover`, `io.modelcontextprotocol/tasks`, and live `POST` SSE progress). |
| `POST` | `/rpc` | bearer token when set | Internal JSON-RPC 2.0 control plane (`hook.dispatch`, `cli_filter.record`, `daemon.stats`, `daemon.shutdown`, `keepalive.status`, `keepalive.set`, `keepalive.warm`, `keepalive.register`). |

Non-loopback binds (`--host` outside loopback) fail closed unless `--token` / `AGY_BLOOD_DAEMON_TOKEN` is configured. Unauthenticated loopback mode rejects non-localhost `Origin` headers.

## `agy-blood_fast` MCP server (`4` tools, `/mcp/fast`)

Inline outputs soft-clamp to `8,800` UTF-8 bytes (`maxVerifyChars` soft-clamps to `7,500`).

| Tool | Required arguments | Optional arguments | Behavior |
| --- | --- | --- | --- |
| `batch_search` | `queries` | `cwd`, `maxChars` | Runs batched `text`, `regex`, `glob`, `fuzzy`, and read-only `git` queries with whole-file SIMD scanning. |
| `read_slices` | none | `cwd`, `outlines`, `slices`, `lineRanges`, `maxChars` | Returns symbol outlines (LRU-cached in daemon) or 1-based line ranges with 2 MiB and binary guards. |
| `apply_edits` | `edits` | `cwd`, `dryRun`, `verify`, `maxVerifyChars`, `bestEffort` | Applies multi-file hunks atomically with rollback on write error, whole-file `read_dedup` invalidation, and optional inline `verify`. |
| `run_checks` | `commands` | `cwd`, `concurrency`, `timeoutSec`, `outputMode`, `maxChars` | Executes shell commands concurrently and returns redacted, bounded summaries. |

## `agy-blood_context` MCP server (`8` tools, `/mcp/context`)

| Tool | Required arguments | Optional arguments | Behavior |
| --- | --- | --- | --- |
| `ctx_execute` | `intent` | `language`, `code`, `file`, `args`, `cwd`, `timeoutSec` | Runs short inline code or scratch files in a stripped env allowlist, redacts secrets, and indexes oversized output. |
| `ctx_batch` | `commands` | `cwd`, `queries` | Runs ordered shell commands (`[str]`), indexes combined redacted output, and returns a preview or query hits. |
| `ctx_index` | one of `content`, `path`, `url` | `cwd`, `glob`, `maxFiles`, `label`, `sessionId`, `kind` | Indexes text, local files, directories, HTTP/HTTPS URLs (SSRF-blocked, pure-Blood HTML stripping), or compaction-surviving pins (`kind: "pin"`), and invalidates `hot_chunks`. |
| `ctx_search` | `queries` or `sourceId` | `cwd`, `ord`, `byteOffset`, `contextChunks`, `scope`, `limit`, `offset`, `sessionId` | Searches FTS5 Porter + pure-Blood Okapi BM25 + in-memory `hot_chunks` + scoped `chunk_bodies` CJK RRF fallback and transcript recall steps, or expands chunks/steps with `nextByteOffset`. |
| `ctx_resume` | none | `cwd`, `sessionId`, `seq` | Restores session checkpoint state, active pins, and indexed FTS5 handles after compaction, or expands a transcript step when `seq` is set. |
| `ctx_stats` | none | `cwd`, `sessionId`, `reset` | Reports source, chunk, event, byte-saving counters, and the exact 4-bucket prompt-cache ledger; `reset: true` purges session rows. |
| `ctx_doctor` | none | `cwd` | Reports version, native Blood status, DB stats, config status, and compact safety audit summary. |
| `ctx_purge` | none | `scope`, `sessionId`, `worktree`, `olderThanDays`, `vacuum` | Deletes matching rows (`session`, `worktree`, or `stale`), optionally runs `VACUUM`, and triggers passive WAL checkpointing. |

## CLI subcommands

Global flags supported across subcommands: `--host H`, `--port P`, `--url http://H:P`, `--token T`, `--json`, `-h|--help`. Unknown flags exit with code `2`.

| Command | Flags | Purpose |
| --- | --- | --- |
| `agy-blood daemon <serve\|start\|stop\|restart\|status>` | global flags | Runs or manages the single-process C/S daemon (`start` uses `setsid` when available, fallback `nohup`; `stop` is idempotent). |
| `agy-blood keepalive <status\|enable\|disable\|warm\|register> [conv-id]` | global flags | Inspects, toggles, manually warms, or registers loopback LS credentials for opt-in KV-cache TTL keepalive via `/rpc`. |
| `agy-blood hook <event>` | `session-start`, `pre-tool-use`, `post-tool-use`, `pre-invocation`, `stop` | Reads hook JSON on stdin and forwards to daemon `POST /rpc` `hook.dispatch` (fails open if daemon is offline). |
| `agy-blood cli-filter` | `--rule`, `--b64`, `--orig-b64`, `--session` | Filters matching command output to bounded summaries and records overflow via `/rpc` `cli_filter.record`. |
| `agy-blood audit cache [path]` | optional `transcript.jsonl` path | Computes Antigravity `1.6.4` KV-cache metrics and exact 4-bucket cache ledger (`new_content`, `comp_repay`, `ttl_repay`, closure delta). |
| `agy-blood audit safety` | none | Scans trailing `256 KiB` of up to 6 newest `cli-*.log` files under `~/.gemini/antigravity-cli/log/`. |
| `agy-blood handoff [conv-id] [--full]` | optional conversation ID, `--full` | Renders deterministic Markdown session handoff with active pins, compaction epochs, and exact 4-bucket cache ledger (auto-discovers newest transcript when `conv-id` is omitted). |
| `agy-blood install` | `--target`, `--tool-loading`, `--replace`, `--backup-dir`, `--repo-root` | Stages and validates binary plus 3 JSON manifests (Streamable HTTP `mcp_config.json`) before replacing an existing plugin. |
| `agy-blood doctor` | `--target` | Verifies binary, manifests, live daemon health, SQLite `PRAGMA integrity_check`, and `-wal` size. |
| `agy-blood uninstall` | `--target`, `--restore-backup` | Restores a saved backup or removes an `agy-blood` install (refuses non-`agy-blood` directories). |

## Configuration and environment variables

When `AGY_BLOOD_CONFIG_PATH` is unset, `agy-blood` reads `~/.agy-blood/config.json`. Environment variables override JSON file values.

| Variable | Effect |
| --- | --- |
| `AGY_BLOOD_CONFIG_PATH` | Explicit JSON config file path. |
| `AGY_BLOOD_DB_PATH` | Override SQLite database path (default `~/.agy-blood/context.db`). |
| `AGY_BLOOD_DEFAULT_CWD` | Default workspace directory when `cwd` is omitted. |
| `AGY_BLOOD_DAEMON_HOST` | Daemon bind/connect host (default `127.0.0.1`). |
| `AGY_BLOOD_DAEMON_PORT` | Daemon bind/connect port (default `47891`). |
| `AGY_BLOOD_DAEMON_URL` | Override daemon base URL (`http://host:port`). |
| `AGY_BLOOD_DAEMON_TOKEN` | Bearer token required for non-loopback binds and optional for loopback auth. |
| `AGY_BLOOD_KEEPALIVE_ENABLED` | Enable opt-in KV-cache TTL keepalive globally (default `false`). |
| `AGY_BLOOD_KEEPALIVE_TTL_SEC` | Override provider cache TTL seconds (default `300`). |
| `AGY_BLOOD_KEEPALIVE_TRIGGER_LEAD_SEC` | Seconds before TTL expiry to trigger ping (default `45`). |
| `AGY_BLOOD_KEEPALIVE_MIN_TOKENS` | Minimum context tokens required before auto-keepalive fires (default `60000`). |
| `AGY_BLOOD_KEEPALIVE_MAX_PINGS` | Maximum consecutive auto-keepalive pings per idle stretch (default `1`). |
| `AGY_BLOOD_READ_HOOK` | Enable or disable `PreToolUse` read guards. |
| `AGY_BLOOD_READ_GUARD_MODE` | Set read guard mode (`soft`, `strict`, or `off`). |
| `AGY_BLOOD_READ_DEDUP` | Enable or disable repeated-read deduplication. |
| `AGY_BLOOD_DIFF_READ` | Enable or disable diff-based re-read responses. |
| `AGY_BLOOD_CLI_FILTER` | Enable or disable `cli-filter` rewriting. |
| `AGY_BLOOD_NO_CLI_FILTER` / `AGY_BLOOD_DISABLE_CLI_FILTER` | Disable `cli-filter` rewriting when true. |
| `AGY_BLOOD_SECRET_REDACTION` | Enable or disable secret redaction before output and indexing. |
| `AGY_BLOOD_SENSITIVE_FILE_GUARD` | Set sensitive file guard mode. |
| `AGY_BLOOD_ALLOW_PRIVATE_URLS` | Allow loopback and private-network URLs in `ctx_index` when true (default `false`). |
| `AGY_BLOOD_MAX_READ_BYTES` | Override max unguarded read size (minimum `1024`). |
| `AGY_BLOOD_EXEC_TIMEOUT_MS` | Override `ctx_execute` timeout in milliseconds (minimum `1000`). |
| `AGY_BLOOD_OUTPUT_STEERING_LEVEL` | Opt-in head-stable `SessionStart` output-steering directive level (`0..4`, default `0`). |
| `AGY_BLOOD_RECALL_TRANSCRIPT` | Enable or disable transcript step recall indexing. |
| `AGY_BLOOD_NUDGE_GROWTH_TOKENS` | Token growth bucket for zero-model-token `metadata.user_markdown` cache alerts in `PreInvocation`. |
| `AGY_BLOOD_POST_COMPACT_AUTO_INJECT` | Enable or disable post-compact pin/file anchor injection in `PreInvocation`. |
| `AGY_BLOOD_TOOL_LOADING` | Switch MCP tool manifest mode (`fast-eager` or `lazy`). |
| `AGY_BLOOD_HOOK_PROTOCOL` | Force `claude-code` hook bridge output format. |
| `ANTIGRAVITY_WORKSPACE_ROOT`, `ANTIGRAVITY_ROOT_CONVERSATION_ID`, `ANTIGRAVITY_PARENT_CONVERSATION_ID`, `ANTIGRAVITY_CONVERSATION_ID`, `ANTIGRAVITY_SUBAGENT`, `ANTIGRAVITY_SWARM_WORKER` | Host session, workspace, and subagent context inputs. |
