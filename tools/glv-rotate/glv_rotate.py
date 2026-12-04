#!/usr/bin/env python3
"""glv-rotate: rotate a GenLayer validator's OPERATOR key, one confirmed step at a time.

The operator is the hot key the node signs with. The owner key controls the
validator wallet and is the only key that can start a rotation. This wizard
walks the owner through it on the node server:

  plan      preflight checks plus the exact command list. Changes nothing.
  run       the wizard: each state-changing step is printed, then confirmed.
  verify    check that the chain and the node agree on the new operator.
  rollback  undo the host-side steps of an unfinished rotation.
  status    show the saved progress of the current rotation.

Every on-chain call goes through the official `genlayer` CLI (0.40.3 or later,
which has the two-step operator transfer). The node key import uses the same
`genlayernode account import` line as this kit's scripts/import-operator.sh.

Secrets: passwords come from files that only the user running the tool can
read, or from hidden prompts. They are never printed, never written to the log
or the state file, and output from every command is scrubbed of them before it
is shown. The node's env file (node.env) is never opened; the tool only asks
`grep -c` whether a variable NAME is set there.

Python standard library only. Usage: sudo python3 glv_rotate.py plan --help
"""
import argparse
import datetime
import getpass
import json
import os
import re
import shlex
import shutil
import stat as statmod
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"

# --- facts and where each one was checked -----------------------------------
# genlayer CLI 0.40.3, src/commands/staking/index.ts: initiate-operator-transfer,
# complete-operator-transfer, set-identity, validator-info --json, epoch-info,
# validators --all --json. src/commands/account/index.ts: create, list, show, send.
MIN_CLI = (0, 40, 3)
DEFAULT_NETWORK = "testnet-clarke"
DEFAULT_RPC = "https://rpc.testnet-chain.genlayer.com"     # genlayer-js 2.2.0 testnetClarke
SERVICE = "genlayer-node"                                   # kit systemd/genlayer-node.service
# ValidatorWallet.getPendingOperator() -> (address operator, uint256 initiatedAt)
# genlayer-js 2.2.0 VALIDATOR_WALLET_ABI; selector = keccak256("getPendingOperator()")[:4]
SEL_GET_PENDING_OPERATOR = "0x718cfed3"
# Environment variables that override config.yaml (docs: setup guide, "Config keys and
# environment variables"). If either is set in node.env the config edit would be ignored.
ENV_OVERRIDES = ("GENLAYERNODE_NODE_OPERATORADDRESS", "GENLAYERNODE_NODE_VALIDATORWALLETADDRESS")
ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"
EXIT_OK, EXIT_FAIL, EXIT_PREFLIGHT, EXIT_ABORT = 0, 1, 2, 3


class Abort(Exception):
    """Stop the wizard. `code` is the process exit code."""

    def __init__(self, msg, code=EXIT_FAIL):
        super().__init__(msg)
        self.code = code


# --- secrets -----------------------------------------------------------------
class Secret:
    """A password. str() and repr() never show the value."""

    registry = []   # every secret value loaded in this process, for scrubbing output

    def __init__(self, value, source):
        self._value = value
        self.source = source            # a file path, or "prompt"
        if value:
            Secret.registry.append(value)

    def reveal(self):
        return self._value

    def shown(self):
        """How the secret appears in a printed command."""
        if self.source != "prompt":
            return '"$(cat %s)"' % self.source
        return "<typed at the hidden prompt>"

    def __str__(self):
        return "******"

    __repr__ = __str__


def scrub(text):
    for v in sorted(Secret.registry, key=len, reverse=True):
        if v:
            text = text.replace(v, "******")
    return text


def read_secret_file(path, label):
    """Read a password file that only the current user can read."""
    try:
        st = os.lstat(path)
    except OSError:
        raise Abort("%s file %s does not exist" % (label, path), EXIT_PREFLIGHT)
    if not statmod.S_ISREG(st.st_mode):
        raise Abort("%s file %s is not a regular file" % (label, path), EXIT_PREFLIGHT)
    if st.st_uid != os.geteuid():
        raise Abort("%s file %s is not owned by the user running glv-rotate" % (label, path),
                    EXIT_PREFLIGHT)
    if st.st_mode & 0o077:
        raise Abort("%s file %s can be read by other users; run: chmod 600 %s"
                    % (label, path, path), EXIT_PREFLIGHT)
    with open(path, "r") as fh:
        value = fh.read().rstrip("\r\n")
    if not value:
        raise Abort("%s file %s is empty" % (label, path), EXIT_PREFLIGHT)
    return Secret(value, path)


def prompt_secret(label, confirm=False, min_len=1):
    if not sys.stdin.isatty():
        raise Abort("%s is needed but there is no terminal for a hidden prompt. Pass it as a "
                    "root-only file instead (see --help)." % label, EXIT_PREFLIGHT)
    value = getpass.getpass("%s (hidden): " % label)
    if len(value) < min_len:
        raise Abort("%s must be at least %d characters" % (label, min_len), EXIT_PREFLIGHT)
    if confirm and getpass.getpass("Type it again (hidden): ") != value:
        raise Abort("the two entries did not match", EXIT_PREFLIGHT)
    return Secret(value, "prompt")


def get_secret(path, label, confirm=False, min_len=1):
    return read_secret_file(path, label) if path else prompt_secret(label, confirm, min_len)


# --- commands ----------------------------------------------------------------
class Cmd:
    """A command line. Items may be Secret objects; they are hidden when shown."""

    def __init__(self, argv, cwd=None, chain=False):
        self.argv, self.cwd, self.chain = argv, cwd, chain

    def real(self):
        return [a.reveal() if isinstance(a, Secret) else str(a) for a in self.argv]

    def shown(self):
        parts = [a.shown() if isinstance(a, Secret) else shlex.quote(str(a)) for a in self.argv]
        line = " ".join(parts)
        return ("cd %s && %s" % (shlex.quote(self.cwd), line)) if self.cwd else line

    def for_operator(self):
        """The line an operator can paste into another terminal: a password typed at a
        hidden prompt is left out, so the genlayer CLI asks for it itself."""
        out, skip = [], False
        for i, a in enumerate(self.argv):
            if skip:
                skip = False
                continue
            nxt = self.argv[i + 1] if i + 1 < len(self.argv) else None
            if isinstance(nxt, Secret) and nxt.source == "prompt" and str(a).startswith("--"):
                skip = True
                continue
            out.append(a.shown() if isinstance(a, Secret) else shlex.quote(str(a)))
        return " ".join(out)


