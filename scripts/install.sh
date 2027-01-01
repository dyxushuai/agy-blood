#!/bin/sh
set -eu

REPO="dyxushuai/agy-blood"
VERSION=""
PREFIX="${HOME}/.local/bin"
TARGET="${HOME}/.gemini/config/plugins/agy-blood"
BACKUP_DIR=""
TOOL_LOADING=""
PORT="47891"
NO_SERVICE=0
BINARY_ONLY=0
DRY_RUN=0
TMP=""

usage() {
    cat <<'EOF'
Install prebuilt agy-blood binary and Antigravity plugin for Linux x86_64 and macOS arm64.
Usage: install.sh [options]
  --version vX.Y.Z        Release tag to install (default: latest GitHub release)
  --prefix DIR            Binary destination directory (default: ~/.local/bin)
  --target DIR            Antigravity plugin directory (default: ~/.gemini/config/plugins/agy-blood)
  --backup-dir DIR        Backup path when replacing an existing plugin install
  --tool-loading MODE     MCP tool loading mode (fast-eager or lazy)
  --port PORT             Daemon TCP port on 127.0.0.1 (default: 47891)
  --no-service            Skip configuring systemd --user service or starting the daemon
  --binary-only           Install only the agy-blood binary into --prefix
  --dry-run               Print resolved URLs and destinations without changing disk
  --help, -h              Show this help message
EOF
}

cleanup() {
    [ -n "${TMP}" ] && [ -d "${TMP}" ] && rm -rf "${TMP}" || true
}

print_source_guidance() {
    cat >&2 <<EOF
Prebuilt binaries are published for Linux x86_64 and macOS arm64 (Apple Silicon).
To build from source with Blood 0.0.30:
  git clone https://github.com/${REPO}.git && cd agy-blood
  export PATH="\$HOME/.blood/bin:\$PATH"
  blood pkg fetch
  blood build --release --lto full agy_cli.main -o target/agy-blood
  ./target/agy-blood install --replace --target "${TARGET}" --backup-dir ~/.agy-blood/backups/plugin-prev --repo-root "\$(pwd)"
EOF
}

validate_version() {
    case "$1" in
        v[0-9]*) ;;
        *) echo "error: version must match v<version> (got '$1')" >&2; exit 1 ;;
    esac
    case "$1" in
        *[!0-9A-Za-z._-]*) echo "error: invalid characters in version '$1'" >&2; exit 1 ;;
    esac
}

validate_archive_members() {
    archive_path="$1"
    members="$(tar -tzf "${archive_path}")"
    if [ -z "${members}" ]; then
        echo "error: archive is empty" >&2
        exit 1
    fi
    printf '%s\n' "${members}" | while IFS= read -r entry; do
        case "${entry}" in
            /*|../*|*/../*|*/..|..)
                echo "error: unsafe archive member path '${entry}'" >&2
                exit 1
                ;;
        esac
    done
    # Reject symlinks/hardlinks/devices/fifos via verbose listing.
    if tar -tvzf "${archive_path}" | awk 'substr($1,1,1) !~ /^[-d]$/ { print; found=1 } END { exit(found ? 0 : 1) }'; then
        echo "error: archive contains non-regular member" >&2
        exit 1
    fi
}

verify_sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum -c -
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 -c -
    else
        echo "error: neither sha256sum nor shasum is available" >&2
        exit 1
    fi
}

fetch_latest_version() {
    api_url="https://api.github.com/repos/${REPO}/releases/latest"
    json="$(curl -fsSL -H "Accept: application/vnd.github+json" "${api_url}")"
    ver="$(printf '%s\n' "${json}" | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
    if [ -z "${ver}" ]; then
        echo "error: failed to resolve latest release from ${api_url}; pass --version vX.Y.Z" >&2
        exit 1
    fi
    printf '%s\n' "${ver}"
}

validate_port() {
    case "$1" in
        ''|*[!0-9]*) echo "error: --port must be an integer 1..65535 (got '$1')" >&2; exit 1 ;;
    esac
    if [ "$1" -lt 1 ] || [ "$1" -gt 65535 ]; then
        echo "error: --port must be in range 1..65535 (got '$1')" >&2
        exit 1
    fi
}

