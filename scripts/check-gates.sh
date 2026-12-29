#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.blood/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "[gate] 1/6 checking line cap (<= 720 lines) on non-test .blood files"
BAD_LOC=0
while IFS= read -r -d '' f; do
  lines=$(wc -l < "$f" | tr -d ' ')
  if [ "$lines" -gt 720 ]; then
    echo "FAIL: $f has $lines lines (max 720)"
    BAD_LOC=1
  fi
done < <(find agy app -name '*.blood' ! -name '*_tests.blood' -print0)
if [ "$BAD_LOC" -ne 0 ]; then exit 1; fi

echo "[gate] 2/6 checking banned .unwrap( in production .blood files"
if rg -n '\.unwrap\(' agy app --glob '*.blood' --glob '!*_tests.blood'; then
  echo "FAIL: .unwrap( found in production code"
  exit 1
fi

echo "[gate] 3/6 checking banned std.Unsafe across all .blood files"
if rg -n 'std\.Unsafe' agy app --glob '*.blood'; then
  echo "FAIL: std.Unsafe found"
  exit 1
fi

echo "[gate] 4/6 checking provide { restriction (only app/ and *_tests.blood)"
if rg -n 'provide\s*\{' agy --glob '*.blood' --glob '!*_tests.blood'; then
  echo "FAIL: provide { found outside app/ and *_tests.blood"
  exit 1
fi

echo "[gate] 5/6 checking agy/core stays pure (caps: [], no direct ffi:)"
if ! rg -q '^\s*caps:\s*\[\]\s*$' agy/core/package.blood; then
  echo "FAIL: agy/core/package.blood must declare caps: []"
  exit 1
fi
if rg -q '^\s*ffi\s*:' agy/core/package.blood; then
  echo "FAIL: agy/core/package.blood must not declare direct ffi:"
  exit 1
fi

echo "[gate] 6/6 running blood check, blood lint, and blood test"
blood check
blood lint agy app
blood test
echo "[gate] PASS"
