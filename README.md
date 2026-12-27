# agy-blood

[![CI](https://github.com/dyxushuai/agy-blood/actions/workflows/ci.yml/badge.svg)](https://github.com/dyxushuai/agy-blood/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![MCP: 12 tools + 5 hooks](https://img.shields.io/badge/MCP-12%20tools%20%2B%205%20hooks-0ea5e9.svg)](docs/cli-and-mcp.md)
[![Blood: 0.0.23](https://img.shields.io/badge/Blood-0.0.23-334155.svg)](https://github.com/anomalyco/blood)

`agy-blood` is a self-contained native [Blood](https://github.com/anomalyco/blood) (`0.0.23`) MCP server, lifecycle-hook runtime, and audit CLI for Google Antigravity, Claude Code, Codex CLI, and Pi. It compiles to one `9.7 MiB` multicall binary with zero Node.js runtime dependency, zero custom C FFI, and `caps: []` in `agy.core`.

All runtime state, configuration, and backups stay self-contained under `~/.agy-blood/` (`~/.agy-blood/context.db` with `PRAGMA wal_autocheckpoint = 200` and passive checkpointing, `~/.agy-blood/config.json`, and `~/.agy-blood/backups/`). `agy-blood` exposes `12` stdio MCP tools, `5` lifecycle hooks, `cli-filter`, Antigravity `1.6.4` cache and safety audits, and staged plugin installation (`install` auto-discovers `plugin-assets/` next to the binary or repo root).

```mermaid
flowchart LR
    A["Google Antigravity (1.6.4)"] --> B["12 stdio MCP tools / 5 Hooks / CLI"]
    B --> C["agy-blood native binary (Blood 0.0.23, 9.7 MiB)"]
    C --> D["agy.core (caps: [], pure logic)"]
    C --> E["agy.rt (SIMD search + WAL FTS5/CJK)"]
    C --> F["app (staged install/doctor/uninstall)"]
```

## Three runtime surfaces

Keep search, indexed context, and lifecycle hooks separated behind clear capabilities. See [CLI, MCP, and configuration reference](docs/cli-and-mcp.md) for every flag and argument.

| Surface | Entry point | Scope | Purpose |
| --- | --- | --- | --- |
| `agy-blood_fast` | `agy-blood mcp fast` | `4` stdio MCP tools | `batch_search`, `read_slices`, atomic `apply_edits`, and concurrent `run_checks` (`<= 8.8 KB` inline cap). |
| `agy-blood_context` | `agy-blood mcp context` | `8` stdio MCP tools | `ctx_execute`, `ctx_batch`, `ctx_index`, `ctx_search` (FTS5 + BM25 + CJK RRF), `ctx_resume`, `ctx_stats`, `ctx_doctor`, `ctx_purge`. |
| Hooks and CLI | `agy-blood hook\|audit\|install` | `5` hooks + CLI | `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `Stop`, `cli-filter`, `audit cache`, `audit safety`, and staged `install`/`doctor`/`uninstall`. |

## Quickstart

In five steps you will build `agy-blood`, install it with a backup, validate the manifests, run host audits, and know how to roll back.

1. Install prebuilt Linux `x86_64` or macOS `arm64` (Apple Silicon) binary and Antigravity plugin (no Blood toolchain needed):

```sh
curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh
```

	Pass `--version v0.2.0`, `--prefix DIR`, `--target DIR`, `--tool-loading lazy`, `--binary-only`, or `--dry-run` via `sh -s -- ...`. To build from source with Blood `0.0.23`, `clang`, `ld.lld` (Linux), and `ripgrep` instead:

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
blood build --release --lto full agy_cli.main -o target/agy-blood
```

	Check `ls -lh target/agy-blood`. You should see a single binary around `9.7 MiB`.

2. If building from source, install into Antigravity using staged manifest validation and a backup path:

```sh
./target/agy-blood install --replace \
  --target ~/.gemini/config/plugins/agy-blood \
  --backup-dir ~/.agy-blood/backups/plugin-prev-$(date +%Y%m%d-%H%M%S)
```

	`install` auto-discovers `plugin-assets/` next to the binary or repo root. You should see `Installed agy-blood plugin to .../plugins/agy-blood`.

3. Verify manifests, database integrity, and WAL size:

```sh
~/.gemini/config/plugins/agy-blood/bin/agy-blood doctor
agy plugin validate ~/.gemini/config/plugins/agy-blood --strict --json
```

	`doctor` reports `manifests: ok` and `db (...): ok (... wal=...)`; `agy plugin validate` prints `"findings": []`.

4. Inspect Antigravity `1.6.4` KV-cache and safety logs:

```sh
~/.gemini/config/plugins/agy-blood/bin/agy-blood audit cache
~/.gemini/config/plugins/agy-blood/bin/agy-blood audit safety
```

	`audit cache` reads disjoint and inclusive token schemas from the newest `transcript.jsonl`; `audit safety` scans bounded `256 KiB` tails across recent `cli-*.log` files.

5. Roll back to a saved backup at any time:

```sh
./target/agy-blood uninstall \
  --target ~/.gemini/config/plugins/agy-blood \
  --restore-backup ~/.agy-blood/backups/plugin-prev-<timestamp>
```

	`uninstall` restores the backup directory atomically after checking `plugin.json`.

## Verified benchmarks

Measured on commit `8f0c8b3` (`9.6 MiB`, Linux x86-64, `nproc=16`, load avg `11.62`, `--release --lto full`) against Node `v26.15.1` (`agy-dart` v1.22.13), interleaved A/B, `0` errors. See [How agy-blood compares](docs/comparison.md) for full tables and caveats.

| Workload | Runs | `agy-blood` med / p95 | Node med | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `PreToolUse` cold hook (cache ON) | 11 | `1.22 / 5.69 ms` | `47.46 ms` | `38.76x` |
| `SessionStart` cold hook (cache ON) | 11 | `1.20 / 1.63 ms` | `68.06 ms` | `56.63x` |
| `Stop` cold hook (no-db exit) | 11 | `1.25 / 2.08 ms` | `32.84 ms` | `26.22x` |
| `batch_search text` (repo, steady MCP) | 15 | `0.69 / 0.83 ms` | `14.67 ms` | `21.13x` |
| `batch_search regex` (repo, steady MCP) | 15 | `0.59 / 0.79 ms` | `16.53 ms` | `28.09x` |
| `ctx_search` CJK `路由` (multi-doc DB) | 15 | `1.75 / 1.96 ms` | `2.91 ms` | `1.66x` |
| `ctx_index` (`~89 KiB`, unique) | 7 | `11.88 / 13.75 ms` | `6.22 ms` | `0.52x` |

Cold hooks hit the Linux `fork+execve` floor (`~1.0-1.2 ms`). `ctx_index` lags C `node:sqlite` because `pkg/bsqlite` lacks `tokenize='trigram'`, so `agy-blood` maintains `chunk_trigrams` in pure Blood.

## How agy-blood compares

| Dimension | `agy-blood` (`0.2.0`) | Node `agy-dart` v1.22.13 | Antigravity without plugin |
| --- | --- | --- | --- |
| Runtime dependency | None (`9.7 MiB` binary) | Node.js runtime | None |
| Custom C FFI | None (`pkg/diff` allowlist) | `node:sqlite` C binding | Not applicable |
| Database path | `~/.agy-blood/context.db` | `~/.agy-dart/context.db` | None |
| Formal verification | `4` TLA+ specs (`EXIT=0`), `5` mutants (`EXIT=12`) | None | Not applicable |
| Desktop UI / Watchdog | Omitted | Included | None |

Read the full breakdown and when not to use `agy-blood` in [How agy-blood compares](docs/comparison.md).

## Documentation and AI context

- [llms.txt](llms.txt) and [llms-full.txt](llms-full.txt): Structured index and full single-file Markdown bundle for AI agents.
- [CLI, MCP, and configuration reference](docs/cli-and-mcp.md): All `12` MCP tools, `5` hooks, CLI commands, and environment variables.
- [How agy-blood compares](docs/comparison.md): Tradeoffs against Node `agy-dart`, full benchmark tables, and when not to use `agy-blood`.
- [Frequently asked questions](docs/faq.md): Concise answers on dependencies, isolation, rollback, benchmarks, and formal proofs.
- [Architecture and design](docs/architecture.md): 3-package DAG (`3,665` non-test LOC), pure-Blood BM25 + batched trigrams, SIMD search, and TLA+ invariants.
- [Operations guide](docs/operations.md): Staged install, `--tool-loading` switching, rollback, audits, WAL checks, and test suites.
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [CITATION.cff](CITATION.cff), and [codemeta.json](codemeta.json).

## License

MIT License. See [LICENSE](LICENSE).
