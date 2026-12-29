#!/usr/bin/env bash
# Blood emits Darwin LLVM IR. Link, strip, and ad-hoc sign against Zig's libSystem stub with LLD.
set -euo pipefail

out="${1:-target/agy-blood}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

zig_lib_dir="$(zig env 2>/dev/null | sed -nE 's/.*("lib_dir"[[:space:]]*:[[:space:]]*|\.lib_dir[[:space:]]*=[[:space:]]*)"([^"]+)".*/\2/p' | head -n 1 || true)"
if [ -n "$zig_lib_dir" ] && [ -s "$zig_lib_dir/libc/darwin/libSystem.tbd" ]; then
  stub="$zig_lib_dir/libc/darwin/libSystem.tbd"
else
  stub="$(dirname "$(realpath "$(command -v zig)")")/lib/libc/darwin/libSystem.tbd"
fi
test -s "$stub"

ln -s "$stub" "$tmp/libSystem.tbd"
cat > "$tmp/clang-macos" <<'CLANG'
#!/usr/bin/env bash
if [[ $1 == @* ]]; then
  # Strip debug (-S) and local symbols (-x) at link time before writing LC_CODE_SIGNATURE.
  # Never run strip post-link: that invalidates Apple Silicon ad-hoc page hashes.
  exec clang -fuse-ld=lld -Wl,-Z -Wl,-S -Wl,-x -Wl,-adhoc_codesign -L"$(dirname "$0")" "$@"
fi
exec clang "$@"
CLANG
chmod +x "$tmp/clang-macos"

mkdir -p "$(dirname "$out")"
BLOOD_CC="$tmp/clang-macos" blood build --target macos-arm64 --release --lto full agy_cli.main -o "$out"
chmod 0755 "$out"

file "$out" | grep -F 'Mach-O 64-bit arm64 executable'
headers="$(llvm-objdump --macho --private-headers "$out")"
printf '%s\n' "$headers" | grep -Eq '^[[:space:]]*minos 15\.0(\.0)?$'
printf '%s\n' "$headers" | grep -Fq 'cmd LC_CODE_SIGNATURE'

sig_block="$(printf '%s\n' "$headers" | awk '
  /cmd LC_CODE_SIGNATURE/ { show=1; count=0 }
  show { print; count++; if (count >= 4) exit }
')"
printf '%s\n' "$sig_block"
datasize="$(printf '%s\n' "$sig_block" | awk '$1 == "datasize" { print $2; exit }')"
if [ -z "$datasize" ] || ! [ "$datasize" -gt 0 ] 2>/dev/null; then
  echo "error: invalid or zero LC_CODE_SIGNATURE datasize: '${datasize:-}'" >&2
  exit 1
fi

dylibs="$(llvm-objdump --macho --dylibs-used "$out")"
printf '%s\n' "$dylibs"
unexpected_dylibs="$(printf '%s\n' "$dylibs" | tail -n +2 | sed 's/^[[:space:]]*//' | grep -v '^$' | grep -v '^/usr/lib/libSystem\.B\.dylib ' || true)"
if [ -n "$unexpected_dylibs" ]; then
  echo "error: unexpected dynamic library dependencies:" >&2
  printf '%s\n' "$unexpected_dylibs" >&2
  exit 1
fi
printf '%s\n' "$dylibs" | tail -n +2 | sed 's/^[[:space:]]*//' | grep -q '^/usr/lib/libSystem\.B\.dylib '
