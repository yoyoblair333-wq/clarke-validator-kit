#!/usr/bin/env bash
# course-check.sh - read-only progress check for the course
# "Your first Clarke validator in an afternoon" (docs/clarke-validator-course).
#
# Usage: sudo bash course-check.sh [--module N[,N...]] [--offline] [--install-dir DIR] [--no-doctor]
#
# It changes nothing on the server. It never starts, stops, installs or edits anything,
# and it never opens node.env, a keystore, a password file or the ntfy topic file
# (it only asks for their size and permissions). Where the kit's glv-doctor already has
# a check, it runs glv-doctor --json and reads the result. Its one write is a temporary
# HOME folder for the single `genlayer` CLI read in module 4 (the CLI creates and chmods
# ~/.genlayer on every start); the folder is deleted on exit, and --offline skips it.
#
# Exit code: 0 if no selected module fails, 1 if one does, 2 on a usage error.
#
# For the lab and the tests:
#   COURSE_GENVM_BIN  check this GenVM binary's interpreter instead of the installed one
#   COURSE_ROOT       prefix every host path with this folder (a fake host for the tests)
#   COURSE_DOCTOR     run this program instead of the kit's glv-doctor
#   COURSE_RETRY_SLEEP  seconds between chain-read retries, times the try number (default 10)

set -u
export LC_ALL=C

VERSION="1.0.0"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${COURSE_ROOT:-}"
INSTALL="/opt/genlayer"
OFFLINE=0
USE_DOCTOR=1
SELECTED=""
MIN_CLI="0.40.1"            # genlayer-docs a171ba9, validators/setup-guide.mdx, "Prerequisites"
MIN_STAKE=42000             # Clarke validator minimum self-stake (kit docs/FAQ.md)
NET="testnet-clarke"
UNIT="genlayer-node"

usage() {
  sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --module|-m)
      [ $# -ge 2 ] || { echo "--module needs a number" >&2; exit 2; }
      SELECTED="$SELECTED,$2"; shift 2 ;;
    --module=*) SELECTED="$SELECTED,${1#--module=}"; shift ;;
    --offline) OFFLINE=1; shift ;;
    --no-doctor) USE_DOCTOR=0; shift ;;
    --install-dir)
      [ $# -ge 2 ] || { echo "--install-dir needs a folder" >&2; exit 2; }
      INSTALL="${2%/}"; shift 2 ;;
    --version) echo "course-check $VERSION"; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
done

MODS=()
if [ -z "$SELECTED" ]; then
  MODS=(1 2 3 4 5 6 7 8)
else
  IFS=',' read -r -a parts <<< "${SELECTED#,}"
  for m in "${parts[@]}"; do
    [ -z "$m" ] && continue
    case "$m" in
      [1-8]) MODS+=("$m") ;;
      *) echo "Modules are numbered 1 to 8, not '$m'" >&2; exit 2 ;;
    esac
  done
fi

IS_ROOT=0
if [ "$(id -u)" = 0 ] || [ -n "$ROOT" ]; then IS_ROOT=1; fi

CUR="$ROOT$INSTALL/current"          # the node folder on this host
CFG="$CUR/configs/node/config.yaml"

TMP_HOME=""
cleanup() { if [ -n "$TMP_HOME" ] && [ -d "$TMP_HOME" ]; then rm -rf -- "$TMP_HOME"; fi; }
trap cleanup EXIT

# ---------------------------------------------------------------- output

M_PASS=0; M_WARN=0; M_FAIL=0; M_SKIP=0
TOTAL_PASS=0; TOTAL_FAIL=0; TOTAL_SKIP=0

