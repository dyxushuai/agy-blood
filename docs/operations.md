# Operations guide

Follow these procedures to install, upgrade, audit, switch tool-loading modes, and roll back `agy-blood`.

## Prebuilt install (Linux x86_64 and macOS arm64)

Download, verify SHA-256, install the binary to `~/.local/bin/agy-blood`, and stage-install the Antigravity plugin (backing up any existing directory under `~/.agy-blood/backups/`):

```sh
curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh
```

Preview resolved URLs and paths without modifying disk:

```sh
curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh -s -- --dry-run
```

Supported flags: `--version vX.Y.Z`, `--prefix DIR`, `--target DIR`, `--backup-dir DIR`, `--tool-loading fast-eager|lazy`, `--port PORT`, `--no-service`, `--binary-only`, and `--dry-run`.

## Install or upgrade from source with backup

1. Build the release binary with full LTO:

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
blood build --release --lto full agy_cli.main -o target/agy-blood
```

2. Stage, validate, and swap into the Antigravity plugin directory:

```sh
./target/agy-blood install --replace \
  --target ~/.gemini/config/plugins/agy-blood \
  --backup-dir ~/.agy-blood/backups/plugin-prev-$(date +%Y%m%d-%H%M%S)
```

	`install` auto-discovers `plugin-assets/` next to the binary or repo root, builds the binary and all 3 JSON manifests inside `${target}.agy-install-stage`, and validates every manifest before moving the previous install to `--backup-dir`.

3. Start the daemon and verify the installed plugin:

```sh
~/.gemini/config/plugins/agy-blood/bin/agy-blood daemon start
~/.gemini/config/plugins/agy-blood/bin/agy-blood daemon status
~/.gemini/config/plugins/agy-blood/bin/agy-blood doctor
agy plugin validate ~/.gemini/config/plugins/agy-blood --strict --json
```

	Confirm `status: running`, `manifests: ok`, `db (...): ok (... wal=...)`, and `"findings": []`. Restart open `agy` sessions so updated `SKILL.md` and HTTP MCP manifests load cleanly.

## Manage the daemon and KV-cache keepalive

```sh
~/.gemini/config/plugins/agy-blood/bin/agy-blood daemon status --json
~/.gemini/config/plugins/agy-blood/bin/agy-blood daemon restart
~/.gemini/config/plugins/agy-blood/bin/agy-blood daemon stop

# Opt-in KV-cache TTL keepalive
~/.gemini/config/plugins/agy-blood/bin/agy-blood keepalive status
~/.gemini/config/plugins/agy-blood/bin/agy-blood keepalive enable <conv-id>
~/.gemini/config/plugins/agy-blood/bin/agy-blood keepalive disable <conv-id>
~/.gemini/config/plugins/agy-blood/bin/agy-blood keepalive warm <conv-id>
~/.gemini/config/plugins/agy-blood/bin/agy-blood keepalive register <conv-id>
```

	`daemon start` detaches via `setsid` (falling back to `nohup` if unavailable) and logs to `~/.agy-blood/daemon.log`. `daemon stop` is idempotent. Non-loopback `--host` binds require `--token` or `AGY_BLOOD_DAEMON_TOKEN`.

## Run as a `systemd --user` service (Linux)

On Linux with `systemd --user`, `scripts/install.sh` creates `~/.config/systemd/user/agy-blood.service` automatically (unless `--no-service` or `--binary-only` is passed; existing unit files are preserved):

```ini
[Unit]
Description=agy-blood local HTTP MCP and hook daemon
After=network.target

[Service]
Type=simple
ExecStart=%h/.local/bin/agy-blood daemon serve --host 127.0.0.1 --port 47891
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
```

Enable, inspect, restart, and read logs:

```sh
systemctl --user daemon-reload
systemctl --user enable --now agy-blood.service
systemctl --user status agy-blood.service --no-pager
systemctl --user restart agy-blood.service
journalctl --user -u agy-blood.service -n 50 --no-pager
```

On macOS or containers without `systemd --user`, use `agy-blood daemon start` instead.

## Switch MCP tool loading mode

Pass `--tool-loading lazy` (or set `AGY_BLOOD_TOOL_LOADING=lazy`) during install to keep `agy-blood_fast` tools behind `call_mcp_tool` instead of eager top-level tools:

```sh
./target/agy-blood install --replace \
  --tool-loading lazy \
  --target ~/.gemini/config/plugins/agy-blood \
  --backup-dir ~/.agy-blood/backups/plugin-prev-$(date +%Y%m%d-%H%M%S)
```

Use `--tool-loading fast-eager` to restore direct `mcp_agy-blood_fast_*` tools.

## Roll back to a saved backup

```sh
./target/agy-blood uninstall \
  --target ~/.gemini/config/plugins/agy-blood \
  --restore-backup ~/.agy-blood/backups/plugin-prev-<timestamp>
```

The command verifies `plugin.json` inside the backup and refuses to remove directories that do not belong to `agy-blood`.

## Audits and WAL maintenance

- Run `agy-blood audit cache` to summarize KV-cache usage across the newest Antigravity `1.6.4` `transcript.jsonl` (pass an explicit path to inspect another session).
- Run `agy-blood audit safety` to scan trailing `256 KiB` of up to 6 newest `cli-*.log` files under `~/.gemini/antigravity-cli/log/`.
- File-backed stores enable `PRAGMA wal_autocheckpoint = 200` and execute `PRAGMA wal_checkpoint(PASSIVE)` during `ctx_purge` and daily TTL maintenance. Run `agy-blood doctor` to inspect `PRAGMA integrity_check` and `-wal` size in KiB.

## Verification suites

```sh
bash scripts/check-gates.sh
blood test -k 'seeded' --seeds 0:64
python3 scripts/stress-test.py
python3 scripts/dogfood-e2e.py --suite all
# Optional historical parity suite against a Node agy-dart checkout:
python3 scripts/diff-parity.py --suite all --node-plugin <path-to-node-plugin>
```