class Runner:
    """Runs only the programs glv-rotate needs, logs every command with secrets hidden."""

    def __init__(self, allowed, log_path=None, env=None):
        self.allowed = set(allowed)
        self.log_path = log_path
        self.env = env

    def log(self, line):
        if not self.log_path:
            return
        os.makedirs(os.path.dirname(self.log_path), mode=0o700, exist_ok=True)
        fd = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write("%s %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"),
                                  scrub(line)))

    def run(self, cmd, timeout=300):
        prog = str(cmd.argv[0])
        if prog not in self.allowed:
            raise Abort("refusing to run a program outside glv-rotate's list: %s" % prog)
        self.log("$ " + cmd.shown())
        try:
            p = subprocess.run(cmd.real(), cwd=cmd.cwd, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=timeout, text=True, errors="replace", env=self.env)
            rc, out = p.returncode, p.stdout
        except FileNotFoundError:
            rc, out = 127, "%s: not found" % prog
        except subprocess.TimeoutExpired:
            rc, out = 124, "%s: timed out after %ds" % (prog, timeout)
        out = scrub(ANSI_RE.sub("", out))
        self.log("  rc=%d %s" % (rc, out[-2000:].replace("\n", "\n  ")))
        return rc, out


# --- small parsers (formats taken from the genlayer CLI 0.40.3 source) --------
def parse_config(text):
    """The few non-secret values glv-rotate needs from config.yaml."""
    def one(pattern):
        m = re.search(pattern, text, re.M)
        return m.group(1) if m else None
    ops = re.search(r"^\s+ops:\s*\n\s+port:\s*(\d+)", text, re.M)
    return {
        "validator": one(r"^\s*validatorWalletAddress:\s*['\"]?(0x[0-9a-fA-F]{40})"),
        "operator": one(r"^\s*operatorAddress:\s*['\"]?(0x[0-9a-fA-F]{40})"),
        "operator_lines": len(re.findall(r"^\s*operatorAddress:", text, re.M)),
        "datadir": one(r"^datadir:\s*['\"]?([^'\"\s#]+)") or "./data/node",
        "keystoredir": one(r"^\s+keystoredir:\s*['\"]?([^'\"\s#]+)") or "keystore",
        "ops_port": int(ops.group(1)) if ops else 9153,
    }


def replace_operator(text, new):
    """Swap the operatorAddress value. Exactly one line must match."""
    pat = re.compile(r"^(\s*operatorAddress:\s*)(['\"]?)0x[0-9a-fA-F]{40}(['\"]?)[ \t]*$", re.M)
    if len(pat.findall(text)) != 1:
        raise Abort("config.yaml does not have exactly one operatorAddress line to change")
    return pat.sub(lambda m: "%s%s%s%s" % (m.group(1), m.group(2) or "'", new,
                                           m.group(3) or "'"), text)


def parse_accounts(out):
    """`genlayer account list` -> {name: address}. Line format: '* name  0xADDR (active)'."""
    acc = {}
    for line in out.splitlines():
        m = re.match(r"^\*?\s*(\S+)\s+(0x[0-9a-fA-F]{40})\b", line.strip())
        if m:
            acc[m.group(1)] = m.group(2)
    return acc


def parse_balance(out):
    """`genlayer account show` prints util.inspect of {..., balance: '12.5 GEN', ...}."""
    m = re.search(r"balance:\s*'([0-9][0-9.]*) GEN'", out)
    return float(m.group(1)) if m else None


def parse_json_blob(out):
    start, end = out.find("{"), out.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        return json.loads(out[start:end + 1])
    except ValueError:
        return None


def parse_next_epoch_minutes(out):
    """`genlayer staking epoch-info` prints 'Next Epoch:    in 1d 2h 3m' or 'in 2h 3m'."""
    m = re.search(r"Next Epoch:\s+in\s+(?:(\d+)d\s+)?(\d+)h\s+(\d+)m", out)
    if not m:
        return None
    return int(m.group(1) or 0) * 1440 + int(m.group(2)) * 60 + int(m.group(3))


def parse_tx_hash(out):
    m = re.search(r"transactionHash:\s*'(0x[0-9a-fA-F]{64})'", out)
    return m.group(1) if m else None


def same(a, b):
    return bool(a) and bool(b) and a.lower() == b.lower()


def short(addr):
    return addr[:6] + "…" + addr[-4:] if addr and len(addr) > 12 else str(addr)


