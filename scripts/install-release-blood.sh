#!/usr/bin/env bash
set -euo pipefail
BLOOD_VER="0.0.26"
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
echo "$HOME/.blood/bin" >> "$GITHUB_PATH"
"$HOME/.blood/bin/blood" --version
