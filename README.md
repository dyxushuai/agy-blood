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
bash scripts/check-gates.sh          # 24/24 unit tests, 0 lint warnings/errors
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/diff-parity.py --suite all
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

Linux x86-64, `target/agy-blood` (`9.5 MiB`, `--release --lto full`), via `scripts/bench-vs-node.py` (interleaved ordering, identical output verified on warmup, median / p95).

### 1. Cold Spawn vs Node (compile cache ON, 11 interleaved runs)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `PreToolUse` allow (fast path) | `1.36 / 1.59 ms` | `46.44 / 51.05 ms` | **`34.17x`** |
| `SessionStart` snapshot | `1.49 / 1.84 ms` | `66.57 / 71.01 ms` | **`44.80x`** |
| `Stop` hook (no-db fast exit) | `1.38 / 1.52 ms` | `32.67 / 37.17 ms` | **`23.75x`** |

### 2. Cold Spawn vs Node (`AGY_DART_DISABLE_COMPILE_CACHE=1`, 11 interleaved runs)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `PreToolUse` allow (fast path) | `1.40 / 1.53 ms` | `42.38 / 46.97 ms` | **`30.27x`** |
| `SessionStart` snapshot | `1.59 / 1.78 ms` | `70.15 / 75.90 ms` | **`44.18x`** |
| `Stop` hook (no-db fast exit) | `1.31 / 1.77 ms` | `30.49 / 36.81 ms` | **`23.23x`** |

### 3. Steady-State Persistent MCP Server (20 interleaved calls)

| Workload | `agy-blood` (med / p95) | Node `agy-dart` (med / p95) | Speedup (med) |
| --- | ---: | ---: | ---: |
| `fast` MCP: `batch_search` | `1.83 / 2.01 ms` | `16.13 / 18.62 ms` | **`8.82x`** |
| `context` MCP: `ctx_search` (indexed) | `1.75 / 2.06 ms` | `1.33 / 2.50 ms` | `0.76x` |

Note: on steady-state single-doc `ctx_search`, pure-Blood `bsqlite` + pure-Blood BM25/trigram is `0.42 ms` slower at median than C `node:sqlite` (`1.75 ms` vs `1.33 ms`) with lower p95 tail (`2.06 ms` vs `2.50 ms`).

## Architecture

See [docs/architecture.md](docs/architecture.md).

## License

MIT. See [LICENSE](LICENSE).
