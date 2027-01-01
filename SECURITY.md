# Security policy

This document describes how `agy-blood` isolates local workspaces, prevents credential leaks, validates remote URLs, and handles vulnerability reports.

## Network and SSRF boundaries

- `agy-blood_fast` and the lifecycle hooks declare no outbound network requirement. Only `ctx_index` URL fetching performs HTTP or HTTPS requests.
- The `agy-blood` daemon binds to loopback (`127.0.0.1:47891`) by default and exposes `GET /health`, `/mcp/fast`, `/mcp/context`, and internal JSON-RPC `POST /rpc`. Non-loopback binds fail closed unless `--token` / `AGY_BLOOD_DAEMON_TOKEN` is set. Unauthenticated loopback mode rejects non-localhost `Origin` headers.
- URL validation parses addresses with pure `std.sys.IpAddr.parse` in `agy/core/security.blood`, rejects obfuscated IP literals (hex, octal, decimal integer forms), and blocks loopback, private, link-local, multicast, and metadata ranges by default.
- Private and loopback URLs are allowed only when you explicitly set `allowPrivateUrls: true` in config.
- Pure-Blood HTML-to-text conversion strips `<script>` and `<style>` blocks before indexing fetched pages.

## Execution, filesystem, and secret boundaries

- `agy-blood_fast` resolves requested paths inside the workspace root and blocks path-traversal escapes and missing parents.
- `ctx_execute` and `ctx_batch` run child processes with a stripped environment allowlist (`execEnvAllowlist`) so API keys and tokens in the parent shell are not inherited by default.
- Output redaction uses hint-guarded linear scans across PEM private keys, Anthropic/OpenAI/`sk-` keys, GitHub tokens, AWS access keys, Google API keys, Slack tokens, JWTs, bearer headers, and credentialed database URLs before writing inline responses or SQLite rows.
- `cli-filter` skips rewriting shell commands that contain unsafe shell metacharacters or redirections, falling back to unrewritten execution.
- `install` stages and validates the binary and all 3 JSON manifests (`plugin.json`, `mcp_config.json`, `hooks.json`) in `${target}.agy-install-stage` before moving an existing plugin into `--backup-dir`. It refuses to replace an existing target without `--replace --backup-dir`, and `uninstall` refuses to remove non-`agy-blood` directories.
- The `pkg/diff` dependency is the only FFI entry in `package.lock`, restricted to 10 explicit `allow_callbacks`. There is zero custom C FFI in `agy-blood`.

## Database isolation

- All runtime state is self-contained under `~/.agy-blood/` (default database `~/.agy-blood/context.db`, config `~/.agy-blood/config.json`, backups `~/.agy-blood/backups/`).
- File-backed SQLite stores enable `PRAGMA wal_autocheckpoint = 200` and execute passive WAL checkpointing on `purge` and daily TTL maintenance.
- `hook stop` exits without creating a database when none exists.

## Supported versions

Security fixes land on `main` and ship as SHA-256-verified prebuilt archives for Linux `x86_64` and macOS `arm64` in [GitHub Releases](https://github.com/dyxushuai/agy-blood/releases) (latest: `v0.4.10`). Verify downloads via `scripts/install.sh` or `SHA256SUMS.txt`.

## Reporting a vulnerability

Do not open a public GitHub issue for security bugs or exploit reproductions.

Report vulnerabilities privately through GitHub Security Advisories on this repository. Include the commit hash, the minimal command or MCP request that reproduces the issue, and the affected package (`agy/core`, `agy/rt`, or `app`). We will acknowledge receipt and coordinate a fix before public disclosure.
