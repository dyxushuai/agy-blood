# Contributing to agy-blood

Follow these steps to set up a development checkout, verify changes, and submit pull requests.

## Prerequisites

- Blood `0.0.30` installed under `$HOME/.blood/bin/blood`.
- `clang`, `ld.lld`, and `ripgrep` (`rg`).
- Python `3.12` or newer for verification scripts and LLMEO checks.
- Node.js `22` or newer with `everystate` `0.4.13` for TLA+ model checking (optional for doc-only changes).

## Run local checks

Run every check below before opening a pull request. CI runs the same checks on pushed commits.

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
bash scripts/check-gates.sh
blood test -k 'seeded' --seeds 0:64
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/stress-test.py
TMP_ROOT="$(mktemp -d)"
./target/agy-blood install --target "$TMP_ROOT/plugin"
python3 scripts/dogfood-e2e.py --plugin-dir "$TMP_ROOT/plugin" --suite c
rm -rf "$TMP_ROOT"
for f in formal/*.tla; do everystate -deadlock -config "${f%.tla}.cfg" "$f"; done
python3 scripts/build_llms_txt.py --check
```

## Coding rules

- Keep every non-test `.blood` file at or below 720 lines.
- Run `bash scripts/verify-all.sh` before opening a pull request or cutting a release.
- Never use `.unwrap(` in production `.blood` files and never use `std.Unsafe` anywhere in the repo.
- Keep `provide {` restricted to `app/` and `*_tests.blood`.
- Keep `agy/core/package.blood` pure (`caps: []`).
- Use synthetic test fixtures only. Do not commit real credentials, personal transcripts, or hardcoded user home paths.
- Use straight ASCII punctuation in Markdown, metadata, and site files. Do not add em dashes or en dashes.
- Write Conventional Commit subjects in imperative English at 72 characters or fewer, for example `fix(hooks): preserve bypass state across read dedup`.

## Submit a pull request

1. Create a focused branch from `main`.
2. Make the smallest change that solves the issue and add a regression or seeded property test that fails on the old behavior.
3. Run the local check sequence above and confirm every command exits `0`.
4. Describe why the change is needed, how it works, and which commands you ran in the pull request body.

## Release checklist

1. Bump the version and date across all manifests, docs, metadata, and generated `llms*.txt` files:
   `python3 scripts/release.py --bump X.Y.Z`
2. Run all local verification checks (`check-gates.sh`, 64-seed property tests, `--release --lto full` build, `stress-test.py`, `dogfood-e2e.py --suite c` and `--suite e`, `everystate` specs and mutants, `scripts/release.py --check --tag vX.Y.Z`, `scripts/test_verify_content.py`, and `ruff`).
3. Commit and push to `main`, then verify both `CI` and `Pages` workflows succeed.
4. Create and push an annotated tag: `git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push origin vX.Y.Z`.
5. Wait for the `Release` workflow to publish `agy-blood-vX.Y.Z-linux-x86_64.tar.gz`, `agy-blood-vX.Y.Z-macos-arm64.tar.gz`, and `SHA256SUMS.txt`.
6. Upgrade the local binary, plugin directory (with backup), and daemon service, then verify `agy-blood doctor`, `agy plugin validate --strict`, and `dogfood-e2e.py --suite a`.
