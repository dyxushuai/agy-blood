# agy-blood

Native [Blood](https://github.com/anomalyco/blood) (`0.0.23`) rewrite of the core runtime of [agy-dart](https://github.com/zou172866/Antigravity-agy-dart) for Antigravity: a single compiled multicall binary with zero Node.js runtime dependency and zero custom C FFI.

## Scope

- **`fast` MCP server** (`agy-blood mcp fast`): `batch_search`, `read_slices`, `apply_edits`, `run_checks` (`<= 8.8 KB` UTF-8 budget, secret redaction, `.antigravityignore`, ancestor-verified workspace containment, read-only git allowlist with `--no-ext-diff`, multiline & `mtime`-sorted search, sequential duplicate-path edits, rollback on write failure, strict `cwd` validation on checks).
- **`context` MCP server** (`agy-blood mcp context`): `ctx_execute`, `ctx_index`, `ctx_search`, `ctx_batch`, `ctx_resume`, `ctx_stats`, `ctx_doctor`, `ctx_purge` backed by pure-Blood `pkg/bsqlite` (external-content FTS5 `porter unicode61 remove_diacritics 2` + pure-Blood Okapi BM25 + rarest-probe `chunk_trigrams` + 2-char CJK fallback + RRF, SQL-scoped before `LIMIT`, transactional `index_content` and `purge`).
- **Unified MCP server** (`agy-blood mcp unified`): all 12 tools in one process.
- **5 native lifecycle hooks** (`agy-blood hook session-start|pre-tool-use|post-tool-use|pre-invocation|stop`) + **`cli-filter`** transparent output compactor (separate stderr handling when `2>&1` is absent, signal exit-code clamping, safe single-quoted self path).
- **Diagnostics**: `agy-blood audit cache|safety`.
- **Installer & health checks**: `agy-blood install|doctor|uninstall` (pure-Blood file copy/symlink/EXDEV move fallback, JSON-escaped `hooks.json`, manifest JSON validation, mandatory non-colliding backup, rollback on failure, ownership-verified uninstall).

Out of scope: Sidecar web dashboard GUI, macOS/Windows Dynamic Island popouts, Stall Watchdog, and Memory Bank distillation.

## Build & Verify

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
bash scripts/check-gates.sh          # 27/27 unit tests, 0 lint warnings/errors
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/diff-parity.py --suite all
python3 scripts/stress-test.py       # 8-way concurrent SQLite WAL stress test
python3 scripts/bench-vs-node.py
```

## Install & Config

- Default DB path: `~/.agy-blood/context.db`, leaving Node `agy-dart`'s `~/.agy-dart/context.db` untouched.
- Config lookup (when `AGY_DART_CONFIG_PATH` is unset): `~/.agy-blood/config.json`, falling back to `~/.agy-dart/config.json` if present.
- Installed `plugin.json` keeps `"name": "agy-dart"` (`displayName`: `agy-dart (agy-blood)`) for tool-name compatibility.

```sh
# Replace existing Node plugin with mandatory backup outside plugins/
./target/agy-blood install --replace \
  --target ~/.gemini/config/plugins/agy-dart \
  --backup-dir ~/.agy-dart/backups/plugin-node-$(date +%Y%m%d-%H%M%S) \
  --repo-root "$(pwd)"

# Verify installed plugin (checks binary + parses all 3 manifests + DB)
~/.gemini/config/plugins/agy-dart/bin/agy-blood doctor

# Roll back
./target/agy-blood uninstall \
  --target ~/.gemini/config/plugins/agy-dart \
  --restore-backup ~/.agy-dart/backups/plugin-node-<timestamp>
```

## Benchmarks

Linux x86-64, `target/agy-blood` (`9.7 MiB`, `--release --lto full`), via `scripts/bench-vs-node.py` (interleaved ordering, identical output verified on warmup, median / p95).

### 1. Cold Spawn vs Node (compile cache ON, 11 interleaved runs)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `PreToolUse` allow (fast path) | `1.40 / 2.25 ms` | `43.35 / 45.81 ms` | **`30.87x`** |
| `SessionStart` snapshot | `1.31 / 1.92 ms` | `63.84 / 79.11 ms` | **`48.55x`** |
| `Stop` hook (no-db fast exit) | `1.17 / 1.27 ms` | `28.19 / 50.15 ms` | **`24.01x`** |

### 2. Cold Spawn vs Node (`AGY_DART_DISABLE_COMPILE_CACHE=1`, 11 interleaved runs)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `PreToolUse` allow (fast path) | `1.25 / 2.59 ms` | `40.50 / 47.46 ms` | **`32.48x`** |
| `SessionStart` snapshot | `1.69 / 7.14 ms` | `78.33 / 95.15 ms` | **`46.22x`** |
| `Stop` hook (no-db fast exit) | `1.47 / 9.11 ms` | `37.43 / 150.64 ms` | **`25.42x`** |

### 3. Steady-State Persistent MCP Server (20 interleaved calls)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `fast` MCP: `batch_search` | `0.56 / 1.09 ms` | `20.86 / 56.42 ms` | **`37.02x`** |
| `context` MCP: `ctx_search` (indexed) | `0.37 / 0.58 ms` | `1.58 / 2.24 ms` | **`4.33x`** |

Adding a necessary-substring pre-check before secret-redaction regex compilation and collapsing trigram frequency probing into a single `GROUP BY` query cut steady-state `fast` MCP median from `1.83 ms` to `0.56 ms` and `context` MCP `ctx_search` median from `1.75 ms` to `0.37 ms` (now `4.33x` faster than Node `node:sqlite`).

## Architecture

See [docs/architecture.md](docs/architecture.md).

## License

MIT. See [LICENSE](LICENSE).
