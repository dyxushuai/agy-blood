# CLI, MCP, and configuration reference

This reference lists every MCP tool, hook subcommand, CLI command, and environment variable implemented by `agy-blood` `0.2.0`.

## `agy-blood_fast` MCP server (`4` tools)

Launch directly with `agy-blood mcp fast`. Inline outputs soft-clamp to `8,800` UTF-8 bytes (`maxVerifyChars` soft-clamps to `7,500`).

| Tool | Required arguments | Optional arguments | Behavior |
| --- | --- | --- | --- |
| `batch_search` | `queries` | `cwd`, `maxChars` | Runs batched `text`, `regex`, `glob`, `fuzzy`, and read-only `git` queries with whole-file SIMD scanning. |
| `read_slices` | none | `cwd`, `outlines`, `slices`, `lineRanges`, `maxChars` | Returns symbol outlines or 1-based line ranges with 2 MiB and binary guards. |
| `apply_edits` | `edits` | `cwd`, `dryRun`, `verify`, `maxVerifyChars`, `bestEffort` | Applies multi-file hunks atomically with rollback on write error and optional inline `verify`. |
| `run_checks` | `commands` | `cwd`, `concurrency`, `timeoutSec`, `outputMode`, `maxChars` | Executes shell commands concurrently and returns redacted, bounded summaries. |

## `agy-blood_context` MCP server (`8` tools)

Launch directly with `agy-blood mcp context` (or `agy-blood mcp unified` to expose all 12 tools from one stdio server).

| Tool | Required arguments | Optional arguments | Behavior |
| --- | --- | --- | --- |
| `ctx_execute` | `intent` | `language`, `code`, `file`, `args`, `cwd`, `timeoutSec` | Runs short inline code or scratch files in a stripped env allowlist, redacts secrets, and indexes oversized output. |
| `ctx_batch` | `commands` | `cwd`, `queries` | Runs ordered shell commands (`[str]`), indexes combined redacted output, and returns a preview or query hits. |
| `ctx_index` | one of `content`, `path`, `url` | `cwd`, `glob`, `maxFiles`, `label`, `sessionId` | Indexes text, local files, directories, or HTTP/HTTPS URLs with SSRF blocking and pure-Blood HTML stripping. |
| `ctx_search` | `queries` or `sourceId` | `cwd`, `ord`, `byteOffset`, `contextChunks`, `scope`, `limit`, `offset`, `sessionId` | Searches FTS5 Porter + pure-Blood Okapi BM25 + batched trigrams + 2-char CJK RRF, or expands chunks with `nextByteOffset`. |
| `ctx_resume` | none | `cwd`, `sessionId` | Restores session checkpoint state and indexed FTS5 handles after compaction. |
| `ctx_stats` | none | `cwd`, `sessionId`, `reset` | Reports source, chunk, event, and byte-saving counters; `reset: true` purges session rows. |
| `ctx_doctor` | none | `cwd` | Reports version, native Blood status, DB stats, config status, and compact safety audit summary. |
| `ctx_purge` | none | `scope`, `sessionId`, `worktree`, `olderThanDays`, `vacuum` | Deletes matching rows (`session`, `worktree`, or `stale`), optionally runs `VACUUM`, and triggers passive WAL checkpointing. |

## CLI subcommands

| Command | Flags | Purpose |
| --- | --- | --- |
| `agy-blood mcp <fast\|context\|unified>` | none | Starts the stdio MCP server in the selected mode. |
| `agy-blood hook <event>` | `session-start`, `pre-tool-use`, `post-tool-use`, `pre-invocation`, `stop` | Reads hook JSON on stdin and emits Antigravity or Claude Bridge JSON on stdout. |
| `agy-blood cli-filter` | `--rule`, `--b64`, `--orig-b64`, `--session` | Filters matching command output to bounded summaries and indexes overflow. |
| `agy-blood audit cache [path]` | optional `transcript.jsonl` path | Computes Antigravity `1.6.4` KV-cache metrics (auto-discovers latest transcript if omitted). |
| `agy-blood audit safety` | none | Scans trailing `256 KiB` of up to 6 newest `cli-*.log` files under `~/.gemini/antigravity-cli/log/`. |
| `agy-blood install` | `--target`, `--tool-loading`, `--replace`, `--backup-dir`, `--repo-root` | Stages and validates binary plus 3 JSON manifests before replacing an existing plugin. |
| `agy-blood doctor` | `--target` | Verifies binary, manifests, SQLite `PRAGMA integrity_check`, and `-wal` size. |
| `agy-blood uninstall` | `--target`, `--restore-backup` | Restores a saved backup or removes an `agy-blood` install (refuses non-`agy-blood` directories). |

## Configuration and environment variables

When `AGY_BLOOD_CONFIG_PATH` is unset, `agy-blood` reads `~/.agy-blood/config.json`. Environment variables override JSON file values. `0.2.0` drops legacy `AGY_DART_*` aliases and `~/.agy-dart/config.json` fallback.

| Variable | Effect |
| --- | --- |
| `AGY_BLOOD_CONFIG_PATH` | Explicit JSON config file path. |
| `AGY_BLOOD_DB_PATH` | Override SQLite database path (default `~/.agy-blood/context.db`). |
| `AGY_BLOOD_DEFAULT_CWD` | Default workspace directory when `cwd` is omitted. |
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
| `AGY_BLOOD_POST_COMPACT_AUTO_INJECT` | Enable or disable post-compact anchor injection in `PreInvocation`. |
| `AGY_BLOOD_TOOL_LOADING` | Switch MCP tool manifest mode (`fast-eager` or `lazy`). |
| `AGY_BLOOD_HOOK_PROTOCOL` | Force `claude-code` hook bridge output format. |
| `ANTIGRAVITY_WORKSPACE_ROOT`, `ANTIGRAVITY_ROOT_CONVERSATION_ID`, `ANTIGRAVITY_PARENT_CONVERSATION_ID`, `ANTIGRAVITY_CONVERSATION_ID`, `ANTIGRAVITY_SUBAGENT`, `ANTIGRAVITY_SWARM_WORKER` | Host session, workspace, and subagent context inputs. |
