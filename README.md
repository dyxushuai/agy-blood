# agy-blood

Native [Blood](https://github.com/anomalyco/blood) (`0.0.23`) rewrite of the core runtime of [agy-dart](https://github.com/zou172866/Antigravity-agy-dart) for Antigravity: a single compiled multicall binary with zero Node.js runtime dependency and zero custom C FFI.

## Scope

- **`fast` MCP server** (`agy-blood mcp fast`): `batch_search`, `read_slices`, `apply_edits`, `run_checks` (`<= 8.8 KB` UTF-8 budget, secret redaction, `.antigravityignore`, rollback on edit failure).
- **`context` MCP server** (`agy-blood mcp context`): `ctx_execute`, `ctx_index`, `ctx_search`, `ctx_batch`, `ctx_resume`, `ctx_stats`, `ctx_doctor`, `ctx_purge` backed by pure-Blood `pkg/bsqlite` (external-content FTS5 `porter unicode61 remove_diacritics 2` + pure-Blood `chunk_trigrams` table + 2-char CJK fallback + RRF).
- **Unified MCP server** (`agy-blood mcp unified`): all 12 tools in one process.
- **5 native lifecycle hooks** (`agy-blood hook session-start|pre-tool-use|post-tool-use|pre-invocation|stop`) + **`cli-filter`** transparent output compactor.
- **Diagnostics**: `agy-blood audit cache|safety`.
- **Installer & health checks**: `agy-blood install|doctor|uninstall`.

Out of scope: Sidecar web dashboard GUI, macOS/Windows Dynamic Island popouts, Stall Watchdog, and Memory Bank distillation.

## Build & Verify

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
bash scripts/check-gates.sh
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/diff-parity.py --suite all
python3 scripts/bench-vs-node.py
```

## Install & Rollback

Default DB path is `~/.agy-blood/context.db`, leaving Node `agy-dart`'s `~/.agy-dart/context.db` untouched. Installed `plugin.json` keeps `"name": "agy-dart"` (`displayName`: `agy-dart (agy-blood)`) for tool-name compatibility.

```sh
# Replace existing Node plugin with mandatory backup outside plugins/
./target/agy-blood install --replace \
  --target ~/.gemini/config/plugins/agy-dart \
  --backup-dir ~/.agy-dart/backups/plugin-node-$(date +%Y%m%d-%H%M%S)

# Verify installed plugin
~/.gemini/config/plugins/agy-dart/bin/agy-blood doctor

# Roll back
./target/agy-blood uninstall \
  --target ~/.gemini/config/plugins/agy-dart \
  --restore-backup ~/.agy-dart/backups/plugin-node-<timestamp>
```

## Benchmarks

Linux x86-64, median of 9 interleaved runs via `scripts/bench-vs-node.py` (identical output verified on warmup; Node compile cache disabled via `AGY_DART_DISABLE_COMPILE_CACHE=1`; `target/agy-blood` 9.4 MiB `--release --lto full`).

| Workload | `agy-blood` (median) | Node `agy-dart` (median) | Speedup |
| --- | ---: | ---: | ---: |
| `PreToolUse` allow (fast path) | `5.59 ms` | `71.73 ms` | **`12.83x`** |
| `SessionStart` snapshot | `5.95 ms` | `121.77 ms` | **`20.45x`** |
| `Stop` hook (no-db fast exit) | `3.14 ms` | `53.58 ms` | **`17.06x`** |
| `fast` MCP (init + search + slice) | `16.50 ms` | `214.13 ms` | **`12.98x`** |
| `context` MCP (init + index + search) | `17.77 ms` | `164.00 ms` | **`9.23x`** |

## Architecture

See [docs/architecture.md](docs/architecture.md).

## License

MIT. See [LICENSE](LICENSE).
