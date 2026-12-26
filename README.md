# agy-blood

[![CI](https://github.com/dyxushuai/agy-blood/actions/workflows/ci.yml/badge.svg)](https://github.com/dyxushuai/agy-blood/actions/workflows/ci.yml)

Native [Blood](https://github.com/anomalyco/blood) (`0.0.23`) rewrite of the core runtime of [agy-dart](https://github.com/zou172866/Antigravity-agy-dart) for Antigravity: a single compiled multicall binary with zero Node.js runtime dependency and zero custom C FFI.

## Scope & Architecture

Consolidated 3-package DAG (**`3,662` non-test LOC**, down `-50.1%` from `7,346`):

- **`agy.core`** (`caps: []`, pure domain logic): budgets, UTF-8 truncation, glob/`.antigravityignore`, unified diff, JSON crusher, pure-Blood HTML-to-text, secret redaction (`hint` fast-path), SSRF validation (`std.sys.IpAddr.parse` + obfuscated IP rejection), CLI output filters, config, outline extraction, hook protocol encoders, tail-preserving compaction anchors, KV-cache & safety metrics.
- **`agy.rt`** (runtime, zero `provide {`):
  - `store.blood`: pure-Blood `pkg/bsqlite` WAL storage (`wal_autocheckpoint = 200` + passive checkpoint on purge/daily TTL, FTS5 `porter unicode61 remove_diacritics 2` + pure-Blood Okapi BM25 + rarest-probe `chunk_trigrams` + 2-char CJK fallback + RRF, session-hashed collision-free `source_id`, atomic `cas_meta`, prepared `chunk_bodies` + 16-row batched prepared `chunk_trigrams` inserts).
  - `fast_search.blood`: workspace containment, `batch_search` (reusable `Bytes` via `Fs.read_into` + whole-file SIMD `regex.Matcher` + `Scratch` + `buf<Span>`), `read_slices`, read-only git allowlist, startup snapshots.
  - `fast_edit.blood`: atomic multi-file `apply_edits` with rollback and inline `verify`, concurrent `run_checks`.
  - `context.blood`: `ctx_execute`, `ctx_index`, `ctx_search`, `ctx_batch`, `ctx_resume`, `ctx_stats`, `ctx_doctor`, `ctx_purge`, plus Antigravity `1.6.4` `audit cache` (disjoint/inclusive token schemas + stable `step_index` compaction IDs) and auto-discovered `audit safety` (bounded 256 KiB tails across recent `cli-*.log` files).
  - `hooks.blood`: 5 native lifecycle hooks (2-strike soft read guard without 3-strike lockout, atomic concurrent `PreInvocation` anchor & cache-watch CAS) + `cli-filter`.
  - `mcp_host.blood`: stdio MCP servers (`fast`: 4 tools, `context`: 8 tools, `unified`: 12 tools).
- **`app`** (`agy-blood` CLI, sole production `provide { std.sys.Host, ... }`): multicall router + crash-safe staged `install|doctor|uninstall`.

Out of scope: Sidecar web dashboard GUI, macOS/Windows Dynamic Island popouts, Stall Watchdog, and Memory Bank distillation.

## Build, Verify & Formal Proofs

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
bash scripts/check-gates.sh              # line cap, 0 .unwrap, 0 Unsafe, caps=[], lint, 29/29 tests
blood test -k 'seeded' --seeds 0:64      # 16 seeded property suites x 64 seeds (1,024 cases)
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/diff-parity.py --suite all
python3 scripts/stress-test.py           # 8-way concurrent SQLite WAL stress test
python3 scripts/dogfood-e2e.py --suite all # plugin validate, 1.6.4 audits, 12 tools + 5 hooks, live agy D1/D2
python3 scripts/bench-vs-node.py
# Formal TLA+ verification (everystate 0.4.13; 4 specs EXIT=0, 5 mutants EXIT=12)
for s in formal/*.tla; do everystate -deadlock "$s"; done
```

See [docs/architecture.md](docs/architecture.md) and [.agents/skills/verify-invariants/SKILL.md](.agents/skills/verify-invariants/SKILL.md).

## Install & Rollback

- Default DB path: `~/.agy-blood/context.db` (leaves Node `~/.agy-dart/context.db` untouched).
- Config lookup (when `AGY_DART_CONFIG_PATH` is unset): `~/.agy-blood/config.json`, falling back to `~/.agy-dart/config.json`.
- `install` stages and validates binary + all 3 JSON manifests in `${target}.agy-install-stage` before moving the existing plugin to `--backup-dir`.

```sh
./target/agy-blood install --replace \
  --target ~/.gemini/config/plugins/agy-dart \
  --backup-dir ~/.agy-dart/backups/plugin-node-$(date +%Y%m%d-%H%M%S) \
  --repo-root "$(pwd)"
~/.gemini/config/plugins/agy-dart/bin/agy-blood doctor
```

## Benchmarks

Linux x86-64 (`nproc=16`, load avg `11.62` at capture), `target/agy-blood` (`9.6 MiB`, `--release --lto full`) vs Node `v26.15.1` (`agy-dart` v1.22.13), interleaved A/B, `0` errors, output work verified.

### 1. Cold Spawn Hooks (`scripts/bench-vs-node.py`, 11 interleaved runs)

| Workload | `agy-blood` med / p95 | Node (cache ON) med / p95 | Speedup | Node (no cache) | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| `PreToolUse` allow | `1.22 / 5.69 ms` | `47.46 / 53.63 ms` | **`38.76x`** | `42.29 ms` | **`30.34x`** |
| `SessionStart` snapshot | `1.20 / 1.63 ms` | `68.06 / 75.87 ms` | **`56.63x`** | `70.44 ms` | **`48.04x`** |
| `Stop` (no-db exit) | `1.25 / 2.08 ms` | `32.84 / 33.86 ms` | **`26.22x`** | `30.59 ms` | **`24.11x`** |

Limiter: Linux `fork+execve` floor (`~1.0–1.2 ms`) prevents `100x` cold-spawn speedup without a persistent hook daemon.

### 2. Steady-State MCP & Realistic Repo / Large-Doc Workloads

| Workload | Runs | `agy-blood` med (min–max, p95) | Node med (min–max, p95) | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `fast` MCP `batch_search` (1 file) | 20 | `0.57 ms` (p95 `1.03`) | `12.72 ms` (p95 `14.56`) | **`22.42x`** |
| `context` MCP `ctx_search` (1 doc) | 20 | `0.35 ms` (p95 `0.73`) | `0.96 ms` (p95 `1.33`) | **`2.75x`** |
| `batch_search text` (repo) | 15 | `0.69 ms` (`0.41–0.86`, p95 `0.83`) | `14.67 ms` (`10.74–16.06`, p95 `15.92`) | **`21.13x`** |
| `batch_search regex` (repo) | 15 | `0.59 ms` (`0.29–1.08`, p95 `0.79`) | `16.53 ms` (`14.22–21.17`, p95 `20.65`) | **`28.09x`** |
| `batch_search glob *.blood` (repo) | 15 | `0.49 ms` (`0.15–0.81`, p95 `0.75`) | `6.65 ms` (`3.40–19.81`, p95 `15.92`) | **`13.59x`** |
| `ctx_index` (`~89 KiB`, unique) | 7 | `11.88 ms` (`11.05–13.75`, p95 `13.75`) | `6.22 ms` (`5.30–7.24`, p95 `7.24`) | `0.52x` |
| `ctx_search` exact (multi-doc DB) | 15 | `3.32 ms` (`2.60–4.07`, p95 `3.90`) | `1.37 ms` (`1.00–2.78`, p95 `2.35`) | `0.41x` |
| `ctx_search` CJK `路由` (multi-doc DB) | 15 | `1.75 ms` (`1.40–2.06`, p95 `1.96`) | `2.91 ms` (`2.39–3.50`, p95 `3.41`) | **`1.66x`** |

Note: Compared to `aee9e07` Blood, `batch_search text` improved **`11.5x`** (`7.95 -> 0.69 ms`) and `ctx_index` improved **`2.91x`** (`34.62 -> 11.88 ms`). Remaining limiters vs C `node:sqlite`: `ctx_index` maintains pure-Blood `chunk_trigrams` (because `pkg/bsqlite` lacks `tokenize='trigram'`), and rare-hit `ctx_search` (`exact_fts_hits < limit`) still runs the Pass 2 trigram scan.

## License

MIT. See [LICENSE](LICENSE).