setup_service() {
    if [ "${NO_SERVICE}" -eq 1 ]; then
        echo "Skipped service setup (--no-service)."
        return 0
    fi
    unit_dir="${HOME}/.config/systemd/user"
    unit_file="${unit_dir}/agy-blood.service"
    if [ "${OS}" = "Linux" ] && command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
        if [ -f "${unit_file}" ]; then
            echo "Keeping existing ${unit_file}"
            systemctl --user is-active --quiet agy-blood.service && systemctl --user restart agy-blood.service || systemctl --user start agy-blood.service
        else
            mkdir -p "${unit_dir}"
            cat > "${unit_file}" <<EOF
[Unit]
Description=agy-blood local HTTP MCP and hook daemon
After=network.target

[Service]
Type=simple
ExecStart=${PREFIX}/agy-blood daemon serve --host 127.0.0.1 --port ${PORT}
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF
            systemctl --user daemon-reload
            systemctl --user enable --now agy-blood.service
        fi
    else
        "${TARGET}/bin/agy-blood" daemon restart --port "${PORT}"
    fi
    if command -v curl >/dev/null 2>&1; then
        healthy=0
        i=0
        while [ "${i}" -lt 20 ]; do
            if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
                healthy=1
                break
            fi
            sleep 0.25
            i=$((i + 1))
        done
        if [ "${healthy}" -eq 1 ]; then
            echo "Health OK: http://127.0.0.1:${PORT}/health"
        else
            echo "error: /health did not become ready at http://127.0.0.1:${PORT}/health" >&2
            exit 1
        fi
    fi
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --version)
            [ "$#" -ge 2 ] || { echo "error: --version requires a value" >&2; exit 1; }
            VERSION="$2"; shift 2 ;;
        --version=*) VERSION="${1#--version=}"; shift ;;
        --prefix)
            [ "$#" -ge 2 ] || { echo "error: --prefix requires a value" >&2; exit 1; }
            PREFIX="$2"; shift 2 ;;
        --prefix=*) PREFIX="${1#--prefix=}"; shift ;;
        --target)
            [ "$#" -ge 2 ] || { echo "error: --target requires a value" >&2; exit 1; }
            TARGET="$2"; shift 2 ;;
        --target=*) TARGET="${1#--target=}"; shift ;;
        --backup-dir)
            [ "$#" -ge 2 ] || { echo "error: --backup-dir requires a value" >&2; exit 1; }
            BACKUP_DIR="$2"; shift 2 ;;
        --backup-dir=*) BACKUP_DIR="${1#--backup-dir=}"; shift ;;
        --tool-loading)
            [ "$#" -ge 2 ] || { echo "error: --tool-loading requires a value" >&2; exit 1; }
            TOOL_LOADING="$2"; shift 2 ;;
        --tool-loading=*) TOOL_LOADING="${1#--tool-loading=}"; shift ;;
        --port)
            [ "$#" -ge 2 ] || { echo "error: --port requires a value" >&2; exit 1; }
            PORT="$2"; shift 2 ;;
        --port=*) PORT="${1#--port=}"; shift ;;
        --no-service) NO_SERVICE=1; shift ;;
        --binary-only) BINARY_ONLY=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "error: unknown option '$1'" >&2; usage >&2; exit 1 ;;
    esac
done

validate_port "${PORT}"

if [ -n "${TOOL_LOADING}" ]; then
    case "${TOOL_LOADING}" in
        fast-eager|lazy) ;;
        *) echo "error: --tool-loading must be fast-eager or lazy (got '${TOOL_LOADING}')" >&2; exit 1 ;;
    esac
fi

OS="$(uname -s)"
ARCH="$(uname -m)"
case "${OS} ${ARCH}" in
    "Linux x86_64") PLATFORM="linux-x86_64" ;;
    "Darwin arm64") PLATFORM="macos-arm64" ;;
    *)
        echo "error: unsupported platform: ${OS} ${ARCH}" >&2
        print_source_guidance
        exit 1
        ;;
