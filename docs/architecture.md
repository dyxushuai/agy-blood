# agy-blood Architecture

## Acyclic 7-Package DAG

```text
app (agy-blood CLI, only production `provide { std.sys.Host, ... }`)
 ├── agy.mcp_host (pkg/mcp, pkg/mcp/stdio, pkg/jsonrpc)
 │    ├── agy.context (pkg/walk, pkg/http, pkg/regex)
 │    │    ├── agy.fast (pkg/walk, pkg/git, pkg/regex, pkg/fuzzy, pkg/diff)
 │    │    ├── agy.store (pkg/bsqlite, std.compress.gzip, std.crypto.sha256)
 │    │    └── agy.core (caps: [], pkg/regex, pkg/diff, pkg/fuzzy)
 │    └── agy.fast
 └── agy.hooks (5 lifecycle hooks + cli-filter runner)
      ├── agy.context
      ├── agy.fast
      ├── agy.store
      └── agy.core
```

## Key Design Decisions

1. **Pure-Blood trigram table**: `pkg/bsqlite` FTS5 supports `porter unicode61 remove_diacritics 2` with external-content triggers, and rejects `UNINDEXED` columns and `tokenize='trigram'`. `agy.store` pairs `chunks` (external-content FTS5 synced by triggers on `chunk_bodies`) with `chunk_trigrams` (indexed SQL inverted table) and a 2-char CJK substring fallback fused via Reciprocal Rank Fusion (`K = 60`).
2. **Isolated DB by default**: `~/.agy-blood/context.db` prevents schema collision with Node `agy-dart`'s `~/.agy-dart/context.db`.
3. **Antigravity hook invariants**: Every hook emits valid single-line JSON on stdout and 0 bytes on stderr, fails open on malformed input or DB contention, and `PreInvocation` post-compact anchor emits `systemMessage` only (no `metadata` field) to avoid upstream Antigravity #1394/#1845 panics.
4. **Zero custom C FFI**: All regex, diff, fuzzy matching, directory walking, local git reads, HTTP fetching, SQLite 3 WAL/FTS5, gzip, SHA-256, and MCP stdio framing come from Blood stdlib and first-party `pkg/*` packages.
5. **Static guardrails**: `scripts/check-gates.sh` enforces `<= 720` lines per non-test `.blood` file, zero `.unwrap(`, zero `std.Unsafe`, `provide {` restricted to `app/` and `*_tests.blood`, `agy/core` `caps: []`, `blood check`, `blood lint`, and `blood test`.