# --- context -----------------------------------------------------------------
class Ctx:
    def __init__(self, args):
        self.a = args
        self.gl_dir = os.path.abspath(args.gl_dir)
        self.config_path = os.path.join(self.gl_dir, "configs", "node", "config.yaml")
        self.node_bin = os.path.join(self.gl_dir, "bin", "genlayernode")
        self.state_dir = os.path.abspath(args.state_dir)
        self.state_path = os.path.join(self.state_dir, "state.json")
        self.log_path = os.path.join(self.state_dir, "rotate.log")
        home = args.cli_home or os.path.expanduser("~")
        self.cli_keystores = os.path.join(home, ".genlayer", "keystores")
        self.runner = Runner({args.genlayer_bin, "systemctl", "journalctl", "pgrep", "docker",
                              "grep", self.node_bin}, self.log_path)
        self.cfg = None
        self.secrets = {}
        self.state = self.load_state()
        self.results = []

    # state ---------------------------------------------------------------
    def load_state(self):
        try:
            with open(self.state_path) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def save_state(self):
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        os.chmod(self.state_dir, 0o700)
        tmp = self.state_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(self.state, fh, indent=2, sort_keys=True)
        os.replace(tmp, self.state_path)

    def done(self, step):
        return step in self.state.get("done", [])

    def mark(self, step, **extra):
        self.state.setdefault("done", [])
        if step not in self.state["done"]:
            self.state["done"].append(step)
        self.state.update(extra)
        self.state["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
        self.save_state()

    # config --------------------------------------------------------------
    def config(self):
        if self.cfg is None:
            try:
                with open(self.config_path) as fh:
                    self.cfg = parse_config(fh.read())
            except OSError:
                raise Abort("cannot read %s; is --gl-dir right?" % self.config_path, EXIT_PREFLIGHT)
        return self.cfg

    def keystore_dir(self):
        c = self.config()
        d = c["datadir"] if os.path.isabs(c["datadir"]) else os.path.join(self.gl_dir, c["datadir"])
        return os.path.normpath(os.path.join(d, c["keystoredir"]))

    def validator(self):
        return self.a.validator or self.config()["validator"]

    # CLI helpers -----------------------------------------------------------
    def gl(self, *argv, chain=False, net=True):
        args = [self.a.genlayer_bin] + list(argv)
        if net:
            args += ["--network", self.a.network]
            if self.a.rpc:
                args += ["--rpc", self.a.rpc]
        return Cmd(args, chain=chain)

    def secret(self, key):
        """Load a password once, from its file or a hidden prompt."""
        if key not in self.secrets:
            a = self.a
            if key == "owner":
                self.secrets[key] = get_secret(a.owner_password_file,
                                               "Owner account '%s' password" % a.owner_account)
            elif key == "new":
                creating = a.create_operator and not self.done("create_operator") \
                    and not self.cli_keystore_exists(a.new_operator_account)
                self.secrets[key] = get_secret(
                    a.new_operator_password_file,
                    "New operator account '%s' password" % a.new_operator_account,
                    confirm=creating, min_len=8 if creating else 1)
            elif key == "node":
                self.secrets[key] = get_secret(
                    a.node_password_file,
                    "Node keystore password (the GENLAYERNODE_PASSWORD value)")
        return self.secrets[key]

    def cli_keystore_exists(self, name):
        return os.path.isfile(os.path.join(self.cli_keystores, name + ".json"))

    def accounts(self):
        rc, out = self.runner.run(self.gl("account", "list", net=False))
        return parse_accounts(out) if rc == 0 else None

    def validator_info(self):
        rc, out = self.runner.run(self.gl("staking", "validator-info", self.validator(), "--json"))
        return parse_json_blob(out) if rc == 0 else None

    def balance(self, account):
        rc, out = self.runner.run(self.gl("account", "show", "--account", account))
        return parse_balance(out) if rc == 0 else None

    def systemctl(self, *argv):
        return self.runner.run(Cmd(["systemctl"] + list(argv) + [self.a.service]))

    def is_active(self):
        rc, out = self.systemctl("is-active")
        return out.strip() == "active"

    def restarts(self):
        rc, out = self.runner.run(Cmd(["systemctl", "show", self.a.service, "-p", "NRestarts",
                                       "--value"]))
        try:
            return int(out.strip())
        except ValueError:
            return None

    def node_processes(self):
        rc, out = self.runner.run(Cmd(["pgrep", "-c", "-f", "genlayernode run"]))
        try:
            return int(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return None

    def env_override_count(self):
        """How many override lines node.env has. Only grep's COUNT comes back, never a line."""
        if not os.path.exists(self.a.env_file):
            return 0
        pattern = "^(%s)=" % "|".join(ENV_OVERRIDES)
        rc, out = self.runner.run(Cmd(["grep", "-c", "-E", pattern, self.a.env_file]))
        try:
            return int(out.strip())
        except ValueError:
            return None

    # HTTP ------------------------------------------------------------------
    def http(self, url, body=None, timeout=8):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers={
            "Content-Type": "application/json", "User-Agent": "glv-rotate/" + VERSION})
        local = re.match(r"https?://(127\.0\.0\.1|localhost)[:/]", url)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local \
            else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read(1_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception as e:  # refused, timeout, DNS, TLS
            return None, type(e).__name__

    def health(self):
        st, _ = self.http("http://127.0.0.1:%d/health" % self.config()["ops_port"])
        return st

    def rpc(self, method, params):
        st, text = self.http(self.a.rpc or DEFAULT_RPC,
                             {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if st != 200:
            return None
        try:
            body = json.loads(text)
        except ValueError:
            return None
        return body.get("result") if "error" not in body else None

    def nonce(self, addr):
        r = self.rpc("eth_getTransactionCount", [addr, "latest"])
        try:
            return int(r, 16)
        except (TypeError, ValueError):
            return None

    def pending_operator(self):
        """getPendingOperator() on the validator wallet, or None if the call fails."""
        r = self.rpc("eth_call", [{"to": self.validator(), "data": SEL_GET_PENDING_OPERATOR},
                                  "latest"])
        if not r or len(r) < 2 + 128:
            return None
        return "0x" + r[2 + 24:2 + 64]

    # output ----------------------------------------------------------------
    def report(self, level, title, detail=""):
        self.results.append((level, title))
        print("  [%s] %s%s" % (level, title, (": " + detail) if detail else ""))
        self.runner.log("[%s] %s %s" % (level, title, detail))


# --- confirmations -----------------------------------------------------------
def ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def confirm_local(ctx, step_title):
    if ctx.a.yes:
        print("  --yes given: running it.")
        return True
    return ask("  Type yes to run this step, anything else to stop: ").strip().lower() == "yes"


def confirm_chain(ctx):
    """'send' (glv-rotate submits it), 'manual' (the operator ran it) or 'stop'."""
    if ctx.a.yes:
        print("  --yes given: glv-rotate submits this transaction.")
        return "send"
    ans = ask("  Type SEND to submit it now, MANUAL if you will run it yourself in another "
              "terminal, anything else to stop: ").strip().lower()
    if ans == "send":
        return "send"
    if ans == "manual":
        return "manual"
    return "stop"


# --- preflight ---------------------------------------------------------------
def preflight(ctx):
    a = ctx.a
    print("\nPreflight (read-only)")
    c = ctx.config()
    validator = ctx.validator()

    if os.geteuid() != 0 and not a.allow_non_root:
        ctx.report(FAIL, "Running as root", "run with sudo; the node service and keystore are root-owned")
    else:
        ctx.report(PASS, "Running as root" if os.geteuid() == 0 else "Non-root run allowed (--allow-non-root)")

    if not validator or not ADDR_RE.match(validator):
        ctx.report(FAIL, "Validator wallet address", "not in config.yaml; pass --validator")
        return
    if a.validator and c["validator"] and not same(a.validator, c["validator"]):
        ctx.report(FAIL, "Validator address matches config.yaml",
                   "--validator %s but config.yaml has %s" % (a.validator, c["validator"]))
    old = ctx.state.get("old_operator") or c["operator"]
    if not c["operator"] or c["operator_lines"] != 1:
        ctx.report(FAIL, "config.yaml operatorAddress", "need exactly one operatorAddress line")
        return
    if not same(c["operator"], old):
        ctx.report(FAIL, "config.yaml unchanged since the rotation started",
                   "config.yaml has %s, state.json expects %s; run `glv-rotate rollback` or "
                   "`glv-rotate status`" % (c["operator"], old))
        return
    ctx.state["old_operator"] = old
    ctx.report(PASS, "config.yaml", "validator %s, operator %s" % (short(validator), short(old)))

    rc, out = ctx.runner.run(Cmd([a.genlayer_bin, "--version"]))
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", out) if rc == 0 else None
    if not m:
        ctx.report(FAIL, "genlayer CLI installed", "`%s --version` failed" % a.genlayer_bin)
    elif tuple(int(x) for x in m.groups()) < MIN_CLI:
        ctx.report(FAIL, "genlayer CLI has the two-step operator transfer",
                   "found %s, need %d.%d.%d or later: npm install -g genlayer"
                   % ((m.group(0),) + MIN_CLI))
    else:
        ctx.report(PASS, "genlayer CLI has the two-step operator transfer", m.group(0))
    if not os.access(ctx.node_bin, os.X_OK):
        ctx.report(FAIL, "Node binary", "%s is missing or not executable" % ctx.node_bin)
    n = ctx.env_override_count()
    if n is None:
        ctx.report(FAIL, "node.env override check", "could not count override names in %s" % a.env_file)
    elif n > 0:
        ctx.report(FAIL, "node.env does not override the operator",
                   "%s sets %s; remove that line by hand first, or the config change is ignored"
                   % (a.env_file, " or ".join(ENV_OVERRIDES)))
    else:
        ctx.report(PASS, "node.env does not override the operator", "checked names only, values never read")

    # node health
    if ctx.is_active():
        ctx.report(PASS, "Node service active", a.service)
    else:
        ctx.report(FAIL, "Node service active", "%s is not active; fix the node before rotating" % a.service)
    st = ctx.health()
    if st == 200:
        ctx.report(PASS, "Health endpoint", "/health on port %d returned 200" % c["ops_port"])
    else:
        ctx.report(FAIL, "Health endpoint", "/health on port %d returned %s" % (c["ops_port"], st))
    r = ctx.restarts()
    ctx.state.setdefault("restarts_before", r)
    ctx.report(INFO, "Service restarts since boot", str(r))
    procs = ctx.node_processes()
    if procs == 1:
        ctx.report(PASS, "Exactly one node process on this host")
    else:
        ctx.report(FAIL, "Exactly one node process on this host",
                   "found %s; two nodes with one operator key must never run at once" % procs)
    rc, out = ctx.runner.run(Cmd(["docker", "ps", "-q", "--filter", "name=^genlayer-node$"]))
    if rc == 0 and out.strip():
        ctx.report(FAIL, "No Docker-mode node container",
                   "a genlayer-node container is running; glv-rotate only handles the systemd install")

    # chain state
    info = ctx.validator_info()
    if not info:
        ctx.report(FAIL, "validator-info", "genlayer staking validator-info failed for %s" % validator)
        return
    chain_op, owner = info.get("operator"), info.get("owner")
    ctx.state["owner"] = owner
    if same(chain_op, old):
        ctx.report(PASS, "Chain operator matches config.yaml", short(chain_op))
    elif ctx.done("complete") and same(chain_op, ctx.state.get("new_operator")):
        ctx.report(INFO, "Chain already shows the new operator", short(chain_op))
    else:
        ctx.report(FAIL, "Chain operator matches config.yaml",
                   "chain %s, config.yaml %s; resolve this before rotating" % (chain_op, old))
    banned = str(info.get("banned", ""))
    if banned and banned != "Not banned":
        ctx.report(FAIL, "Validator not banned", "banned since epoch %s" % banned)
    else:
        ctx.report(PASS, "Validator not banned")

    accts = ctx.accounts()
    if accts is None:
        ctx.report(FAIL, "genlayer account list", "the genlayer CLI did not answer")
        return
    if same(accts.get(a.owner_account), owner):
        ctx.report(PASS, "Owner account in the CLI", "'%s' is the wallet owner" % a.owner_account)
    else:
        ctx.report(FAIL, "Owner account in the CLI",
                   "'%s' is %s but the wallet owner is %s" % (a.owner_account,
                                                              accts.get(a.owner_account), owner))
    new_addr = accts.get(a.new_operator_account) or ctx.state.get("new_operator")
    if new_addr:
        ctx.state["new_operator"] = new_addr
        problems = [w for w, bad in (("it is the current operator", same(new_addr, old)),
                                     ("it is the owner (use a separate hot key)", same(new_addr, owner)))
                    if bad]
        if problems:
            ctx.report(FAIL, "New operator is a fresh key", "; ".join(problems))
        else:
            ctx.report(PASS, "New operator account in the CLI",
                       "'%s' = %s" % (a.new_operator_account, new_addr))
        rc, out = ctx.runner.run(ctx.gl("staking", "validators", "--all", "--json"))
        data = parse_json_blob(out) if rc == 0 else None
        if data is None:
            ctx.report(WARN, "New operator unused by other validators",
                       "could not list validators; the chain will reject a used key at initiate")
        elif any(same(v.get("operator"), new_addr) for v in data.get("validators", [])):
            ctx.report(FAIL, "New operator unused by other validators",
                       "another validator wallet already uses %s" % new_addr)
        else:
            ctx.report(PASS, "New operator unused by current validators",
                       "past use cannot be checked from the CLI")
    elif a.create_operator:
        ctx.report(INFO, "New operator account", "'%s' will be created in step 1" % a.new_operator_account)
    else:
        ctx.report(FAIL, "New operator account in the CLI",
                   "no CLI account '%s'; create it or pass --create-operator" % a.new_operator_account)

    if not any(same(v, old) for v in accts.values()):
        ctx.report(WARN, "Old operator key kept in the CLI",
                   "no CLI account holds %s; keep its keystore backup until the rotation is verified"
                   % short(old))

    bal = ctx.balance(a.owner_account)
    if bal is None:
        ctx.report(FAIL, "Owner has gas", "could not read the owner's balance")
    elif bal < a.min_owner_gas:
        ctx.report(FAIL, "Owner has gas", "%s GEN, need at least %s GEN for two transactions"
                   % (bal, a.min_owner_gas))
    else:
        ctx.report(PASS, "Owner has gas", "%s GEN" % bal)
    if new_addr:
        nb = ctx.balance(a.new_operator_account)
        old_name = next((k for k, v in accts.items() if same(v, old)), None)
        ob = ctx.balance(old_name) if old_name else None
        if nb is not None and nb == 0 and (ob or 0) > 0 and not a.fund:
            ctx.report(WARN, "New operator funded",
                       "0 GEN while the old operator holds %s GEN; pass --fund AMOUNTgen if the "
                       "node pays gas from the operator" % ob)
        else:
            ctx.report(INFO, "New operator balance", "%s GEN" % nb)

    # timing
    rc, out = ctx.runner.run(ctx.gl("staking", "epoch-info"))
    mins = parse_next_epoch_minutes(out) if rc == 0 else None
    if mins is None:
        ctx.report(WARN, "Not near an epoch boundary", "epoch-info gave no next-epoch estimate")
    elif mins < a.epoch_margin and not a.ignore_epoch:
        ctx.report(FAIL, "Not near an epoch boundary",
                   "next epoch in about %d min (margin %d); wait, or pass --ignore-epoch"
                   % (mins, a.epoch_margin))
    else:
        ctx.report(PASS, "Not near an epoch boundary", "next epoch in about %d min" % mins)
    ctx.report(INFO, "Seated in an active round",
               "not detectable from the CLI or documented endpoints; the downtime window is "
               "kept to one stop/start, and the node simply misses duties during it")
    ctx.save_state()


# --- the plan ----------------------------------------------------------------
class Step:
    def __init__(self, sid, title, kind, cmds, why, rollback):
        self.id, self.title, self.kind, self.cmds, self.why, self.rollback = \
            sid, title, kind, cmds, why, rollback


def build_plan(ctx, with_secrets=True):
    """Every step, with the exact command it will run. Secrets are loaded lazily, so
    `plan` can show the lines without asking for passwords (placeholders shown)."""
    a = ctx.a
    V = ctx.validator()
    old = ctx.state.get("old_operator") or ctx.config()["operator"]
    new = ctx.state.get("new_operator") or "<new operator address>"
    pw = (lambda k: ctx.secret(k)) if with_secrets else \
        (lambda k: Secret("", {"owner": a.owner_password_file, "new": a.new_operator_password_file,
                               "node": a.node_password_file}[k] or "prompt"))
    steps = []
    if a.create_operator:
        steps.append(Step(
            "create_operator", "Create the new operator account in the CLI", "local",
            [ctx.gl("account", "create", "--name", a.new_operator_account, "--password", pw("new"),
                    "--no-set-active", net=False)],
            "A fresh hot key. The docs require an operator key no validator wallet has used.",
            "Nothing on chain yet. The new keystore stays in ~/.genlayer/keystores; delete it "
            "only if you abandon the rotation."))
    if a.fund:
        steps.append(Step(
            "fund_operator", "Send %s to the new operator" % a.fund, "chain",
            [ctx.gl("account", "send", new, a.fund, "--account", a.owner_account,
                    "--password", pw("owner"), chain=True)],
            "So the node can pay gas from the new operator once it signs.",
            "A transfer cannot be undone; it only moves GEN between your own wallets."))
    steps.append(Step(
        "backup", "Back up config.yaml, the node keystore and the CLI keystores", "local", [],
        "Copies go to %s/backup-<time>/ (mode 700). Contents are copied, never shown." % ctx.state_dir,
        "Nothing to undo."))
    steps.append(Step(
        "initiate", "Owner starts the operator transfer (on chain)", "chain",
        [ctx.gl("staking", "initiate-operator-transfer", V, new,
                "--operator-account", a.new_operator_account, "--operator-password", pw("new"),
                "--account", a.owner_account, "--password", pw("owner"), chain=True)],
        "The new key signs a possession proof; the owner submits it to the validator wallet. "
        "The old operator stays in charge, so the node keeps signing.",
        "The transfer is left PENDING, which is harmless: only the owner or the new key can "
        "complete it. To cancel it, the owner calls cancelOperatorTransfer() on the validator "
        "wallet; the genlayer CLI 0.40.3 has no command for that."))
    steps.append(Step(
        "stop_node", "Stop the node", "local", [Cmd(["systemctl", "stop", a.service])],
        "Downtime starts here. One process, one key: the old operator stops signing before "
        "anything else changes.",
        "systemctl start %s (glv-rotate does this for you on a failure)." % a.service))
    steps.append(Step(
        "import_key", "Import the new key into the node keystore", "local",
        [Cmd([ctx.node_bin, "account", "import", "--password", pw("node"),
              "--passphrase", pw("new"),
              "--path", os.path.join(ctx.cli_keystores, a.new_operator_account + ".json"),
              "-c", ctx.config_path, "--setup"], cwd=ctx.gl_dir)],
        "Same command as the kit's import-operator.sh. The old key stays in the keystore.",
        "glv-rotate moves the newly added keystore file(s) into the backup folder and starts "
        "the node on the old config."))
    steps.append(Step(
        "switch_config", "Point config.yaml at the new operator", "local", [],
        "operatorAddress: %s -> %s (one line, written atomically)." % (old, new),
        "Restore config.yaml from the backup (automatic on a later failure)."))
    steps.append(Step(
        "complete", "Complete the operator transfer (on chain) - POINT OF NO RETURN", "chain",
        [ctx.gl("staking", "complete-operator-transfer", V, "--account", a.owner_account,
                "--password", pw("owner"), chain=True)],
        "After this the chain only accepts the new operator. It fails if the wallet's "
        "operator-transfer delay has not passed yet.",
        "glv-rotate restores config.yaml and starts the node on the old operator. "
        "Once it succeeds there is no host-side rollback: the old key is no longer the operator, "
        "and the docs say an operator key must be unused, so rotating back to it may be refused."))
    steps.append(Step(
        "start_node", "Start the node with the new operator", "local",
        [Cmd(["systemctl", "start", a.service])],
        "Downtime ends here.",
        "Roll forward: read the logs, fix, start again. The old config would sign with a key "
        "the chain no longer accepts."))
    steps.append(Step(
        "verify", "Verify the chain and the node use the new operator", "check", [],
        "validator-info operator, service active and not restarting, /health 200, the new "
        "operator's nonce rising, the old operator's nonce flat.",
        "Read-only."))
    ident = identity_fields(a)
    if ident:
        steps.append(Step(
            "set_identity", "Update the validator identity (on chain)", "chain",
            [identity_cmd(ctx, None, pw)],
            "set-identity replaces the whole identity, so glv-rotate merges your changes with "
            "the current on-chain values before sending.",
            "Run set-identity again with the old values (they are saved in state.json)."))
    return steps


IDENTITY_FLAGS = (("moniker", "--moniker"), ("logoUri", "--logo-uri"), ("website", "--website"),
                  ("description", "--description"), ("email", "--email"),
                  ("twitter", "--twitter"), ("telegram", "--telegram"), ("github", "--github"))


def identity_fields(a):
    out = {k: getattr(a, "id_" + k) for k, _ in IDENTITY_FLAGS if getattr(a, "id_" + k) is not None}
    if a.extra_cid is not None:
        out["extraCid"] = a.extra_cid
    return out


def identity_cmd(ctx, current, pw):
    merged = dict(current or {})
    merged.update(identity_fields(ctx.a))
    argv = ["staking", "set-identity", ctx.validator()]
    for key, flag in IDENTITY_FLAGS:
        val = merged.get(key) if current is not None else identity_fields(ctx.a).get(key)
        if val:
            argv += [flag, val]
    if merged.get("extraCid"):
        argv += ["--extra-cid", merged["extraCid"]]
    argv += ["--account", ctx.a.owner_account, "--password", pw("owner")]
    return ctx.gl(*argv, chain=True)


def print_step(n, total, step):
    tag = {"chain": "ON CHAIN", "local": "THIS HOST", "check": "READ-ONLY"}[step.kind]
    print("\nStep %d/%d [%s] %s" % (n, total, tag, step.title))
    print("  Why: %s" % step.why)
    for c in step.cmds:
        print("  $ %s" % c.shown())
    print("  If it fails: %s" % step.rollback)


def cmd_plan(ctx):
    archive_finished(ctx)
    preflight(ctx)
    steps = build_plan(ctx, with_secrets=False)
    print("\nPlan (dry run: nothing below has been run)")
    for i, s in enumerate(steps, 1):
        print_step(i, len(steps), s)
    fails = [t for lvl, t in ctx.results if lvl == FAIL]
    print("\nPreflight: %d failure(s)." % len(fails))
    return EXIT_PREFLIGHT if fails else EXIT_OK


# --- step actions ------------------------------------------------------------
def do_backup(ctx):
    ts = time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(ctx.state_dir, "backup-" + ts)
    os.makedirs(dest, mode=0o700)
    shutil.copy2(ctx.config_path, os.path.join(dest, "config.yaml"))
    ks = ctx.keystore_dir()
    if os.path.isdir(ks):
        shutil.copytree(ks, os.path.join(dest, "node-keystore"), symlinks=True)
    if os.path.isdir(ctx.cli_keystores):
        shutil.copytree(ctx.cli_keystores, os.path.join(dest, "cli-keystores"), symlinks=True)
    for root, dirs, files in os.walk(dest):
        for d in dirs:
            os.chmod(os.path.join(root, d), 0o700)
        for f in files:
            os.chmod(os.path.join(root, f), 0o600)
    print("  Backed up to %s (config.yaml, node-keystore/, cli-keystores/)" % dest)
    print("  Copy this folder and your passwords to two places off this server.")
    ctx.mark("backup", backup_dir=dest,
             keystore_before=sorted(os.listdir(ks)) if os.path.isdir(ks) else [])


def run_chain(ctx, step, verify):
    """Print, confirm, then submit (or let the operator run it) and check the result."""
    cmd = step.cmds[0]
    choice = confirm_chain(ctx)
    if choice == "stop":
        raise Abort("stopped by the operator before %s" % step.id, EXIT_ABORT)
    if choice == "manual":
        print("  Run this in another terminal on this server:")
        print("    %s" % cmd.for_operator())
        ask("  Press Enter when it has finished: ")
        ok, detail = verify()
        if not ok:
            raise Abort("%s: %s" % (step.id, detail))
        print("  Confirmed: %s" % detail)
        return None
    rc, out = ctx.runner.run(cmd)
    tx = parse_tx_hash(out)
    if rc != 0:
        tail = "\n".join(out.strip().splitlines()[-4:])
        raise Abort("%s failed (exit %d): %s" % (step.id, rc, tail))
    ok, detail = verify()
    if not ok:
        raise Abort("%s: command succeeded but %s" % (step.id, detail))
    print("  Done%s. %s" % ((" (tx %s)" % tx) if tx else "", detail))
    return tx


def verify_initiated(ctx):
    p = ctx.pending_operator()
    if p is None:
        return True, "pending operator could not be read over RPC; relying on the CLI exit code"
    if same(p, ctx.state["new_operator"]):
        return True, "validator wallet shows pending operator %s" % short(p)
    return False, "validator wallet shows pending operator %s, expected %s" % (p, ctx.state["new_operator"])


def verify_completed(ctx):
    info = ctx.validator_info()
    op = (info or {}).get("operator")
    if same(op, ctx.state["new_operator"]):
        return True, "validator-info shows operator %s" % short(op)
    return False, "validator-info shows operator %s, expected %s" % (op, ctx.state["new_operator"])


def do_create(ctx, step):
    rc, out = ctx.runner.run(step.cmds[0])
    if rc != 0:
        raise Abort("account create failed: %s" % out.strip()[-300:])
    accts = ctx.accounts() or {}
    addr = accts.get(ctx.a.new_operator_account)
    if not addr:
        raise Abort("account create ran but '%s' is not in account list" % ctx.a.new_operator_account)
    ctx.mark("create_operator", new_operator=addr)
    print("  Created '%s' = %s" % (ctx.a.new_operator_account, addr))


def do_stop(ctx):
    ctx.state["stop_attempted"] = True
    ctx.save_state()
    rc, out = ctx.systemctl("stop")
    if rc != 0:
        raise Abort("systemctl stop failed: %s" % out.strip()[-300:])
    for _ in range(max(1, ctx.a.stop_wait)):
        if not ctx.is_active() and ctx.node_processes() == 0:
            break
        time.sleep(1)
    if ctx.is_active() or ctx.node_processes() != 0:
        raise Abort("the node is still running after systemctl stop")
    # read after the stop, so the node's own last transactions are already counted
    ctx.mark("stop_node", stopped_at=time.time(),
             nonce_old_before=ctx.nonce(ctx.state["old_operator"]))
    print("  Node stopped; no genlayernode process left.")


def do_import(ctx, step):
    ks = ctx.keystore_dir()
    before = set(os.listdir(ks)) if os.path.isdir(ks) else set()
    src = os.path.join(ctx.cli_keystores, ctx.a.new_operator_account + ".json")
    if not os.path.isfile(src):
        raise Abort("new operator keystore %s not found" % src)
    rc, out = ctx.runner.run(step.cmds[0])
    if rc != 0:
        raise Abort("genlayernode account import failed (exit %d): %s" % (rc, out.strip()[-300:]))
    after = set(os.listdir(ks)) if os.path.isdir(ks) else set()
    added = sorted(after - before)
    if not added:
        print("  Note: no new file appeared in %s (the key may already have been there)." % ks)
    ctx.mark("import_key", imported_files=added)
    print("  Imported into %s%s" % (ks, (" (" + ", ".join(added) + ")") if added else ""))


def write_config(ctx, text):
    path = ctx.config_path
    mode = statmod.S_IMODE(os.stat(path).st_mode)
    tmp = path + ".glv-rotate.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)
    ctx.cfg = None


def do_switch(ctx):
    with open(ctx.config_path) as fh:
        text = fh.read()
    write_config(ctx, replace_operator(text, ctx.state["new_operator"]))
    if not same(ctx.config()["operator"], ctx.state["new_operator"]):
        raise Abort("config.yaml did not take the new operator address")
    ctx.mark("switch_config")
    print("  config.yaml operatorAddress is now %s" % ctx.state["new_operator"])


def do_start(ctx):
    ctx.state["restarts_at_start"] = ctx.restarts()
    ctx.state["nonce_new_before"] = ctx.nonce(ctx.state["new_operator"])
    ctx.state["started_at"] = time.time()
    rc, out = ctx.systemctl("start")
    if rc != 0:
        raise Abort("systemctl start failed: %s" % out.strip()[-300:])
    ctx.mark("start_node")
    down = ctx.state["started_at"] - ctx.state.get("stopped_at", ctx.state["started_at"])
    print("  Node started. Downtime about %d s." % down)


# --- verification ------------------------------------------------------------
def verify(ctx):
    a = ctx.a
    new, old = ctx.state.get("new_operator"), ctx.state.get("old_operator")
    print("\nVerification")
    ok = True
    info = ctx.validator_info()
    if same((info or {}).get("operator"), new):
        ctx.report(PASS, "Chain operator is the new key", short(new))
    else:
        ctx.report(FAIL, "Chain operator is the new key", "validator-info shows %s"
                   % (info or {}).get("operator"))
        ok = False
    if same(ctx.config()["operator"], new):
        ctx.report(PASS, "config.yaml operator is the new key")
    else:
        ctx.report(FAIL, "config.yaml operator is the new key", ctx.config()["operator"])
        ok = False
    if a.settle:
        print("  Waiting %d s for the node to settle..." % a.settle)
        time.sleep(a.settle)
    if ctx.is_active():
        ctx.report(PASS, "Node service active")
    else:
        ctx.report(FAIL, "Node service active", "run: journalctl -u %s -n 100" % a.service)
        ok = False
    r0, r1 = ctx.state.get("restarts_at_start"), ctx.restarts()
    if r0 is not None and r1 is not None and r1 > r0:
        ctx.report(FAIL, "Node not restarting", "NRestarts went from %d to %d" % (r0, r1))
        ok = False
    else:
        ctx.report(PASS, "Node not restarting", "NRestarts %s" % r1)
    st = ctx.health()
    if st == 200:
        ctx.report(PASS, "Health endpoint", "200")
    else:
        ctx.report(FAIL, "Health endpoint", str(st))
        ok = False
    since = ctx.state.get("started_at")
    if since:
        rc, out = ctx.runner.run(Cmd(["journalctl", "-u", a.service, "--since", "@%d" % int(since),
                                      "--no-pager", "-o", "cat"]))
        bad = [ln for ln in out.splitlines() if re.search(r"\b(panic|fatal)\b", ln, re.I)]
        if bad:
            ctx.report(FAIL, "No fatal errors in the log since start", "%d line(s), e.g. %s"
                       % (len(bad), bad[0][:160]))
            ok = False
        else:
            ctx.report(PASS, "No fatal errors in the log since start")
        if new and new.lower() in out.lower():
            ctx.report(INFO, "Log mentions the new operator address")
    # signing evidence: the operator's nonce rises when the node sends transactions with it
    n0 = ctx.state.get("nonce_new_before")
    o0 = ctx.state.get("nonce_old_before")
    deadline = time.time() + a.watch
    n1 = ctx.nonce(new)
    while n0 is not None and n1 is not None and n1 <= n0 and time.time() < deadline:
        time.sleep(a.poll)
        n1 = ctx.nonce(new)
    if n0 is None or n1 is None:
        ctx.report(WARN, "New operator is signing", "could not read the nonce over RPC")
    elif n1 > n0:
        ctx.report(PASS, "New operator is signing", "%d transaction(s) sent since the restart" % (n1 - n0))
    else:
        ctx.report(WARN, "New operator is signing",
                   "no transaction from it in %d s; inconclusive if the validator had no duties. "
                   "Run `glv-rotate verify` again later." % a.watch)
    o1 = ctx.nonce(old) if old else None
    if o0 is not None and o1 is not None and o1 > o0:
        ctx.report(FAIL, "Old operator is silent",
                   "the old key sent %d transaction(s) after it was stopped here: another machine "
                   "may be running it. Find and stop it." % (o1 - o0))
        ok = False
    elif o0 is not None and o1 is not None:
        ctx.report(PASS, "Old operator is silent")
    if ok:
        ctx.mark("verify")
    return ok


def cmd_verify(ctx):
    if not ctx.state.get("new_operator"):
        raise Abort("no rotation in progress (state.json has no new operator)", EXIT_PREFLIGHT)
    return EXIT_OK if verify(ctx) else EXIT_FAIL


# --- rollback ----------------------------------------------------------------
def rollback(ctx, reason=""):
    st = ctx.state
    print("\nRollback%s" % ((" after: " + reason) if reason else ""))
    if ctx.done("complete"):
        print("  The on-chain transfer is COMPLETE, so the chain now accepts only the new operator.")
        print("  Going back to the old config would make the node sign with a key the chain")
        print("  rejects. Roll forward instead:")
        print("    1. journalctl -u %s -n 200 --no-pager   (find why it failed)" % ctx.a.service)
        print("    2. check config.yaml operatorAddress is %s" % st.get("new_operator"))
        print("    3. re-run the key import if the node cannot find the key, then")
        print("       systemctl start %s and sudo glv-rotate verify" % ctx.a.service)
        print("  If the new key itself is bad, rotate again to another FRESH key with glv-rotate run.")
        return False
    steps = []
    if ctx.done("switch_config"):
        steps.append(("restore config.yaml from %s" % st.get("backup_dir"), restore_config))
    if ctx.done("import_key") and st.get("imported_files"):
        steps.append(("move the newly imported key file(s) %s out of the node keystore into %s"
                      % (", ".join(st["imported_files"]), st.get("backup_dir")), remove_imported))
    if (ctx.done("stop_node") or st.get("stop_attempted")) and not ctx.is_active():
        steps.append(("systemctl start %s (old operator)" % ctx.a.service, restart_old))
    if not steps:
        print("  Nothing to undo on this host.")
    for title, fn in steps:
        print("  - %s" % title)
    if steps and not confirm_local(ctx, "rollback"):
        print("  Rollback not run. Do the steps above by hand.")
        return False
    for title, fn in steps:
        fn(ctx)
    if ctx.done("initiate"):
        print("  The on-chain transfer to %s is still PENDING. That is safe: only the owner or"
              % st.get("new_operator"))
        print("  the new key can complete it. To cancel it, the owner must call")
        print("  cancelOperatorTransfer() on the validator wallet %s;" % ctx.validator())
        print("  the genlayer CLI 0.40.3 has no command for that. Or finish later with")
        print("  sudo glv-rotate run (same options): it resumes at the stop step.")
    st.pop("stop_attempted", None)
    st["rolled_back"] = [s for s in st.get("done", []) if s in ("switch_config", "import_key",
                                                                 "stop_node")]
    st["done"] = [s for s in st.get("done", []) if s not in st["rolled_back"]]
    ctx.save_state()
    return True


def restore_config(ctx):
    src = os.path.join(ctx.state["backup_dir"], "config.yaml")
    with open(src) as fh:
        write_config(ctx, fh.read())
    print("  config.yaml restored (operator %s)" % ctx.config()["operator"])


def remove_imported(ctx):
    ks = ctx.keystore_dir()
    dest = os.path.join(ctx.state["backup_dir"], "removed-from-node-keystore")
    os.makedirs(dest, mode=0o700, exist_ok=True)
    for f in ctx.state.get("imported_files", []):
        p = os.path.join(ks, f)
        if os.path.exists(p):
            shutil.move(p, os.path.join(dest, f))
    print("  Imported key file(s) moved to %s" % dest)


def restart_old(ctx):
    rc, out = ctx.systemctl("start")
    if rc != 0 or not ctx.is_active():
        print("  !! systemctl start failed. Start the node by hand: systemctl start %s" % ctx.a.service)
        return
    print("  Node running again on the old operator.")


def cmd_rollback(ctx):
    if not ctx.state.get("done"):
        print("No rotation in progress.")
        return EXIT_OK
    return EXIT_OK if rollback(ctx) else EXIT_FAIL


# --- the wizard ----------------------------------------------------------------
def archive_finished(ctx):
    """A finished rotation's state is kept as state-<time>.json; the next run starts clean."""
    if ctx.state.get("finished"):
        dest = os.path.join(ctx.state_dir, "state-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        os.replace(ctx.state_path, dest)
        print("Previous rotation (finished %s) archived to %s" % (ctx.state["finished"], dest))
        ctx.state = {}


def cmd_run(ctx):
    archive_finished(ctx)
    if ctx.done("complete"):
        # the chain already moved to the new operator: no preflight against the old one,
        # just finish the remaining steps (start, verify, identity)
        print("\nThe on-chain transfer to %s is already complete; resuming after it."
              % ctx.state.get("new_operator"))
    else:
        preflight(ctx)
        fails = [t for lvl, t in ctx.results if lvl == FAIL]
        if fails:
            print("\nPreflight failed (%d). Nothing was changed." % len(fails))
            return EXIT_PREFLIGHT
    steps = build_plan(ctx, with_secrets=True)
    print("\nThe full plan:")
    for i, s in enumerate(steps, 1):
        print("  %2d. [%s] %s%s" % (i, s.kind, s.title, "  (done)" if ctx.done(s.id) else ""))
    ctx.state.setdefault("started", datetime.datetime.now().isoformat(timespec="seconds"))
    ctx.save_state()
    total = len(steps)
    for i, step in enumerate(steps, 1):
        if ctx.done(step.id):
            continue
        if step.id in ("initiate", "fund_operator", "complete", "set_identity") \
                and not ctx.state.get("new_operator"):
            raise Abort("no new operator address yet")
        # rebuild so commands carry the address made in an earlier step
        step = next(s for s in build_plan(ctx) if s.id == step.id)
        print_step(i, total, step)
        try:
            if step.kind == "chain":
                execute_chain(ctx, step)
            elif step.kind == "check":
                if not verify(ctx):
                    print("\nVerification found problems. The transfer is complete, so fix "
                          "forward (see above), then run: sudo glv-rotate verify")
                    return EXIT_FAIL
            else:
                if not confirm_local(ctx, step.title):
                    raise Abort("stopped by the operator before %s" % step.id, EXIT_ABORT)
                {"create_operator": lambda: do_create(ctx, step),
                 "backup": lambda: do_backup(ctx),
                 "stop_node": lambda: do_stop(ctx),
                 "import_key": lambda: do_import(ctx, step),
                 "switch_config": lambda: do_switch(ctx),
                 "start_node": lambda: do_start(ctx)}[step.id]()
        except Abort as e:
            print("\n!! %s" % e)
            if any(ctx.done(s) for s in ("initiate", "stop_node", "import_key", "switch_config")) \
                    or ctx.state.get("stop_attempted"):
                rollback(ctx, str(e))
            return e.code
    print("\nRotation complete. Operator is now %s." % ctx.state["new_operator"])
    print("Keep the backup in %s until you have copied the new keystore and its password off "
          "this server." % ctx.state.get("backup_dir"))
    print("Update any dashboard, monitor or note that lists the operator address.")
    ctx.state["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    ctx.save_state()
    return EXIT_OK


def execute_chain(ctx, step):
    if step.id == "initiate":
        run_chain(ctx, step, lambda: verify_initiated(ctx))
        ctx.mark("initiate")
    elif step.id == "complete":
        if not ctx.a.yes:
            print("  This is the point of no return for the old operator key.")
        run_chain(ctx, step, lambda: verify_completed(ctx))
        ctx.mark("complete")
    elif step.id == "fund_operator":
        before = ctx.balance(ctx.a.new_operator_account)

        def funded():
            after = ctx.balance(ctx.a.new_operator_account)
            return (after is not None and (before is None or after > before),
                    "new operator balance %s GEN" % after)
        run_chain(ctx, step, funded)
        ctx.mark("fund_operator")
    elif step.id == "set_identity":
        info = ctx.validator_info() or {}
        current = info.get("identity") or {}
        ctx.state["identity_before"] = current
        cmd = identity_cmd(ctx, current, lambda k: ctx.secret(k))
        step.cmds = [cmd]
        print("  Merged with the current identity:")
        print("  $ %s" % cmd.shown())
        if "extraCid" not in identity_fields(ctx.a):
            print("  Note: validator-info does not show extraCid, so any existing extraCid is "
                  "cleared unless you pass --extra-cid.")

        def applied():
            ident = (ctx.validator_info() or {}).get("identity") or {}
            want = identity_fields(ctx.a)
            miss = [k for k, v in want.items() if k != "extraCid" and v and ident.get(k) != v]
            return (not miss, "identity fields %s" % ("updated" if not miss else "missing: " + ", ".join(miss)))
        run_chain(ctx, step, applied)
        ctx.mark("set_identity")


def cmd_status(ctx):
    if not ctx.state:
        print("No rotation recorded in %s" % ctx.state_path)
        return EXIT_OK
    print(json.dumps(ctx.state, indent=2, sort_keys=True))
    return EXIT_OK


# --- CLI ---------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(prog="glv-rotate", description=__doc__.split("\n\n")[0])
    p.add_argument("--version", action="version", version="glv-rotate " + VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    for name, helptext in (("plan", "preflight checks and the exact command list; changes nothing"),
                           ("run", "the rotation wizard"),
                           ("verify", "check chain and node agree on the new operator"),
                           ("rollback", "undo the host-side steps of an unfinished rotation"),
                           ("status", "show saved progress")):
        s = sub.add_parser(name, help=helptext)
        g = s.add_argument_group("accounts")
        g.add_argument("--validator", help="validator wallet address (default: config.yaml)")
        g.add_argument("--owner-account", default="owner", help="CLI account of the wallet owner")
        g.add_argument("--new-operator-account", default="operator-new",
                       help="CLI account name of the incoming operator")
        g.add_argument("--create-operator", action="store_true",
                       help="create the new operator account with `genlayer account create`")
        g.add_argument("--fund", metavar="AMOUNT", help="send this much from the owner to the "
                       "new operator, e.g. 5gen")
        g = s.add_argument_group("passwords (files must be readable by their owner only)")
        g.add_argument("--owner-password-file")
        g.add_argument("--new-operator-password-file")
        g.add_argument("--node-password-file", help="file holding the node keystore password "
                       "(GENLAYERNODE_PASSWORD); glv-rotate never opens node.env")
        g = s.add_argument_group("host")
        g.add_argument("--gl-dir", default="/opt/genlayer/current")
        g.add_argument("--env-file", default="/opt/genlayer/node.env")
        g.add_argument("--service", default=SERVICE)
        g.add_argument("--cli-home", help="home folder of the genlayer CLI (default: yours)")
        g.add_argument("--state-dir", default="/root/glv-rotate")
        g.add_argument("--genlayer-bin", default="genlayer")
        g.add_argument("--allow-non-root", action="store_true", help=argparse.SUPPRESS)
        g = s.add_argument_group("chain")
        g.add_argument("--network", default=DEFAULT_NETWORK)
        g.add_argument("--rpc", help="RPC URL (passed to the CLI; also used for nonce reads)")
        g = s.add_argument_group("safety")
        g.add_argument("--epoch-margin", type=int, default=30,
                       help="refuse within this many minutes of the next epoch")
        g.add_argument("--ignore-epoch", action="store_true")
        g.add_argument("--min-owner-gas", type=float, default=1.0)
        g.add_argument("--settle", type=int, default=120, help="seconds to watch restarts")
        g.add_argument("--watch", type=int, default=900, help="seconds to wait for the new "
                       "operator's first transaction")
        g.add_argument("--poll", type=int, default=15)
        g.add_argument("--stop-wait", type=int, default=30)
        g.add_argument("--yes", action="store_true",
                       help="confirm every step, including on-chain transactions")
        g = s.add_argument_group("identity (optional; merged with the current on-chain identity)")
        for key, flag in IDENTITY_FLAGS:
            g.add_argument(flag, dest="id_" + key)
        g.add_argument("--extra-cid")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        ctx = Ctx(args)
        fn = {"plan": cmd_plan, "run": cmd_run, "verify": cmd_verify,
              "rollback": cmd_rollback, "status": cmd_status}[args.command]
        print("glv-rotate %s - %s" % (VERSION, args.command))
        return fn(ctx)
    except Abort as e:
        print("\n!! %s" % scrub(str(e)))
        return e.code
    except KeyboardInterrupt:
        print("\nInterrupted. Run `sudo glv-rotate status` to see where it stopped, and "
              "`sudo glv-rotate rollback` to undo host-side steps.")
        return EXIT_ABORT


if __name__ == "__main__":
    sys.exit(main())
