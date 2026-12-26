# agy-blood Architecture

## Acyclic 3-Package DAG (`3,664` Non-Test LOC)

```text
app (agy-blood CLI, sole production `provide { std.sys.Host, ... }`, staged install/doctor/uninstall)
 ├── agy.rt (zero `provide {`, bsqlite, walk, git, regex, fuzzy, diff, http, mcp, mcp.stdio, jsonrpc)
 │    ├── store.blood       (WAL SQLite, FTS5 + BM25 + batched chunk_trigrams, cas_meta, checkpoints)
 │    ├── fast_search.blood (containment, whole-file SIMD batch_search, read_slices, snapshots)
 │    ├── fast_edit.blood   (atomic apply_edits + rollback + verify, concurrent run_checks)
 │    ├── context.blood     (8 ctx_* tools + cache/safety audits)
 │    ├── hooks.blood       (5 lifecycle hooks + cli-filter)
 │    └── mcp_host.blood    (fast / context / unified stdio MCP servers)
 └── agy.core (caps: [], pure domain logic, regex, fuzzy, diff [allow_ffi: true, 10 allow_callbacks])
      ├── util.blood        (budgets, UTF-8 truncation, glob/ignore, unified_diff, json crush, html strip)
      ├── security.blood    (hint-guarded secret redaction, IpAddr SSRF checks, shell/CLI filters)
      ├── config.blood      (Config JSON/env parser + symbol outline extractor)
      └── proto.blood       (Antigravity/Claude hook codecs, tail-preserving anchors, KV-cache metrics)
```

No custom C FFI exists in `agy-blood`.

## Key Design Decisions

1. **Pure-Blood BM25 + batched trigram indexing**: `pkg/bsqlite` FTS5 supports `porter unicode61 remove_diacritics 2` with external-content triggers, and rejects `UNINDEXED`, `tokenize='trigram'`, and SQL `bm25(...)`. `store.blood` pairs `chunks` (triggers on `chunk_bodies`) with `chunk_trigrams` inserted via prepared `chunk_bodies` + 16-row batched prepared `chunk_trigrams` statements (`Statement.reset` + linear `finish_stmt`) inside `transaction_immediate`. `source_id` hashes `session_id + content_hash` + timestamp to eliminate cross-session same-ms PK collisions. Pass 2 trigram search runs only when Pass 1 FTS5 yields fewer than `limit + offset` exact hits.
2. **Whole-file SIMD `batch_search`**: `fast_search.blood` reuses a single `Bytes` buffer (`Fs.read_into`), `regex.Scratch`, and `buf<regex.Span>` across walked files, skipping non-matching files without line splitting or lowercasing. Single-line `regex` spans crossing `\n` fall back to per-line matching on that file only.
3. **Formal state-machine invariants (`everystate 0.4.13`)**:
   - `ReadGuardStateMachine.tla` (`EXIT=0`): `read_dedup` with `bypass_armed == true` consumes bypass and immediately returns `allow` (eliminating the 3-strike lockout caught by `ReadGuardThreeStrike.tla`). Concurrent `PreInvocation` anchor and `cache_watch` delivery use `Store.cas_meta` inside `transaction_immediate` (eliminating the race caught by `PreInvocationDoubleAnchor.tla`).
   - `StoreIndexPurge.tla` (`EXIT=0`): session-hashed `source_id` prevents cross-session PK collision (`StoreIdCollision.tla`), and worktree purge removes `chunk_trigrams` by `source_id`.
   - `InstallLifecycle.tla` (`EXIT=0`): `cmd_install` stages and validates all 3 JSON manifests in `${target}.agy-install-stage` before moving `target -> backup_dir` (`InstallInPlaceCrash.tla`).
   - `AtomicEdits.tla` (`EXIT=0`): all-or-nothing rollback on write errors; `AtomicEditsCrash.tla` explicitly documents the POSIX multi-file hard-crash torn-write boundary.
4. **Seeded property tests & static gates**: 16 seeded property suites (`blood test -k 'seeded' --seeds 0:64` = 1,024 cases) verify historical bug classes including the 4 formal counterexamples. `scripts/check-gates.sh` enforces `<= 720` lines per non-test file, zero `.unwrap(`, zero `std.Unsafe`, `provide {` restricted to `app/` and `*_tests.blood`, `agy/core` `caps: []`, `blood check`, `blood lint`, and `blood test`.
