# How agy-blood compares

This page compares `agy-blood` with the Node.js `agy-dart` v1.22.13 runtime and with running Google Antigravity without the plugin.

## Side-by-side comparison

| Dimension | `agy-blood` (`0.3.0`) | Node `agy-dart` v1.22.13 | Antigravity without plugin |
| --- | --- | --- | --- |
| Runtime dependency | None (single `9.7 MiB` binary) | Node.js runtime | None |
| Custom C FFI | None (`pkg/diff` allowlisted callbacks only) | Native C `node:sqlite` binding | Not applicable |
| Lifecycle hook spawn | `1.20` to `1.25 ms` (cache ON) | `32.84` to `68.06 ms` (cache ON) | No hook guard |
| Batched repo search (`text`) | `0.69 ms` (`21.13x` faster) | `14.67 ms` | Single-tool calls |
| Multi-doc CJK search (`路由`) | `1.75 ms` (`1.66x` faster) | `2.91 ms` | No indexed search |
| `ctx_index` (`~89 KiB`, unique) | `11.88 ms` (`0.52x`) | `6.22 ms` | No indexed storage |
| Default database | `~/.agy-blood/context.db` | `~/.agy-dart/context.db` | None |
| Formal verification | `4` TLA+ specs (`EXIT=0`), `5` mutants (`EXIT=12`) | None | Not applicable |
| Property testing | `16` suites x `64` seeds (`1,024` cases) | Node unit tests | Not applicable |
| Extra features | Single-process C/S daemon, opt-in keepalive; no GUI | Sidecar UI, Dynamic Island, Watchdog, Memory Bank | None |

## Measured performance (`8f0c8b3`, interleaved A/B)

Captured on Linux x86-64 (`nproc=16`, load avg `11.62`, `target/agy-blood` `9.6 MiB` with `--release --lto full`) against Node `v26.15.1` (`agy-dart` v1.22.13), `0` errors, output work verified. Reproduce with `python3 scripts/bench-vs-node.py`.

### Cold spawn hooks (11 interleaved runs)

| Workload | `agy-blood` med / p95 | Node (cache ON) med / p95 | Speedup | Node (no cache) | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| `PreToolUse` allow | `1.22 / 5.69 ms` | `47.46 / 53.63 ms` | `38.76x` | `42.29 ms` | `30.34x` |
| `SessionStart` snapshot | `1.20 / 1.63 ms` | `68.06 / 75.87 ms` | `56.63x` | `70.44 ms` | `48.04x` |
| `Stop` (no-db exit) | `1.25 / 2.08 ms` | `32.84 / 33.86 ms` | `26.22x` | `30.59 ms` | `24.11x` |

Historical baseline: `agy-blood` `0.3.0` moved hooks to `POST /rpc` on the persistent daemon to eliminate per-hook SQLite open/close overhead.

### Steady-state MCP and realistic repository workloads

| Workload | Runs | `agy-blood` med (min-max, p95) | Node med (min-max, p95) | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `fast` MCP `batch_search` (1 file) | 20 | `0.57 ms` (p95 `1.03`) | `12.72 ms` (p95 `14.56`) | `22.42x` |
| `context` MCP `ctx_search` (1 doc) | 20 | `0.35 ms` (p95 `0.73`) | `0.96 ms` (p95 `1.33`) | `2.75x` |
| `batch_search text` (repo) | 15 | `0.69 ms` (`0.41-0.86`, p95 `0.83`) | `14.67 ms` (`10.74-16.06`, p95 `15.92`) | `21.13x` |
| `batch_search regex` (repo) | 15 | `0.59 ms` (`0.29-1.08`, p95 `0.79`) | `16.53 ms` (`14.22-21.17`, p95 `20.65`) | `28.09x` |
| `batch_search glob *.blood` (repo) | 15 | `0.49 ms` (`0.15-0.81`, p95 `0.75`) | `6.65 ms` (`3.40-19.81`, p95 `15.92`) | `13.59x` |
| `ctx_index` (`~89 KiB`, unique) | 7 | `11.88 ms` (`11.05-13.75`, p95 `13.75`) | `6.22 ms` (`5.30-7.24`, p95 `7.24`) | `0.52x` |
| `ctx_search` exact (multi-doc DB) | 15 | `3.32 ms` (`2.60-4.07`, p95 `3.90`) | `1.37 ms` (`1.00-2.78`, p95 `2.35`) | `0.41x` |
| `ctx_search` CJK `路由` (multi-doc DB) | 15 | `1.75 ms` (`1.40-2.06`, p95 `1.96`) | `2.91 ms` (`2.39-3.50`, p95 `3.41`) | `1.66x` |

Compared to `aee9e07` Blood, `batch_search text` improved `11.5x` (`7.95 -> 0.69 ms`) and `ctx_index` improved `2.91x` (`34.62 -> 11.88 ms`). The remaining gap vs C `node:sqlite` comes from maintaining pure-Blood `chunk_trigrams` (because `pkg/bsqlite` lacks `tokenize='trigram'`) and running Pass 2 trigram scans when Pass 1 FTS5 returns fewer than `limit` exact hits.

## When not to use agy-blood

Do not choose `agy-blood` if you depend on any of these items:

- **Desktop UI features**: Sidecar web dashboard GUI or macOS and Windows Dynamic Island popouts.
- **Session distillation or watchdog**: Stall Watchdog or automated Memory Bank distillation (for persistent cross-agent Markdown memory, pair with [kura](https://github.com/dyxushuai/kura)).
- **No Blood `0.0.25` build environment outside prebuilt targets**: Prebuilt binaries cover Linux `x86_64` and macOS `arm64` (Apple Silicon); other platforms require building from source with Blood `0.0.25`.
- **Faster large-document SQLite indexing than C `node:sqlite`**: `ctx_index` on ~89 KiB unique documents runs in `11.88 ms` vs `6.22 ms` in Node.