res() {   # res STATUS "message" ["fix"]
  local st="$1" msg="$2" fix="${3:-}"
  printf '  [%s] %s\n' "$st" "$msg"
  if [ -n "$fix" ] && { [ "$st" = FAIL ] || [ "$st" = WARN ]; }; then
    printf '         Fix: %s\n' "$fix"
  fi
  case "$st" in
    PASS) M_PASS=$((M_PASS + 1)) ;;
    WARN) M_WARN=$((M_WARN + 1)) ;;
    FAIL) M_FAIL=$((M_FAIL + 1)) ;;
    SKIP) M_SKIP=$((M_SKIP + 1)) ;;
  esac
}

begin_module() {
  M_PASS=0; M_WARN=0; M_FAIL=0; M_SKIP=0
  printf '\nModule %s - %s\n' "$1" "$2"
}

end_module() {
  local verdict
  if [ "$M_FAIL" -gt 0 ]; then verdict=FAIL; TOTAL_FAIL=$((TOTAL_FAIL + 1))
  elif [ $((M_PASS + M_WARN)) -eq 0 ]; then verdict=SKIP; TOTAL_SKIP=$((TOTAL_SKIP + 1))
  else verdict=PASS; TOTAL_PASS=$((TOTAL_PASS + 1)); fi
  printf '=> Module %s: %s\n' "$1" "$verdict"
}

short() {   # 0x1234...abcd, so pasted output doesn't carry whole addresses
  local a="$1"
  if [ "${#a}" -ge 12 ]; then printf '%s...%s' "${a:0:6}" "${a: -4}"; else printf '%s' "$a"; fi
}

lower() { printf '%s' "$1" | tr 'A-F' 'a-f'; }

# ---------------------------------------------------------------- safe reads

is_secret_path() {
  case "$1" in
    *node.env*|*.env|*keystore*|*.ntfy_topic*|*password*|*passwd*) return 0 ;;
  esac
  return 1
}

read_small() {   # print a small non-secret file, or nothing
  local f="$1"
  if is_secret_path "$f"; then echo "refusing to read a secret file: $f" >&2; return 1; fi
  [ -f "$f" ] && head -c 65536 -- "$f"
}

yaml_get() {     # first `key: value` in config.yaml, without quotes or comment
  local key="$1"
  [ -f "$CFG" ] || return 0
  read_small "$CFG" | sed -n -E "s/^[[:space:]]*${key}:[[:space:]]*['\"]?([^'\"#[:space:]]*)['\"]?.*/\\1/p" | head -n 1
}

is_addr() { [[ "$1" =~ ^0x[0-9a-fA-F]{40}$ ]] && [[ ! "$1" =~ ^0x0{40}$ ]]; }

perm_of() { stat -c '%a' -- "$1" 2>/dev/null; }

