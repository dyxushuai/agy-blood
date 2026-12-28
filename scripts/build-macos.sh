#!/usr/bin/env bash
# Blood emits Darwin LLVM IR. Link it against Zig's libSystem stub with LLD.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
stub=$(dirname "$(realpath "$(command -v zig)")")/lib/libc/darwin/libSystem.tbd
test -s "$stub"
ln -s "$stub" "$tmp/libSystem.tbd"
cat > "$tmp/clang-macos" <<'CLANG'
#!/usr/bin/env bash
if [[ $1 == @* ]]; then
  exec clang -fuse-ld=lld -Wl,-Z -L"$(dirname "$0")" "$@"
fi
exec clang "$@"
CLANG
chmod +x "$tmp/clang-macos"
mkdir -p target
BLOOD_CC="$tmp/clang-macos" blood build --target macos-arm64 --release --lto full agy_cli.main -o target/agy-blood
file target/agy-blood | grep -F 'Mach-O 64-bit arm64 executable'
llvm-objdump --macho --private-headers target/agy-blood | grep -E '^[[:space:]]*minos 15\.0(\.0)?$'
llvm-objdump --macho --dylibs-used target/agy-blood
