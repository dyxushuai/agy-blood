#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.blood/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

bash scripts/check-gates.sh
blood test -k 'seeded' --seeds 0:64
blood build --release --lto full agy_cli.main -o target/agy-blood
python3 scripts/stress-test.py

TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT
./target/agy-blood install --target "$TMP_ROOT/plugin" --repo-root "$PWD"
python3 scripts/dogfood-e2e.py --plugin-dir "$TMP_ROOT/plugin" --suite c
python3 scripts/dogfood-e2e.py --plugin-dir "$TMP_ROOT/plugin" --suite e

if command -v everystate >/dev/null 2>&1; then
  for f in formal/*.tla; do
    everystate -deadlock -config "${f%.tla}.cfg" "$f"
    echo "SPEC $f EXIT=0"
  done
  for f in formal/mutants/*.tla; do
    set +e
    everystate -deadlock -config "${f%.tla}.cfg" "$f"
    rc=$?
    set -e
    echo "MUTANT $f EXIT=$rc"
    if [ "$rc" -ne 12 ]; then
      echo "FAIL: expected EXIT=12 for mutant $f, got $rc"
      exit 1
    fi
  done
else
  echo "SKIP: everystate not installed locally"
fi

python3 -B -c "import ast, pathlib, sys; [ast.parse(pathlib.Path(p).read_text(encoding='utf-8'), filename=p) for p in sys.argv[1:]]" scripts/*.py plugin-assets/skills/agy-blood/examples/ctx_trace_summary.py
if command -v ruff >/dev/null 2>&1; then
  ruff check --select E9,F,B scripts plugin-assets/skills/agy-blood/examples/ctx_trace_summary.py
else
  uvx ruff check --select E9,F,B scripts plugin-assets/skills/agy-blood/examples/ctx_trace_summary.py
fi
python3 scripts/release.py --check
python3 scripts/test_verify_content.py
echo "[verify-all] PASS"
