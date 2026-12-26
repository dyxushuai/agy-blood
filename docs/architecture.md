# agy-blood Architecture

## Acyclic 7-Package DAG

```text
app (agy-blood CLI, only production `provide { std.sys.Host, ... }`)
 ├── agy.mcp_host (pkg/mcp, pkg/mcp/stdio, pkg/jsonrpc)
 │    ├── agy.context (pkg/walk, pkg/http, pkg/regex)
 │    │    ├── agy.fast (pkg/walk, pkg/git, pkg/regex, pkg/fuzzy, pkg/diff)
 │    │    ├── agy.store (pkg/bsqlite, std.compress.gzip, std.crypto.sha256)
 │    │    └── agy.core (caps: [], pkg/regex, pkg/diff [allow_ffi: true], pkg/fuzzy)
 │    └── agy.fast
 └── agy.hooks (5 lifecycle hooks + cli-filter runner)
      ├── agy.context
      ├── agy.fast
      ├── agy.store
      └── agy.core
```

Note: `agy.core` declares `caps: []` (zero host I/O/env/fs/net capabilities), while its `diff` dependency uses `allow_ffi: true` with 10 explicit `allow_callbacks` entries for the first-party Blood `pkg/diff` ABI. No custom C FFI exists in `agy-blood`.

## Key Design Decisions

1. **Pure-Blood BM25 + multi-trigram search**: `pkg/bsqlite` FTS5 supports `porter unicode61 remove_diacritics 2` with external-content triggers, and rejects `UNINDEXED` columns, `tokenize='trigram'`, and SQL `bm25(...)`. `agy.store` pairs `chunks` (external-content FTS5 synced by triggers on `chunk_bodies`) with `chunk_trigrams` (indexed SQL inverted table, covering 4,096 scalars / 2,048 trigrams per chunk, probed via rarest-of-4 trigram selection) and a 2-char CJK substring fallback. Scope predicates (`source_id`/`session_id`/`worktree`) are pushed into SQL before `LIMIT`. Both FTS5 and trigram candidate sets are ranked with pure-Blood Okapi BM25 (`k1=1.2`, `b=0.75`, title boost `2x`) before Reciprocal Rank Fusion (`K = 60`). `index_content` and `purge` execute atomically inside `transaction_immediate`.
2. **Isolated DB by default, config fallback**: `~/.agy-blood/context.db` prevents schema collision with Node `agy-dart`'s `~/.agy-dart/context.db`. When `AGY_DART_CONFIG_PATH` is unset, config loads `~/.agy-blood/config.json` and falls back to `~/.agy-dart/config.json` if present.
3. **Antigravity hook invariants**: Every hook emits valid single-line JSON on stdout and 0 bytes on stderr, fails open on malformed input or DB contention, and `PreInvocation` post-compact anchor emits `systemMessage` only (no `metadata` field) to avoid upstream Antigravity #1394/#1845 panics. Soft read guard initializes the DB on first denial to persist 2-strike bypass (failing open if the DB cannot be opened).
4. **Installer safety**: `install` uses pure-Blood `Fs.copy_file`/`Fs.list`/`Fs.symlink` (no `cp`/`chmod`/`sh -c`), JSON-escapes `hooks.json` via `std.json.push_str`, validates all three manifests via `std.json.Doc.parse`, requires a non-colliding backup with `EXDEV` copy fallback before modifying an existing plugin, and rolls back automatically on failure. `uninstall` verifies `agy-blood` ownership and backup validity before swapping via a staging directory.
5. **Static guardrails**: `scripts/check-gates.sh` enforces `<= 720` lines per non-test `.blood` file, zero `.unwrap(`, zero `std.Unsafe`, `provide {` restricted to `app/` and `*_tests.blood`, `agy/core` `caps: []`, `blood check`, `blood lint`, and `blood test`.
