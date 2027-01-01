---
name: agy-blood
description: Batch code work, filter logs, search indexed docs and diagnose context or cache usage.
---

# agy-blood

## Search, read, edit and verify

In Antigravity, pass `cwd` + `toolSummary` on exposed `mcp_agy-blood_fast_*` tools (`fast-eager`), or `ServerName: "agy-blood_fast"` + `cwd` via `call_mcp_tool` (`lazy`; switch via `agy-blood install --replace --tool-loading lazy` and restart).

| Tool | Common arguments |
| --- | --- |
| `batch_search` | `queries: [{type, pattern, ...}]` (`text`/`regex`/`glob`/`fuzzy`/read-only `git`); options: `outputMode` (`content`/`files_with_matches`/`count`), `multiline`, `fileType`, `sortBy: "mtime"`, `path`, `glob`, `maxResults`, `contextLines`. |
| `read_slices` | `outlines` (10-20 files/batch: symbols/patch hunks); 1-based `slices: [{path, ranges: [[s, e]]}]` or `lineRanges: ["file:s-e"]`. |
| `apply_edits` | `edits: [{path, hunks: [{target, replacement}]}]` or `create`; `dryRun` (preview), `verify` (post-write check), `bestEffort` (only if partial commits OK). |
| `run_checks` | `commands: [{name, command, cwd?, timeoutSec?}]`; `>60s`/async (`WaitMsBeforeAsync <= 2000`, `IsDaemon: true`) -> native `run_command` + `manage_task`. |

`agy-blood_fast` inline cap is `<=8.8 KB` UTF-8: oversized `maxChars` (`<=8800`) and `apply_edits.maxVerifyChars` (`<=7500`) soft-clamp instead of rejecting.

Read guard: 45 KiB source, 128 KiB patches, 16 KB noisy/minified (soft mode: 1 retry; prefer ranged reads).

## Filter large output

`agy-blood_context` `ctx_execute`: pass `intent` first; inline `code` (`<=5` lines/~400 chars) supports `javascript`/`nodejs`, `python`, `shell`, `powershell` (when `pwsh` is installed). Pass longer scripts via `file` + `args` from `<Artifact Directory Path>/scratch/...` (or OS temp). Foreground commands filter to `<=8.8 KB` inline (exit code + redacted summary; oversized output indexed for `ctx_search`).

## Indexed retrieval and recovery

Index docs/dirs/URLs via `ctx_index({path|url|content, glob?, maxFiles?, label, kind?})` (`kind: "pin"` saves compaction-surviving pins); query via `ctx_search({queries, sourceId, scope, limit, offset})` (FTS5 + Okapi BM25 + `hot_chunks` + 2-char CJK RRF + transcript recall); expand full/adjacent chunks via `ctx_search({sourceId, ord, contextChunks, byteOffset})`. Batch commands: `ctx_batch({commands, queries})`. After compaction use the anchor (includes active pins) first. Call `ctx_resume` only for missing checkpoint data, search handles (`seq`), or transcript step expansion (`step`, `window?`; pass `sessionId` on shared hosts).

## Diagnostics & Config

- Health check: `~/.gemini/config/plugins/agy-blood/bin/agy-blood doctor` (verifies binary, all 3 manifests, live daemon health, DB `integrity_check`, and WAL size).
- Daemon control: `agy-blood daemon status|restart|stop|start` (manages the single-process Streamable HTTP MCP + `/rpc` daemon on `127.0.0.1:47891`).
- Keepalive control: `agy-blood keepalive status|enable|disable|warm|register [conv-id]` (opt-in KV-cache TTL keepalive).
- KV-cache, handoff & safety audits: `agy-blood audit cache [transcript.jsonl]` (exact 4-bucket cache ledger), `agy-blood handoff [conv-id] [--full]` (deterministic Markdown handoff with pins, epochs, and ledger), and `agy-blood audit safety` (auto-discovers recent `~/.gemini/antigravity-cli/log/cli-*.log` tails).
- Optional config flags: `outputSteeringLevel` (`0..4`, default `0`, head-stable `SessionStart` steering), `nudgeGrowthTokens` (drives zero-model-token `metadata.user_markdown` cache alerts in `PreInvocation`).
- In-session diagnostics: `ctx_doctor`, `ctx_stats` (`reset: true` purges session), `ctx_purge({scope: "stale", olderThanDays: 14, vacuum: true})`.
- Config lookup (when `AGY_BLOOD_CONFIG_PATH` is unset): `~/.agy-blood/config.json`. DB defaults to `~/.agy-blood/context.db`. Env vars (`AGY_BLOOD_*`) override file settings.
