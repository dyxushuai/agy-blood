#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=scripts/blood-toolchain.env
. "${SCRIPT_DIR}/blood-toolchain.env"

BLOOD_VER="${BLOOD_VER:-${BLOOD_VERSION}}"

if [ -z "${PLATFORM:-}" ]; then
  case "$(uname -sm)" in
    "Linux x86_64") PLATFORM="linux-x86_64" ;;
    "Linux aarch64"|"Linux arm64") PLATFORM="linux-arm64" ;;
    "Darwin arm64") PLATFORM="macos-arm64" ;;
    *)
      echo "error: unsupported platform '$(uname -sm)'" >&2
      exit 1
      ;;
  esac
fi

if [ -z "${BLOOD_SHA:-}" ]; then
  case "${PLATFORM}" in
    linux-x86_64) BLOOD_SHA="${BLOOD_SHA_LINUX_X86_64}" ;;
    linux-arm64) BLOOD_SHA="${BLOOD_SHA_LINUX_ARM64}" ;;
    macos-arm64) BLOOD_SHA="${BLOOD_SHA_MACOS_ARM64}" ;;
    *)
      echo "error: no pinned SHA-256 for PLATFORM='${PLATFORM}'" >&2
      exit 1
      ;;
  esac
fi

BLOOD_DIR="$HOME/.blood/toolchains/v${BLOOD_VER}"
if [ ! -x "${BLOOD_DIR}/blood" ]; then
  mkdir -p "${BLOOD_DIR}"
  ARCHIVE="$(mktemp)"
  TMP_DIR="$(mktemp -d)"
  trap 'rm -f "${ARCHIVE}"; rm -rf "${TMP_DIR}"' EXIT
  curl -fsSL "https://github.com/anomalyco/blood/releases/download/v${BLOOD_VER}/blood-${BLOOD_VER}-${PLATFORM}.tar.gz" -o "${ARCHIVE}"
  if command -v sha256sum >/dev/null 2>&1; then
    echo "${BLOOD_SHA}  ${ARCHIVE}" | sha256sum -c -
  else
    echo "${BLOOD_SHA}  ${ARCHIVE}" | shasum -a 256 -c -
  fi
  tar -xzf "${ARCHIVE}" -C "${TMP_DIR}"
  SRC_DIR="${TMP_DIR}"
  if [ ! -x "${SRC_DIR}/blood" ]; then
    SRC_DIR="$(dirname "$(find "${TMP_DIR}" -maxdepth 2 -type f -name blood | head -n 1)")"
  fi
  cp -a "${SRC_DIR}/." "${BLOOD_DIR}/"
fi
mkdir -p "$HOME/.blood/bin"
ln -sfn "${BLOOD_DIR}" "$HOME/.blood/default"
ln -sfn "../default/blood" "$HOME/.blood/bin/blood"
if [ -n "${GITHUB_PATH:-}" ]; then
  echo "$HOME/.blood/bin" >> "$GITHUB_PATH"
fi
"$HOME/.blood/bin/blood" --version