esac

[ -n "${VERSION}" ] || VERSION="$(fetch_latest_version)"
validate_version "${VERSION}"

TARBALL="agy-blood-${VERSION}-${PLATFORM}.tar.gz"
BASE_URL="https://github.com/${REPO}/releases/download/${VERSION}"
TARBALL_URL="${BASE_URL}/${TARBALL}"
SUMS_URL="${BASE_URL}/SHA256SUMS.txt"

if [ -z "${BACKUP_DIR}" ]; then
    BACKUP_DIR="${HOME}/.agy-blood/backups/plugin-prev-$(date +%Y%m%d-%H%M%S)"
fi

if [ "${DRY_RUN}" -eq 1 ]; then
    SERVICE_PLAN="skipped"
    if [ "${BINARY_ONLY}" -eq 0 ] && [ "${NO_SERVICE}" -eq 0 ]; then
        if [ "${OS}" = "Linux" ]; then
            SERVICE_PLAN="${HOME}/.config/systemd/user/agy-blood.service"
        else
            SERVICE_PLAN="daemon start"
        fi
    fi
    printf 'version: %s\nplatform: %s %s\narchive: %s\nchecksums: %s\nbinary: %s/agy-blood\nport: %s\nservice: %s\n' \
        "${VERSION}" "${OS}" "${ARCH}" "${TARBALL_URL}" "${SUMS_URL}" "${PREFIX}" "${PORT}" "${SERVICE_PLAN}"
    if [ "${BINARY_ONLY}" -eq 0 ]; then
        printf 'plugin_target: %s\nbackup_dir: %s\n' "${TARGET}" "${BACKUP_DIR}"
        [ -n "${TOOL_LOADING}" ] && printf 'tool_loading: %s\n' "${TOOL_LOADING}"
    fi
    exit 0
fi

TMP="$(mktemp -d)"
trap cleanup EXIT HUP INT TERM

curl -fsSL --proto '=https' "${TARBALL_URL}" -o "${TMP}/${TARBALL}"
curl -fsSL --proto '=https' "${SUMS_URL}" -o "${TMP}/SHA256SUMS.txt"

SUM_LINE="$(awk -v f="${TARBALL}" '$2 == f || $2 == "*"f { print; exit }' "${TMP}/SHA256SUMS.txt")"
if [ -z "${SUM_LINE}" ]; then
    echo "error: checksum entry for ${TARBALL} missing from SHA256SUMS.txt" >&2
    exit 1
fi
(cd "${TMP}" && printf '%s\n' "${SUM_LINE}" | verify_sha256)

validate_archive_members "${TMP}/${TARBALL}"
tar -xzf "${TMP}/${TARBALL}" -C "${TMP}"
[ -f "${TMP}/agy-blood" ] || { echo "error: archive missing expected binary 'agy-blood'" >&2; exit 1; }
[ -d "${TMP}/plugin-assets" ] || { echo "error: archive missing expected 'plugin-assets/'" >&2; exit 1; }

chmod 0755 "${TMP}/agy-blood"
"${TMP}/agy-blood" --version

mkdir -p "${PREFIX}"
install -m 0755 "${TMP}/agy-blood" "${PREFIX}/agy-blood.new"
mv -f "${PREFIX}/agy-blood.new" "${PREFIX}/agy-blood"

if [ "${BINARY_ONLY}" -eq 1 ]; then
    echo "Installed agy-blood binary to ${PREFIX}/agy-blood"
    exit 0
fi

set -- install --target "${TARGET}" --repo-root "${TMP}" --daemon-url "http://127.0.0.1:${PORT}"
if [ -e "${TARGET}" ]; then
    set -- "$@" --replace --backup-dir "${BACKUP_DIR}"
fi
if [ -n "${TOOL_LOADING}" ]; then
    set -- "$@" --tool-loading "${TOOL_LOADING}"
fi

"${TMP}/agy-blood" "$@"
setup_service
"${TARGET}/bin/agy-blood" doctor --target "${TARGET}" --port "${PORT}"
