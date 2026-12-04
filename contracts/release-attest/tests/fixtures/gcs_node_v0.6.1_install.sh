#!/usr/bin/env bash
set -euo pipefail

# ============================================================================
# RELEASE INSTALL SCRIPT
# ============================================================================
# Installs a genlayer-node release tarball (as produced by package.sh /
# `task node:package`) into a target directory, the same way production
# deploys it (testnet-infra ansible: extract --strip-components=1, genvm
# host finalize via the packaged setup.py, config via GENLAYERNODE_* env).
# After install the tree is ready for `genlayernode doctor` and
# `genlayernode run`.
#
# The tarball can be given explicitly (--tarball) or auto-discovered from a
# directory (--artifact-dir) by the release naming convention
# genlayer-node-<os>-<arch>-<version>.tar.gz for the requested platform.
#
# The installed configs/node/config.yaml gets its genvm.root_dir pointed at
# the genvm tree the tarball actually contains (the example config ships a
# fixed default that need not match the packaged genvm version). Everything
# else stays env-var driven (GENLAYERNODE_*) — this script does not template
# the config.
#
# Usage:
#   ./install.sh --install-dir <dir> (--tarball <file> | --artifact-dir <dir>) [OPTIONS]
#
# Options:
#   --install-dir <dir>    Target directory (required)
#   --tarball <file>       Release tarball to install
#   --artifact-dir <dir>   Directory to auto-discover the tarball in
#                          (by <os>-<arch>; exactly one match required)
#   --with-account         Create a throwaway account (account new --setup);
#                          requires NODE_PASSWORD (CI / smoke-test flows)
#   --skip-genvm-setup     Skip the genvm host finalize (setup.py)
#   --force                Wipe a non-empty install dir instead of failing
#   -h, --help             Show this help
#
# Environment Variables:
#   OS, ARCH        Target platform for tarball discovery (default: host,
#                   resolved like the taskfiles do)
#   NODE_PASSWORD   Keystore password (required with --with-account)
#   DEBUG_MODE      Enable debug logging (true/false)

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_NAME="$(basename "$0")"
DEBUG_MODE="${DEBUG_MODE:-false}"

PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
GIT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || true)
[[ -n "$GIT_ROOT" ]] && PROJECT_ROOT="$GIT_ROOT"
export PROJECT_ROOT

# This script is also published as a release asset beside the tarball, listed
# in the signed SHA256SUMS, and runs on validator servers with no checkout.
# Repo mode sources the shared helpers; the standalone copy defines minimal
# equivalents. The test is the helper files existing, not git: a published
# copy run from inside any unrelated repository would otherwise resolve
# PROJECT_ROOT there and fail on the missing helpers.
SCRIPT_SHARED_DIR="$PROJECT_ROOT/scripts/shared"
if [[ -f "$SCRIPT_SHARED_DIR/logger.sh" && -f "$SCRIPT_SHARED_DIR/utils.sh" ]]; then
    source "$SCRIPT_SHARED_DIR/logger.sh"
    source "$SCRIPT_SHARED_DIR/utils.sh"
else
    STANDALONE=true
    readonly SUCCESS=0
    readonly ERR_GENERAL=1
    _ts() { date '+%Y-%m-%d %H:%M:%S'; }
    log_info()    { echo -e "[$(_ts)] [INFO] $1" >&2; }
    log_success() { echo -e "[$(_ts)] [SUCCESS] $1" >&2; }
    log_warning() { echo -e "[$(_ts)] [WARNING] $1" >&2; }
    log_error()   { echo -e "[$(_ts)] [ERROR] $1" >&2; }
    log_debug()   { [[ "${DEBUG_MODE:-false}" == "true" ]] && echo -e "[$(_ts)] [DEBUG] $1" >&2 || true; }
    die()         { log_error "$1"; exit "${2:-$ERR_GENERAL}"; }
fi
STANDALONE="${STANDALONE:-false}"

readonly ERR_INVALID_ARGS=2
readonly ERR_MISSING_DEPS=3
readonly ERR_INSTALL=4
readonly ERR_VERIFY=5