others_can_read() {   # true if group or others have any bit
  local p
  p="$(perm_of "$1")" || return 1
  [ -n "$p" ] && [ $(( 8#$p & 8#077 )) -ne 0 ]
}

host_path() {    # an absolute path on the host, seen through COURSE_ROOT
  case "$1" in
    /*) printf '%s%s' "$ROOT" "$1" ;;
    *) printf '%s' "$1" ;;
  esac
}

elf_interp() {   # the PT_INTERP of an ELF file, read from its header (never executed)
  python3 - "$1" <<'PY'
import struct, sys
try:
    with open(sys.argv[1], "rb") as f:
        head = f.read(64)
        if head[:4] != b"\x7fELF" or head[4] != 2:
            sys.exit(0)
        end = "<" if head[5] == 1 else ">"
        phoff, = struct.unpack(end + "Q", head[32:40])
        phentsize, phnum = struct.unpack(end + "HH", head[54:58])
        for i in range(phnum):
            f.seek(phoff + i * phentsize)
            ph = f.read(56)
            p_type, = struct.unpack(end + "I", ph[:4])
            if p_type == 3:
                off, = struct.unpack(end + "Q", ph[8:16])
                size, = struct.unpack(end + "Q", ph[32:40])
                f.seek(off)
                print(f.read(size).split(b"\0")[0].decode("utf-8", "replace"))
                break
except OSError:
    pass
PY
}

# ---------------------------------------------------------------- glv-doctor

DOC_STATE="off"   # off | ok | missing | broken
DOC_TSV=""

run_doctor() {
  [ "$DOC_STATE" != "off" ] && return 0
  [ "$USE_DOCTOR" = 1 ] || { DOC_STATE="disabled"; return 0; }
  local cmd=() out
  if [ -n "${COURSE_DOCTOR:-}" ]; then cmd=("$COURSE_DOCTOR")
  elif [ -f "$HERE/../../tools/glv-doctor/glv_doctor.py" ]; then cmd=(python3 "$HERE/../../tools/glv-doctor/glv_doctor.py")
  elif command -v glv-doctor >/dev/null 2>&1; then cmd=(glv-doctor)
  else DOC_STATE="missing"; return 0; fi
  cmd+=(--json --install-dir "$INSTALL")
  [ "$OFFLINE" = 1 ] && cmd+=(--offline)
  out="$("${cmd[@]}" 2>/dev/null)"
  if DOC_TSV="$(printf '%s' "$out" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(3)
clean = lambda s: " ".join(str(s or "").split())
for c in d.get("checks", []):
    print("\x1f".join([clean(c.get("id")), clean(c.get("status")), clean(c.get("title")),
                       clean(c.get("detail")), clean(c.get("fix"))]))
')"; then DOC_STATE="ok"; else DOC_STATE="broken"; fi
}

doc() {   # doc CHECK_ID required|advisory
  local id="$1" need="$2" line st title detail fix
  run_doctor
  case "$DOC_STATE" in
    disabled) res SKIP "glv-doctor check $id (skipped: --no-doctor)"; return ;;
    missing) res SKIP "glv-doctor check $id (glv-doctor not found; it ships in the kit at tools/glv-doctor)"; return ;;
    broken) res SKIP "glv-doctor check $id (glv-doctor did not return JSON)"; return ;;
  esac
  line="$(printf '%s\n' "$DOC_TSV" | awk -F '\037' -v id="$id" '$1 == id { print; exit }')"
  if [ -z "$line" ]; then res SKIP "glv-doctor has no check called $id"; return; fi
  IFS=$'\x1f' read -r _ st title detail fix <<< "$line"
  case "$st" in
    pass) res PASS "$title: $detail (glv-doctor $id)" ;;
    fail) res FAIL "$title: $detail (glv-doctor $id)" "$fix" ;;
    warn)
      if [ "$need" = required ]; then res FAIL "$title: $detail (glv-doctor $id; required for this course)" "$fix"
      else res WARN "$title: $detail (glv-doctor $id)" "$fix"; fi ;;
    *) res SKIP "$title: $detail (glv-doctor $id)" ;;
  esac
}

# ---------------------------------------------------------------- modules

V=""; OP=""

load_addresses() {
  V="$(yaml_get validatorWalletAddress)"
  OP="$(yaml_get operatorAddress)"
}

module1() {
  begin_module 1 "The four addresses"
  if [ ! -f "$CFG" ]; then
    res FAIL "no config.yaml at $INSTALL/current/configs/node/config.yaml" "Module 5 writes it: sudo bash install.sh <VALIDATOR_WALLET> <OPERATOR_ADDRESS>."
    end_module 1; return
  fi
  load_addresses
  if is_addr "$V"; then res PASS "config.yaml names a validator wallet: $(short "$V")"
  else res FAIL "config.yaml has no valid validatorWalletAddress" "Re-run install.sh with the address validator-join printed."; fi
  if is_addr "$OP"; then res PASS "config.yaml names an operator: $(short "$OP")"
  else res FAIL "config.yaml has no valid operatorAddress" "Re-run install.sh with your operator address."; fi
  if is_addr "$V" && is_addr "$OP"; then
    if [ "$(lower "$V")" = "$(lower "$OP")" ]; then
      res FAIL "the validator wallet and the operator are the same address" "The validator wallet is the contract validator-join created, not your operator."
    else
      res PASS "validator wallet and operator are different addresses"
    fi
  fi
  local saved
  saved="$(read_small "$ROOT/root/.gl-validator" | tr -d '[:space:]')"
  if [ -z "$saved" ]; then
    if [ -f "$ROOT/root/gl-monitor.sh" ] && ! grep -q 'gl-validator' "$ROOT/root/gl-monitor.sh" 2>/dev/null; then
      res WARN "/root/.gl-validator is missing; your phone monitor predates the kit and does not read it" "Optional: echo <VALIDATOR_WALLET> > /root/.gl-validator, so the kit's gameday and chaos tools find your validator."
    else
      res FAIL "/root/.gl-validator is missing (the phone monitor reads the validator address from it)" "install.sh writes it; or: echo <VALIDATOR_WALLET> > /root/.gl-validator"
    fi
  elif [ "$(lower "$saved")" = "$(lower "$V")" ]; then
    res PASS "/root/.gl-validator matches config.yaml"
  else
    res FAIL "/root/.gl-validator ($(short "$saved")) does not match config.yaml ($(short "$V"))" "Write the validator wallet into /root/.gl-validator."
  fi
  end_module 1
}

module2() {
  begin_module 2 "Server and firewall"
  doc host.os required
  doc host.cpu advisory
  doc host.ram advisory
  doc host.swap advisory
  doc host.disk advisory
  doc net.exposure required
  if ! command -v ufw >/dev/null 2>&1; then
    res FAIL "ufw is not installed" "apt-get install -y ufw, then: ufw allow OpenSSH; ufw --force enable"
  elif [ "$IS_ROOT" != 1 ]; then
    res SKIP "firewall rules (reading ufw needs sudo)"
  else
    local fw
    if fw="$(ufw status 2>/dev/null)"; then
      if printf '%s\n' "$fw" | grep -q '^Status: active'; then res PASS "ufw is active"
      else res FAIL "ufw is not active" "ufw allow OpenSSH; ufw --force enable"; fi
      if printf '%s\n' "$fw" | grep -E -q '^(22(/tcp)?|OpenSSH)[[:space:]].*ALLOW'; then res PASS "ufw allows SSH"
      else res FAIL "no ufw rule allows SSH" "ufw allow OpenSSH"; fi
    else
      res SKIP "could not read ufw"
    fi
  fi
  end_module 2
}

cli_version() {   # the installed CLI's version, from its package.json
  local bin dir
  bin="$(command -v genlayer 2>/dev/null)" || return 0
  dir="$(dirname "$(readlink -f "$bin")")"
  while [ -n "$dir" ] && [ "$dir" != "/" ]; do
    if [ -f "$dir/package.json" ]; then
      python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
if d.get("name") == "genlayer":
    print(d.get("version", ""))
' "$dir/package.json" 2>/dev/null && return 0
    fi
    dir="$(dirname "$dir")"
  done
}

version_ge() {   # version_ge A B: A >= B
  [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n 1)" = "$2" ]
}

node_keystore_dir() {
  local dd kd
  dd="$(yaml_get datadir)"; dd="${dd:-./data/node}"
  kd="$(yaml_get keystoredir)"; kd="${kd:-keystore}"
  case "$dd" in /*) dd="$(host_path "$dd")" ;; *) dd="$CUR/${dd#./}" ;; esac
  case "$kd" in /*) host_path "$kd" ;; *) printf '%s/%s' "$dd" "${kd#./}" ;; esac
}

count_entries() { find "$1" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l | tr -d ' '; }

module3() {
  begin_module 3 "CLI and wallets"
  if command -v genlayer >/dev/null 2>&1; then
    res PASS "the genlayer CLI is installed"
    local v
    v="$(cli_version)"
    if [ -z "$v" ]; then
      res WARN "could not find the CLI's package.json to read its version" "genlayer --version should say $MIN_CLI or later."
    elif version_ge "$v" "$MIN_CLI"; then
      res PASS "CLI version $v (the docs ask for $MIN_CLI or later)"
    else
      res FAIL "CLI version $v is older than $MIN_CLI" "npm install -g genlayer@latest"
    fi
  else
    res FAIL "the genlayer CLI is not installed" "Install Node.js, then: npm install -g genlayer@latest"
  fi
  local ks="$ROOT/root/.genlayer/keystores"
  if [ -f "$ks/operator.json" ]; then
    res PASS "an operator keystore is in the CLI folder (name only checked, never opened)"
  elif [ -f "$CFG" ] && [ "$(count_entries "$(node_keystore_dir)")" -gt 0 ]; then
    res WARN "no operator keystore in /root/.genlayer/keystores, but the node has one" "Fine if you made your wallets on your own computer; keep that backup."
  else
    res FAIL "no operator keystore in /root/.genlayer/keystores" "genlayer account create --name operator"
  fi
  if [ -f "$ks/owner.json" ]; then
    res WARN "the owner keystore is on this server" "Keep an off-server copy of it and its password (module 3); the docs prefer the owner key off the server."
  else
    res PASS "the owner keystore is not on this server"
  fi
  end_module 3
}

module4() {
  begin_module 4 "Registration"
  if [ "$OFFLINE" = 1 ]; then
    res SKIP "chain read (skipped: --offline)"
    end_module 4; return
  fi
  if ! command -v genlayer >/dev/null 2>&1; then
    res FAIL "the genlayer CLI is not installed, so the chain can't be read" "Module 3."
    end_module 4; return
  fi
  load_addresses
  if ! is_addr "$V"; then
    res FAIL "no validator wallet address in config.yaml to look up" "Module 5."
    end_module 4; return
  fi
  TMP_HOME="$(mktemp -d)" || { res SKIP "could not make a temporary folder for the CLI"; end_module 4; return; }
  local out tsv
  local try errf="$TMP_HOME/stderr" errline=""
  for try in 1 2 3; do
    out="$(HOME="$TMP_HOME" timeout 90 genlayer staking validator-info "$V" --network "$NET" --json 2>"$errf")"
    tsv="$(printf '%s' "$out" | python3 -c '
import json, re, sys
text = sys.stdin.read()
dec = json.JSONDecoder()
d = None
i = text.find("{")
while i != -1:
    try:
        obj, _ = dec.raw_decode(text, i)
    except ValueError:
        obj = None
    if isinstance(obj, dict) and ("validator" in obj or "vStake" in obj):
        d = obj
        break
    i = text.find("{", i + 1)
if d is None:
    sys.exit(3)
m = re.search(r"[0-9][0-9,]*(\.[0-9]+)?", str(d.get("vStake", "")))
stake = m.group(0).replace(",", "") if m else ""
print("\x1f".join([str(d.get("validator", "")), str(d.get("owner", "")), str(d.get("operator", "")),
                   stake, str(d.get("banned", ""))]))
')" && [ -n "$tsv" ] && break
    tsv=""
    [ "$try" -lt 3 ] && sleep $((try * ${COURSE_RETRY_SLEEP:-10}))
  done
  if [ -z "$tsv" ]; then
    errline="$(grep -v '^[[:space:]]*$' "$errf" 2>/dev/null | tail -1 | cut -c1-160)"
    res FAIL "genlayer staking validator-info did not return your validator after 3 tries${errline:+ (last error: $errline)}" "Check the address with: genlayer staking validator-info <VALIDATOR_WALLET> --network $NET; a busy public RPC can also cause this, so run the check again in a minute."
    end_module 4; return
  fi
  local cv co cop cst cban
  IFS=$'\x1f' read -r cv co cop cst cban <<< "$tsv"
  res PASS "the chain knows validator $(short "$V") (owner $(short "$co"))"
  if [ "$(lower "$cv")" = "$(lower "$V")" ]; then res PASS "chain validator matches config.yaml"
  else res FAIL "chain validator $(short "$cv") differs from config.yaml"; fi
  if [ "$(lower "$cop")" = "$(lower "$OP")" ]; then res PASS "chain operator matches config.yaml"
  else res FAIL "chain operator $(short "$cop") differs from config.yaml operator $(short "$OP")" "Use the operator registered on chain, or change it with genlayer staking set-operator."; fi
  if [ "$cban" = "Not banned" ]; then res PASS "not banned"
  else res FAIL "banned (epoch $cban)" "Ask in your validator support group."; fi
  local whole="${cst%%.*}"
  if ! [[ "$cst" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
    res FAIL "could not read the self-stake"
  elif [[ "$cst" =~ ^0+(\.0+)?$ ]]; then
    res FAIL "self-stake is 0" "genlayer staking validator-deposit <VALIDATOR_WALLET> --amount <N>gen --account owner --network $NET"
  elif [ "$whole" -ge "$MIN_STAKE" ]; then
    res PASS "self-stake $cst GEN meets the $MIN_STAKE GEN minimum"
  else
    res WARN "self-stake $cst GEN is below $MIN_STAKE GEN: allowed in epoch 0, but not selected until topped up" "Ask for a top-up, then validator-deposit (module 4)."
  fi
  end_module 4
}

module5() {
  begin_module 5 "Install with the kit"
  if [ -L "$CUR" ]; then
    local t td
    t="$(readlink "$CUR")"
    case "$t" in /*) td="$(host_path "$t")" ;; *) td="$ROOT$INSTALL/$t" ;; esac
    if [ -d "$td" ] && [ "$(basename "$t")" != current ]; then
      res PASS "$INSTALL/current points at the real folder $(basename "$t")"
      local ver
      ver="$(read_small "$ROOT$INSTALL/VERSION" | tr -d '[:space:]')"
      if [ "$ver" = "$(basename "$t")" ]; then res PASS "VERSION says $ver"
      else res WARN "VERSION (${ver:-missing}) does not match the current folder" "install.sh writes it; it is informational."; fi
    else
      res FAIL "$INSTALL/current points at a folder that does not exist" "Re-run install.sh."
    fi
  elif [ -d "$CUR" ]; then
    res WARN "$INSTALL/current is a folder, not a link to a versioned folder" "The kit links current to $INSTALL/<version>."
  else
    res FAIL "no node install at $INSTALL/current" "sudo bash install.sh <VALIDATOR_WALLET> <OPERATOR_ADDRESS>"
  fi
  if [ -f "$CFG" ]; then
    local pv cv nv modev mp
    pv="$(yaml_get provider)"; cv="$(yaml_get chainid)"; nv="$(yaml_get network)"; modev="$(yaml_get mode)"; mp="$(yaml_get manifestpath)"
    if [ "$pv" = conduit ]; then res PASS "rollup.provider is conduit"
    else res FAIL "rollup.provider is '${pv}', not conduit" "Set provider: conduit under rollup: (troubleshooting entry 4)."; fi
    if [ "$cv" = 4221 ]; then res PASS "chain id 4221"
    else res FAIL "chain id is '${cv}', not 4221"; fi
    if [ "$nv" = clarke ]; then res PASS "node.network is clarke"
    else res FAIL "node.network is '${nv}', not clarke" "Add network: clarke under node: (node v0.6.1 does not detect Clarke by itself)."; fi
    if [ "$modev" = validator ]; then res PASS "node.mode is validator"
    else res FAIL "node.mode is '${modev}', not validator"; fi
    mp="${mp:-configs/node/protocol-manifest.json}"
    case "$mp" in /*) mp="$(host_path "$mp")" ;; *) mp="$CUR/${mp#./}" ;; esac
    if [ -s "$mp" ]; then res PASS "the protocol manifest is in place"
    else res FAIL "the protocol manifest is missing" "curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json (from $INSTALL/current)"; fi
  else
    res FAIL "no config.yaml" "Module 5: install.sh writes it."
  fi
  local gb="${COURSE_GENVM_BIN:-}"
  if [ -z "$gb" ]; then
    gb="$CUR/opt/genvm/current/bin/genvm-modules"
    [ -f "$gb" ] || gb="$(find -L "$CUR/opt/genvm" -maxdepth 4 -type f -name genvm-modules 2>/dev/null | head -n 1)"
  fi
  if [ -z "$gb" ] || [ ! -f "$gb" ]; then
    res FAIL "GenVM's genvm-modules binary was not found" "Step 3/8 or 4/8 of install.sh did not finish; re-run it."
  else
    local ip
    ip="$(elf_interp "$gb")"
    if [ -z "$ip" ]; then
      res WARN "could not read an ELF interpreter from $(basename "$gb")"
    elif [ -e "$(host_path "$ip")" ]; then
      res PASS "GenVM's interpreter exists: $ip"
      case "$ip" in
        "$INSTALL"/current/*) res WARN "the interpreter path goes through the current symlink" "Re-run setup.py from the real versioned folder (module 5, step 3)." ;;
      esac
    else
      res FAIL "GenVM's interpreter path is stale: $ip does not exist" "Re-run setup.py from the real versioned folder, then restart (troubleshooting entry 1, lab drill 1)."
    fi
  fi
  if command -v patchelf >/dev/null 2>&1; then
    res PASS "patchelf is installed"
  elif [ -e "$ROOT/lib/ld-musl-x86_64.so.1" ]; then
    res PASS "the musl loader is installed, so patchelf is not needed"
  else
    res FAIL "neither patchelf nor the musl loader is installed, so GenVM's setup can't fix its binaries" "apt-get install -y patchelf (troubleshooting entry 2, lab drill 2)"
  fi
  if [ -f "$ROOT/etc/systemd/system/$UNIT.service" ]; then res PASS "the $UNIT systemd unit is installed"
  else res FAIL "the $UNIT systemd unit is not installed" "install.sh step 6/8."; fi
  doc node.version advisory
  end_module 5
}

module6() {
  begin_module 6 "Keys and secrets"
  doc secrets.file required
  doc llm.provider required
  doc secrets.names required
  if [ -f "$CFG" ]; then
    local kd n
    kd="$(node_keystore_dir)"
    n="$(count_entries "$kd")"
    if [ "$n" -gt 0 ]; then res PASS "the node's keystore folder holds $n file(s) (names only, never opened)"
    else res FAIL "the node's keystore folder is empty or missing: the operator key is not imported" "bash /root/import-operator.sh /root/.genlayer/keystores/operator.json"; fi
    local hits
    hits="$(grep -c -E '^[[:space:]]*genlayerchainrpckey[[:space:]]*:|[A-Z][A-Z0-9_]*KEY[[:space:]]*[:=]|[?&](api_?key|key|token)=' "$CFG" 2>/dev/null)"
    if [ "${hits:-0}" -eq 0 ]; then res PASS "no API key in config.yaml"
    else res FAIL "$hits line(s) in config.yaml look like an API key" "Keys belong in /opt/genlayer/node.env, never in config.yaml or the RPC URLs."; fi
  else
    res FAIL "no config.yaml, so the node's keystore can't be found" "Module 5."
  fi
  local f found=0
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    found=1
    if others_can_read "$f"; then res FAIL "$(basename "$f") in /root can be read by others (mode $(perm_of "$f"))" "chmod 600 /root/$(basename "$f"), or delete it when you're done with it."
    else res PASS "$(basename "$f") in /root is root-only (mode $(perm_of "$f"))"; fi
  done < <(find "$ROOT/root" -maxdepth 1 -type f -iname '*password*' 2>/dev/null | sort)
  [ "$found" = 0 ] && res PASS "no password files are lying around in /root"
  local ks="$ROOT/root/.genlayer/keystores"
  if [ -d "$ks" ]; then
    if others_can_read "$ks"; then res WARN "/root/.genlayer/keystores is mode $(perm_of "$ks"), not 700" "chmod 700 /root/.genlayer/keystores"
    else res PASS "/root/.genlayer/keystores is mode $(perm_of "$ks")"; fi
  fi
  end_module 6
}

module7() {
  begin_module 7 "Start, logs, outside view"
  doc node.running required
  doc node.logs required
  doc rpc.local required
  doc ops.health required
  doc node.sync advisory
  doc ops.metrics advisory
  if ! command -v journalctl >/dev/null 2>&1; then
    res SKIP "journal scan (journalctl not available)"
  elif [ "$IS_ROOT" != 1 ]; then
    res SKIP "journal scan (reading the journal needs sudo)"
  else
    local since args log bad=0 pat label drill n
    since=""
    if command -v systemctl >/dev/null 2>&1 && [ "$(systemctl is-active "$UNIT" 2>/dev/null)" = active ]; then
      since="$(systemctl show -p ActiveEnterTimestamp --value "$UNIT" 2>/dev/null)"
    fi
    args=(-u "$UNIT" -n 300 --no-pager -o cat)
    if [ -n "$since" ] && [ "$since" != "n/a" ]; then args+=(--since "$since"); fi
    log="$(journalctl "${args[@]}" 2>/dev/null)"
    for pat in "genvm interpreter path is stale|1" "patchelf is not on PATH|2" "WEBDRIVER_UNAVAILABLE|3" "401 Unauthorized|4"; do
      label="${pat%|*}"; drill="${pat##*|}"
      n="$(printf '%s\n' "$log" | grep -c -F -- "$label")"
      if [ "$n" -gt 0 ]; then
        res FAIL "$n journal line(s) with '$label' since the node started" "See lab drill $drill and troubleshooting entry $drill."
        bad=1
      fi
    done
    [ "$bad" = 0 ] && res PASS "no known failure lines in the journal since the node started (last 300 lines at most)"
  fi
  end_module 7
}

module8() {
  begin_module 8 "Self-healing and alerts"
  if command -v systemctl >/dev/null 2>&1; then
    local en rs
    en="$(systemctl is-enabled "$UNIT" 2>/dev/null)"
    if [ "$en" = enabled ]; then res PASS "$UNIT starts on boot"
    else res FAIL "$UNIT is not enabled at boot (${en:-not found})" "systemctl enable $UNIT"; fi
    rs="$(systemctl show -p Restart --value "$UNIT" 2>/dev/null)"
    if [ "$rs" = always ]; then res PASS "$UNIT restarts on crash (Restart=always)"
    else res FAIL "$UNIT has Restart=${rs:-unknown}, not always" "Use the kit's systemd/genlayer-node.service."; fi
  else
    res SKIP "systemd checks (systemctl not available)"
  fi
  doc webdriver.health required
  doc webdriver.watchdog required
  doc mon.alerts required
  doc mon.metrics_path advisory
  doc mon.alloy advisory
  doc mon.alloy_ui advisory
  end_module 8
}

# ---------------------------------------------------------------- main

echo "course-check $VERSION - read-only progress check for \"Your first Clarke validator in an afternoon\""
echo "Read-only: nothing on this server will be changed."
[ "$IS_ROOT" = 1 ] || echo "Note: not running as root, so some checks are skipped. Use sudo."
[ "$OFFLINE" = 1 ] && echo "Offline: no chain read; module 4 is skipped."

for m in "${MODS[@]}"; do
  "module$m"
done

if [ "${#MODS[@]}" -gt 1 ]; then
  echo
  echo "Summary: $TOTAL_PASS of ${#MODS[@]} modules pass ($TOTAL_FAIL fail, $TOTAL_SKIP skipped)."
  echo "Nothing on this server was changed."
fi
[ "$TOTAL_FAIL" -eq 0 ]