# ============================================================================
# VALIDATION FUNCTIONS
# ============================================================================

check_dependencies() {
    local dep
    for dep in "$@"; do
        if ! command -v "$dep" &>/dev/null; then
            die "Required command not found: $dep" "$ERR_MISSING_DEPS"
        fi
    done
}

# ============================================================================
# CORE FUNCTIONS
# ============================================================================

# Resolve the tarball to install: an explicit --tarball wins; otherwise
# discover exactly one genlayer-node-<os>-<arch>-*.tar.gz in --artifact-dir.
# Zero or multiple matches fail loudly, listing what was found.
resolve_tarball() {
    if [[ -n "$TARBALL" ]]; then
        [[ -f "$TARBALL" ]] || die "Tarball not found: $TARBALL" "$ERR_INVALID_ARGS"
        return 0
    fi

    local os arch pattern
    local -a candidates=()

    # Repo mode delegates to the shared resolver; the standalone copy mirrors
    # its default mode (env-first, then uname) so discovery behaves the same.
    local resolver="$PROJECT_ROOT/taskfiles/common/scripts/resolve-platform.sh"
    if [[ -x "$resolver" ]]; then
        os="$("$resolver" os)"
        arch="$("$resolver" arch)"
    else
        os="${OS:-}"
        arch="${ARCH:-}"
        if [[ -z "$os" ]]; then
            case "$(uname -s)" in
                Linux*)  os="linux" ;;
                Darwin*) os="macos" ;;
                *)       os="unsupported" ;;
            esac
        fi
        if [[ -z "$arch" ]]; then
            case "$(uname -m)" in
                x86_64)        arch="amd64" ;;
                arm64|aarch64) arch="arm64" ;;
                *)             arch="unsupported" ;;
            esac
        fi
    fi
    pattern="genlayer-node-${os}-${arch}-*.tar.gz"

    while IFS= read -r -d '' file; do
        candidates+=("$file")
    done < <(find "$ARTIFACT_DIR" -maxdepth 1 -name "$pattern" -print0 2>/dev/null)

    if [[ ${#candidates[@]} -eq 0 ]]; then
        log_error "No tarball matching $pattern in $ARTIFACT_DIR — contents:"
        ls "$ARTIFACT_DIR" >&2 || true
        die "Tarball discovery failed" "$ERR_INVALID_ARGS"
    fi

    if [[ ${#candidates[@]} -gt 1 ]]; then
        log_error "Multiple tarballs match $pattern in $ARTIFACT_DIR — pass --tarball to disambiguate:"
        printf '  %s\n' "${candidates[@]}" >&2
        die "Tarball discovery ambiguous" "$ERR_INVALID_ARGS"
    fi

    TARBALL="${candidates[0]}"
    log_info "Discovered tarball: $TARBALL"
}

# Verify the tarball against the release's signed checksum file BEFORE
# extracting — extraction feeds setup.py, which the production deploy runs as
# root, so a tampered tarball must stop here, not surface later.
#
# The checksum file is genlayer-node_<version>_SHA256SUMS, expected next to
# the tarball (released beside it on both the GitHub Release and GCS).
# Outcomes:
#   file absent            -> warn loudly and continue (releases older than
#                             release signing have no checksum file, and a
#                             locally built tarball never does)
#   file present, matches  -> continue
#   file present, differs  -> stop
#   no entry for the file  -> stop (an unlisted tarball is not "missing", it
#                             is unaccounted for)
# If cosign is installed and the .sigstore.json bundle is present, the
# checksum file's signature is verified too — that is what proves the file
# itself came from this repository's release workflow.
verify_tarball() {
    local name dir version sums bundle
    name="$(basename "$TARBALL")"
    dir="$(cd "$(dirname "$TARBALL")" && pwd)"

    if [[ ! "$name" =~ -(v[0-9]+\.[0-9]+\.[0-9]+(-(rc|alpha)\.[0-9]+)?)\.tar\.gz$ ]]; then
        log_warning "Cannot derive a release version from '$name' — not a release-named tarball, skipping integrity verification"
        return 0
    fi
    version="${BASH_REMATCH[1]}"

    sums="$dir/genlayer-node_${version}_SHA256SUMS"
    bundle="$sums.sigstore.json"

    if [[ ! -f "$sums" ]]; then
        log_warning "UNVERIFIED INSTALL: no $(basename "$sums") next to the tarball."
        log_warning "Releases carry it beside the tarball (GitHub Release and GCS); download it to the same directory to enable verification. Releases older than release signing have none."
        return 0
    fi

    # The signature proves the checksum file came from this repository's
    # release workflow. Without it the checksum still catches corruption and
    # any tamper that did not also rewrite the checksum file.
    if [[ -f "$bundle" ]] && command -v cosign &>/dev/null; then
        if ! cosign verify-blob \
            --bundle "$bundle" \
            --certificate-identity-regexp '^https://github\.com/genlayerlabs/genlayer-node/\.github/workflows/release-package\.yml@refs/heads/v[0-9]+\.[0-9]+$' \
            --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
            "$sums" >/dev/null 2>&1; then
            die "Signature verification FAILED for $(basename "$sums") — the checksum file was not produced by the genlayer-node release workflow. Do not install this tarball." "$ERR_VERIFY"
        fi
        log_info "Signature OK: $(basename "$sums") was produced by the release workflow"
    elif [[ -f "$bundle" ]]; then
        log_warning "cosign is not installed — the checksum file's signature was NOT verified (checksum check only). Install cosign to verify provenance."
    else
        log_warning "No $(basename "$bundle") next to the checksum file — signature NOT verified (checksum check only)"
    fi

    local expected actual sha_tool
    # `|| true`: under set -euo pipefail a no-match grep would kill the script
    # with a bare exit 1 instead of reaching the explicit die below.
    expected="$(grep -F "  $name" "$sums" | awk '{print $1}' | head -1 || true)"
    if [[ -z "$expected" ]]; then
        die "$(basename "$sums") has no entry for $name — refusing to install an unlisted tarball" "$ERR_VERIFY"
    fi

    # Stock macOS has shasum but no sha256sum; both compute the same digest.
    if command -v sha256sum &>/dev/null; then
        sha_tool="sha256sum"
        actual="$(sha256sum "$TARBALL" | awk '{print $1}')"
    else
        sha_tool="shasum -a 256"
        actual="$(shasum -a 256 "$TARBALL" | awk '{print $1}')"
    fi

    if [[ "$actual" != "$expected" ]]; then
        log_error "Checksum mismatch for $name ($sha_tool):"
        log_error "  expected: $expected"
        log_error "  actual:   $actual"
        die "The tarball does not match the release's signed checksums. Do not install it — re-download, and report it if the mismatch persists." "$ERR_VERIFY"
    fi

    log_info "Checksum OK: $name matches $(basename "$sums")"
}

prepare_install_dir() {
    if [[ -d "$INSTALL_DIR" ]] && [[ -n "$(ls -A "$INSTALL_DIR" 2>/dev/null)" ]]; then
        if [[ "$FORCE" != "true" ]]; then
            die "Install dir $INSTALL_DIR is not empty (use --force to wipe it)" "$ERR_INSTALL"
        fi
        log_warning "Wiping non-empty install dir: $INSTALL_DIR"
        rm -rf "$INSTALL_DIR"
    fi

    mkdir -p "$INSTALL_DIR"
}

extract_tarball() {
    log_info "Extracting $TARBALL into $INSTALL_DIR (strip-components=1)"
    tar -xzf "$TARBALL" -C "$INSTALL_DIR" --strip-components=1
    [[ -x "$INSTALL_DIR/bin/genlayernode" ]] || die "Extracted tree has no bin/genlayernode — is $TARBALL a release tarball?" "$ERR_INSTALL"
}

# The packaged genvm tree lives at opt/genvm/<version>; exactly one version
# dir is expected in a release tarball.
locate_genvm_dir() {
    local -a genvm_dirs=()

    while IFS= read -r -d '' dir; do
        genvm_dirs+=("$dir")
    done < <(find "$INSTALL_DIR/opt/genvm" -mindepth 1 -maxdepth 1 -type d -print0 2>/dev/null)

    [[ ${#genvm_dirs[@]} -eq 1 ]] || die "Expected exactly one genvm tree under $INSTALL_DIR/opt/genvm, found ${#genvm_dirs[@]}" "$ERR_INSTALL"

    GENVM_DIR="${genvm_dirs[0]}"
    GENVM_VERSION="$(basename "$GENVM_DIR")"
    log_info "Packaged genvm tree: opt/genvm/$GENVM_VERSION"
}

# Point the installed config at the genvm tree this tarball actually ships.
# The path is relative to the install root because the node resolves it from
# its working directory (production runs with WorkingDirectory=<install dir>).
configure_genvm_root_dir() {
    local config_file="$INSTALL_DIR/configs/node/config.yaml" target="$GENVM_VERSION"

    # A package with opt/genvm/current -> <version> keeps the fixed path that
    # its config and the docs use; an older one gets its versioned tree.
    if [[ -L "$INSTALL_DIR/opt/genvm/current" && "$(readlink "$INSTALL_DIR/opt/genvm/current")" == "$GENVM_VERSION" ]]; then
        target="current"
    fi

    [[ -f "$config_file" ]] || die "Installed tree has no configs/node/config.yaml" "$ERR_INSTALL"

    # yq when available (the repo flow); otherwise python3, which the install
    # already requires for setup.py — a fresh validator server has no yq. The
    # fallback edits the one root_dir line by regex, not YAML parsing, so it
    # refuses anything but exactly one match rather than guessing.
    if command -v yq &>/dev/null; then
        yq -i ".genvm.root_dir = \"./opt/genvm/$target\"" "$config_file"
    elif command -v python3 &>/dev/null; then
        python3 - "$config_file" "$target" <<'PYEOF' || die "Failed to set genvm.root_dir in configs/node/config.yaml — edit it manually to ./opt/genvm/<version>" "$ERR_INSTALL"
import re
import sys

path, version = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    src = f.read()

pattern = re.compile(r"(?m)^(\s*)root_dir:[^\n]*$")
matches = pattern.findall(src)
if len(matches) != 1:
    sys.exit(f"expected exactly one root_dir key, found {len(matches)}")

src = pattern.sub(lambda m: f"{m.group(1)}root_dir: ./opt/genvm/{version}", src, count=1)
with open(path, "w", encoding="utf-8") as f:
    f.write(src)
PYEOF
    else
        die "Neither yq nor python3 found — one of them is required to point genvm.root_dir at the packaged tree" "$ERR_MISSING_DEPS"
    fi

    log_info "Set genvm.root_dir = ./opt/genvm/$target in configs/node/config.yaml"
}

# Host finalize of the packaged genvm tree — the packaged post-install
# (renamed setup.py) patches the binaries' embedded ELF interpreter to this
# install's absolute path and verifies runners; then the node warms the
# precompile cache (`genlayernode doctor precompile`, the node start's own code),
# which writes the completion record of each executor cache. setup.py does not
# precompile: without the record the node's first start would compile it again.
# It MUST run in the final install location: the interpreter path it writes
# is absolute, so moving the tree afterwards leaves it dangling and every
# genvm exec fails ENOENT until setup.py is re-run in the new location.
run_genvm_setup() {
    if [[ "$SKIP_GENVM_SETUP" == "true" ]]; then
        log_warning "Skipping genvm host finalize (--skip-genvm-setup)"
        return 0
    fi

    check_dependencies "python3"

    # setup.py may download the executor with Python's urllib; the python.org
    # macOS build ships no default CA bundle, so point it at the system one
    # (same gap download_genvm.sh handles — keyed on the HOST running python).
    if [[ "$(uname -s)" == "Darwin" && -z "${SSL_CERT_FILE:-}" && -f /etc/ssl/cert.pem ]]; then
        export SSL_CERT_FILE=/etc/ssl/cert.pem
        log_debug "macOS: using system CA bundle for setup.py (SSL_CERT_FILE=$SSL_CERT_FILE)"
    fi

    log_info "Running genvm host finalize: opt/genvm/$GENVM_VERSION/bin/setup.py"
    if ! python3 "$GENVM_DIR/bin/setup.py" --precompile false; then
        die "genvm setup.py failed for $GENVM_DIR" "$ERR_INSTALL"
    fi

    log_info "Precompiling genvm for this host: bin/genlayernode doctor precompile"
    if ! "$INSTALL_DIR/bin/genlayernode" doctor precompile --genvm-root "$GENVM_DIR"; then
        die "genvm precompile failed for $GENVM_DIR" "$ERR_INSTALL"
    fi
}

# Throwaway keystore for CI / smoke-test flows. Production imports a real
# operator key instead (testnet-infra: account import) — out of scope here.
create_account() {
    if [[ "$WITH_ACCOUNT" != "true" ]]; then
        return 0
    fi

    [[ -n "${NODE_PASSWORD:-}" ]] || die "--with-account requires NODE_PASSWORD to be set" "$ERR_INVALID_ARGS"

    log_info "Creating account (account new --setup)"
    (cd "$INSTALL_DIR" && ./bin/genlayernode account new --setup --password "$NODE_PASSWORD" --quiet)
}

# ============================================================================
# MAIN FUNCTION
# ============================================================================

show_usage() {
    cat <<EOF
Usage:
  $SCRIPT_NAME --install-dir <dir> (--tarball <file> | --artifact-dir <dir>) [OPTIONS]

Options:
  --install-dir <dir>    Target directory (required)
  --tarball <file>       Release tarball to install
  --artifact-dir <dir>   Auto-discover genlayer-node-<os>-<arch>-*.tar.gz here
  --with-account         Create a throwaway account (requires NODE_PASSWORD)
  --skip-genvm-setup     Skip the genvm host finalize (setup.py)
  --force                Wipe a non-empty install dir instead of failing
  -h, --help             Show this help

Environment Variables:
  OS, ARCH        Target platform for discovery (default: host)
  NODE_PASSWORD   Keystore password (required with --with-account)
EOF
}

TARBALL=""
ARTIFACT_DIR=""
INSTALL_DIR=""
WITH_ACCOUNT=false
SKIP_GENVM_SETUP=false
FORCE=false
GENVM_DIR=""
GENVM_VERSION=""

parse_arguments() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --install-dir) INSTALL_DIR="$2"; shift 2 ;;
            --tarball) TARBALL="$2"; shift 2 ;;
            --artifact-dir) ARTIFACT_DIR="$2"; shift 2 ;;
            --with-account) WITH_ACCOUNT=true; shift ;;
            --skip-genvm-setup) SKIP_GENVM_SETUP=true; shift ;;
            --force) FORCE=true; shift ;;
            --debug) DEBUG_MODE=true; shift ;;
            -h|--help) show_usage; exit "$SUCCESS" ;;
            *) die "Unknown option: $1" "$ERR_INVALID_ARGS" ;;
        esac
    done

    [[ -n "$INSTALL_DIR" ]] || die "--install-dir is required" "$ERR_INVALID_ARGS"

    if [[ -n "$TARBALL" && -n "$ARTIFACT_DIR" ]]; then
        die "--tarball and --artifact-dir are mutually exclusive" "$ERR_INVALID_ARGS"
    fi

    if [[ -z "$TARBALL" ]]; then
        [[ -n "$ARTIFACT_DIR" ]] || die "One of --tarball or --artifact-dir is required" "$ERR_INVALID_ARGS"
        [[ -d "$ARTIFACT_DIR" ]] || die "Artifact dir not found: $ARTIFACT_DIR" "$ERR_INVALID_ARGS"
    fi
}

main() {
    parse_arguments "$@"
    # yq is NOT a hard dependency: configure_genvm_root_dir falls back to
    # python3, so the published standalone copy runs on a fresh server.
    check_dependencies "tar"

    resolve_tarball
    verify_tarball
    prepare_install_dir
    extract_tarball
    locate_genvm_dir
    configure_genvm_root_dir
    run_genvm_setup
    create_account

    log_success "Installed into $INSTALL_DIR"
    log_info "Next: (cd $INSTALL_DIR && ./bin/genlayernode doctor --config configs/node/config.yaml)"
}

main "$@"
