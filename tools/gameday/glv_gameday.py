#!/usr/bin/env python3
"""glv-gameday: launch-day runbook, incident playbooks and game-day drills for a
GenLayer validator.

  gates                 list every launch gate and check, with its references
  launch                walk the gates on this host: read-only checks, your
                        confirmations, pass/fail with timestamps, GO / NO-GO
  playbooks             list the incident playbooks
  playbook NAME         print one playbook
  drill list            list the tabletop and technical drills
  drill show ID         print a drill's facilitator script
  drill run ID          run a drill: tabletop (interactive, scored) or technical
                        (through glv-chaos, dry run unless --live)
  drill score FILE      score a drill record or a glv-chaos report
  aar FILE              after-action report from a drill record

Read-only by design. The launch checks run a fixed list of read-only commands, and
reuse glv-doctor and glv-llm-chain from this kit instead of re-implementing them.
They never open node.env, keystores, password files or the ntfy topic: key NAMES
come from a `grep -o` that prints only `NAME=`. Every detail is passed through a
redactor (wallet addresses shortened, IP addresses and token-like strings removed)
before it is printed or recorded. Technical drills hand over to glv-chaos, which
keeps its own guards, dead-man timer and dry-run default.

Python 3.8+, standard library; PyYAML (python3-yaml, installed by the kit) is used
when present to read config.yaml and the GenVM LLM config.
"""

import argparse
import fnmatch
import glob
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.request

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
DOCTOR = os.path.join(KIT, "tools", "glv-doctor", "glv_doctor.py")
CHAOS = os.path.join(KIT, "tools", "chaos", "glv_chaos.py")
LLM_CHAIN = os.path.join(KIT, "tools", "llm-chain", "glv_llm_chain.py")
PLAYBOOK_DIR = os.path.join(HERE, "playbooks")
DRILL_DIR = os.path.join(HERE, "drills")
TEMPLATE_DIR = os.path.join(HERE, "templates")

PASS, INFO, WARN, FAIL, SKIP = "pass", "info", "warn", "fail", "skip"
PENDING, CONFIRMED, DECLINED = "pending", "confirmed", "declined"

DOCS = "https://docs.genlayer.com"

# The two names-only greps (the same patterns glv-autopilot uses). With -o, grep
# prints only the matched text, "NAME=" or NAME="" for an empty value. Values never match.
ENV_NAMES_ALL = r"^(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*="
ENV_NAMES_EMPTY = r"^(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*=(\"\"|'')?[[:space:]]*$"
NAME_LINE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(\"\"|'')?\s*$")
ENV_REF = re.compile(r"\$\{ENV\[([A-Za-z_][A-Za-z0-9_]*)\]\}")

LLM_SIGNATURES = {
    "no valid backend detected": FAIL,          # GenVM llm/mod.rs: every backend switched off
    "could not detect key for backend": WARN,   # one backend switched off for an empty key
}


class Refused(Exception):
    """A command or a file outside what glv-gameday may touch."""


# --------------------------------------------------------------------------- redaction

_ADDR = re.compile(r"0x([0-9a-fA-F]{4})[0-9a-fA-F]{32}([0-9a-fA-F]{4})\b")
_LONGHEX = re.compile(r"0x[0-9a-fA-F]{41,}")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_TOKEN = re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b")
_KEYLIKE = re.compile(r"\b(sk|pk|rk)-[A-Za-z0-9_\-]{8,}")
_SAFE_IPS = {"127.0.0.1", "0.0.0.0"}


def redact(text):
    """Shorten wallet addresses; drop public IPs, API-key-like and token-like strings."""
    if text is None:
        return text
    s = str(text)
    s = _LONGHEX.sub("[REDACTED]", s)
    s = _ADDR.sub(lambda m: "0x%s...%s" % (m.group(1), m.group(2)), s)
    s = _KEYLIKE.sub("[REDACTED]", s)
    s = _TOKEN.sub("[REDACTED]", s)
    s = _IPV4.sub(lambda m: m.group(0) if (m.group(0) in _SAFE_IPS or m.group(0).startswith("172.16.")
                                           or m.group(0).startswith("127.")) else "[IP]", s)
    return s


def short(addr):
    a = str(addr or "")
    return "%s...%s" % (a[:6], a[-4:]) if re.match(r"^0x[0-9a-fA-F]{40}$", a) else redact(a)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


# --------------------------------------------------------------------------- hosts

SECRET_PATH = re.compile(r"(node\.env$|/\.env$|keystore|passw|\.ntfy_topic|/\.ssh/|clarke-failover\.env"
                         r"|telegram\.token|\.gl-autopilot|/\.genlayer/)", re.I)


def is_secret_path(path):
    return bool(SECRET_PATH.search(path or ""))


class LiveHost:
    """The real server. Every command passes through check_argv; every file read
    through check_read. Nothing here writes, except the record files glv-gameday
    itself owns (write_text, restricted to the record directory)."""

    simulated = False

    def __init__(self, record_dir=None):
        self.record_dir = record_dir
        self.log = []

    # gates ------------------------------------------------------------------
    def check_argv(self, argv):
        a = list(argv)
        if not a:
            raise Refused("empty command")
        p = a[0]
        ok = False
        if p == "systemctl" and len(a) >= 3 and a[1] in ("is-active", "is-enabled", "show"):
            ok = True
        elif p == "docker" and len(a) >= 2 and a[1] in ("inspect", "ps"):
            ok = True
        elif p == "ufw" and a[1:] == ["status", "verbose"]:
            ok = True
        elif p == "sshd" and a[1:] == ["-T"]:
            ok = True
        elif p == "journalctl" and len(a) >= 3 and a[1] == "-u":
            ok = True
        elif p == "genlayer" and (a[1:] == ["--version"] or a[1:3] in (["staking", "validator-info"],
                                                                     ["staking", "epoch-info"])):
            ok = True
        elif p == "sha256sum" and len(a) == 2 and not is_secret_path(a[1]):
            ok = True
        elif p == "grep" and len(a) == 5 and a[1:3] == ["-o", "-E"] and a[3] in (ENV_NAMES_ALL, ENV_NAMES_EMPTY):
            ok = True
        elif p in ("python3", sys.executable) and len(a) >= 2 and os.path.abspath(a[1]) in (DOCTOR, CHAOS):
            ok = True
        if not ok:
            raise Refused("not on glv-gameday's read-only list: %s" % p)
        for x in a[1:]:
            if p not in ("grep",) and is_secret_path(x) and not x.startswith("--"):
                raise Refused("argument names a secret path")
        return a

    def run(self, argv, timeout=60):
        a = self.check_argv(argv)
        self.log.append(a)
        try:
            p = subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                               universal_newlines=True, stdin=subprocess.DEVNULL)
            return p.returncode, p.stdout
        except FileNotFoundError:
            return 127, ""
        except subprocess.TimeoutExpired:
            return 124, ""

    def run_interactive(self, argv):
        """For glv-chaos drills: the operator sees chaos's own output live."""
        a = self.check_argv(argv)
        self.log.append(a)
        try:
            return subprocess.call(a)
        except FileNotFoundError:
            return 127

    def read_text(self, path):
        if is_secret_path(path):
            raise Refused("glv-gameday never opens %s" % os.path.basename(path))
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def stat(self, path):
        try:
            st = os.stat(path)
            return {"mode": st.st_mode & 0o7777, "uid": st.st_uid, "size": st.st_size, "mtime": st.st_mtime}
        except OSError:
            return None

    def listdir(self, path):
        try:
            return sorted(os.listdir(path))
        except OSError:
            return None

    def realpath(self, path):
        return os.path.realpath(path) if os.path.exists(path) else None

    def http_get(self, url, timeout=5):
        if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?/", url):
            raise Refused("glv-gameday only makes HTTP requests to this host")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "glv-gameday/" + VERSION})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(2_000_000).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            return (code or 0), ""

    def now(self):
        return time.time()

    def is_root(self):
        return hasattr(os, "geteuid") and os.geteuid() == 0

    def write_text(self, path, text, mode=0o600):
        d = os.path.dirname(path)
        os.makedirs(d, mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)


def _posix_to_py(pattern):
    return pattern.replace("[[:space:]]", r"\s")


class SimHost(LiveHost):
    """A simulated validator host loaded from a JSON fixture. Used by the tests and
    by `--sim` for a no-server walkthrough. It never runs a real command and never
    opens a socket. Secret files may exist in the fixture (to prove they are never
    read): read_text refuses them exactly like the live host does."""

    simulated = True

    def __init__(self, world, record_dir=None, clock=None):
        super().__init__(record_dir)
        self.w = world
        self.reads = []
        self.http_calls = []
        self._clock = clock
        self.written = {}

    def run(self, argv, timeout=60):
        a = self.check_argv(argv)
        self.log.append(a)
        if a[0] == "grep":
            text = self.w.get("files", {}).get(a[4])
            if text is None:
                return 2, ""
            rx = re.compile(_posix_to_py(a[3]))
            hits = [rx.match(ln).group(0) for ln in text.splitlines() if rx.match(ln)]
            return (0 if hits else 1), "\n".join(hits) + ("\n" if hits else "")
        if a[0] == "sha256sum":
            text = self.w.get("files", {}).get(a[1])
            if text is None:
                return 1, "sha256sum: %s: No such file or directory\n" % a[1]
            return 0, "%s  %s\n" % (hashlib.sha256(text.encode()).hexdigest(), a[1])
        if a[0] in ("python3", sys.executable) and os.path.abspath(a[1]) == DOCTOR:
            doc = self.w.get("doctor")
            if doc is None:
                return 127, ""
            return int(doc.get("exit_code", 0)), json.dumps(doc)
        if a[0] in ("python3", sys.executable) and os.path.abspath(a[1]) == CHAOS:
            return self._chaos(a)
        joined = " ".join(a)
        cmds = self.w.get("commands", {})
        if joined in cmds:
            rc, out = cmds[joined]
            return rc, out
        for pat, (rc, out) in cmds.items():
            if "*" in pat and fnmatch.fnmatchcase(joined, pat):
                return rc, out
        return 127, ""

    def _chaos(self, a):
        """Simulated glv-chaos: writes the fixture's report to --report."""
        rep = dict(self.w.get("chaos_reports", {}).get(a[3] if len(a) > 3 else "", {}) or {})
        if not rep:
            return 2, "unknown experiment"
        live = "--i-understand" in a
        if not live:
            rep = {"tool": "glv-chaos", "mode": "dry-run", "experiment": rep.get("experiment", {}),
                   "result": {"verdict": "DRY_RUN", "would_refuse": self.w.get("chaos_would_refuse", [])}}
        if "--report" in a:
            self.written[a[a.index("--report") + 1]] = json.dumps(rep)
        return (0 if live and rep.get("result", {}).get("verdict") == "PASS" else 0 if not live else 1), ""

    def run_interactive(self, argv):
        rc, _ = self.run(argv)
        return rc

    def read_text(self, path):
        if is_secret_path(path):
            raise Refused("glv-gameday never opens %s" % os.path.basename(path))
        self.reads.append(path)
        if path in self.written:
            return self.written[path]
        return self.w.get("files", {}).get(path)

    def stat(self, path):
        m = self.w.get("modes", {}).get(path)
        if m is None:
            if path in self.w.get("files", {}) or path in self.w.get("dirs", {}):
                return {"mode": 0o644, "uid": 0, "size": len(self.w.get("files", {}).get(path, "")),
                        "mtime": self.now()}
            return None
        return {"mode": int(str(m), 8), "uid": 0, "size": 1, "mtime": self.now()}

    def listdir(self, path):
        d = self.w.get("dirs", {}).get(path)
        return None if d is None else sorted(d)

    def realpath(self, path):
        return self.w.get("links", {}).get(path, path if (path in self.w.get("files", {})
                                                          or path in self.w.get("dirs", {})) else None)

    def http_get(self, url, timeout=5):
        if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?/", url):
            raise Refused("glv-gameday only makes HTTP requests to this host")
        self.http_calls.append(url)
        st, body = self.w.get("http", {}).get(url, [0, ""])
        return st, body

    def now(self):
        if self._clock is not None:
            return self._clock()
        return float(self.w.get("now", 1800000000))

    def is_root(self):
        return bool(self.w.get("root", True))

    def write_text(self, path, text, mode=0o600):
        self.written[path] = text


# --------------------------------------------------------------------------- YAML helpers

def load_yaml_text(text):
    if text is None:
        return None
    try:
        import yaml
        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else None
    except ImportError:
        return None
    except Exception:  # noqa: BLE001  (a YAML error is reported by the caller)
        return {"__error__": True}


def dig(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def ver_tuple(v):
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(v or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def _load_llm_chain():
    spec = importlib.util.spec_from_file_location("glv_llm_chain", LLM_CHAIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class NamesOnly:
    """What glv-llm-chain's lint needs to know about keys: which NAMES are set.
    Built from the names-only grep, so no value is ever in this process."""

    known = True

    def __init__(self, names):
        self.names = set(names or ())

    def has(self, name):
        return name in self.names


# --------------------------------------------------------------------------- context

class Ctx:
    """Lazily collected facts, so each command runs once per launch walk."""

    def __init__(self, host, args):
        self.h, self.a, self._c = host, args, {}

    def once(self, key, fn):
        if key not in self._c:
            self._c[key] = fn()
        return self._c[key]

    # paths
    @property
    def install(self):
        return self.a.install_dir

    @property
    def config_path(self):
        return self.a.config or os.path.join(self.install, "current/configs/node/config.yaml")

    @property
    def env_file(self):
        return self.a.env_file or os.path.join(self.install, "node.env")

    @property
    def llm_path(self):
        return self.a.llm_config or os.path.join(self.install, "current/opt/genvm/current/config/genvm-module-llm.yaml")

    @property
    def web_path(self):
        return os.path.join(os.path.dirname(self.llm_path), "genvm-module-web.yaml")

    # facts
    def doctor(self):
        def get():
            if self.a.skip_doctor:
                return None
            argv = ["python3", DOCTOR, "--json", "--install-dir", self.install, "--config", self.config_path]
            if self.a.offline:
                argv.append("--offline")
            if self.a.pin:
                argv += ["--latest", self.a.pin]
            rc, out = self.h.run(argv, timeout=180)
            try:
                doc = json.loads(out[out.find("{"):])
                return {c["id"]: c for c in doc.get("checks", [])}
            except (ValueError, KeyError):
                return None
        return self.once("doctor", get)

    def config(self):
        return self.once("config", lambda: load_yaml_text(self.h.read_text(self.config_path)))

    def config_text(self):
        return self.once("config_text", lambda: self.h.read_text(self.config_path))

    def env_names(self):
        def get():
            if self.h.stat(self.env_file) is None:
                return None
            rc1, all_out = self.h.run(["grep", "-o", "-E", ENV_NAMES_ALL, self.env_file])
            rc2, empty_out = self.h.run(["grep", "-o", "-E", ENV_NAMES_EMPTY, self.env_file])
            if rc1 not in (0, 1) or rc2 not in (0, 1):
                return None

            def names(text):
                out = set()
                for ln in (text or "").splitlines():
                    m = NAME_LINE.match(ln.strip())
                    if m:
                        out.add(m.group(1))
                return out
            return names(all_out) - names(empty_out)
        return self.once("env_names", get)

    def llm(self):
        """(cfg dict or None, error text or None)."""
        def get():
            text = self.h.read_text(self.llm_path)
            if text is None:
                return None, "LLM config not found at %s" % self.llm_path
            cfg = load_yaml_text(text)
            if cfg is None:
                return None, "PyYAML is not installed (apt-get install python3-yaml)"
            if cfg.get("__error__"):
                return None, "the LLM config is not valid YAML"
            return cfg, None
        return self.once("llm", get)

    def llm_lint(self):
        def get():
            cfg, err = self.llm()
            if cfg is None:
                return None, None, err
            try:
                mod = _load_llm_chain()
            except Exception as e:  # noqa: BLE001
                return None, None, "could not load glv-llm-chain (%s)" % type(e).__name__
            names = self.env_names()
            secrets = NamesOnly(names) if names is not None else None
            findings, order = mod.lint(cfg, secrets)
            backends = [b for b in mod.backends_of(cfg)]
            usable = [b for b in backends if b.usable(secrets)]
            return {"findings": [f.as_dict() for f in findings],
                    "order": {k: ["%s:%s@%s" % (m.backend, m.name, mod.host_of(m.host)) for m in v]
                              for k, v in order.items()},
                    "backends": [{"name": b.name, "enabled": b.enabled, "host": mod.host_of(b.host),
                                  "key_env": b.key_env, "literal": b.literal_key,
                                  "usable": b in usable} for b in backends]}, mod, None
        return self.once("llm_lint", get)

    def journal_counts(self):
        def get():
            rc, out = self.h.run(["journalctl", "-u", self.a.unit, "--since", "-2h", "--no-pager", "-o", "cat"],
                                 timeout=60)
            if rc != 0:
                return None
            low = out.lower()
            return {sig: low.count(sig) for sig in LLM_SIGNATURES}   # counts only, never lines
        return self.once("journal", get)

    def validator_address(self):
        def get():
            t = self.h.read_text("/root/.gl-validator")
            if t and re.match(r"^\s*0x[0-9a-fA-F]{40}\s*$", t):
                return t.strip()
            v = dig(self.config(), "node", "validatorWalletAddress")
            return v if isinstance(v, str) and re.match(r"^0x[0-9a-fA-F]{40}$", v) else None
        return self.once("validator", get)

    def cli(self, *args):
        key = "cli:" + " ".join(args)

        def get():
            argv = ["genlayer"] + list(args)
            if args and args[0] == "staking":
                argv += ["--network", self.a.network]
            return self.h.run(argv, timeout=90)
        return self.once(key, get)


# --------------------------------------------------------------------------- gates and checks

GATES = [
    ("host", "1. Host hardening"),
    ("keys", "2. Key handling"),
    ("node", "3. Node install and version pin"),
    ("llm", "4. LLM configuration"),
    ("diversity", "5. Provider diversity"),
    ("monitoring", "6. Monitoring and alerting"),
    ("staking", "7. Staking and join"),
    ("golive", "8. Go / no-go"),
]

CHECKS = []


def check(cid, gate, title, blocker=True, refs=(), confirm=None):
    """Register an automatic check (a function) or a confirmation (confirm=text)."""
    def deco(fn):
        CHECKS.append({"id": cid, "gate": gate, "title": title, "blocker": blocker, "refs": list(refs),
                       "kind": "confirm" if confirm else "auto", "fn": fn, "confirm": confirm})
        return fn
    return deco


def confirmation(cid, gate, title, question, blocker=True, refs=()):
    CHECKS.append({"id": cid, "gate": gate, "title": title, "blocker": blocker, "refs": list(refs),
                   "kind": "confirm", "fn": None, "confirm": question})


R_DOCTOR = "../glv-doctor/README.md"
R_OPS = "../../docs/OPERATIONS.md"
R_ROTATE = "../glv-rotate/README.md"
R_QUANTUM = "../../research/quantum-exposure/README.md"
R_DVC = "../../research/docs-vs-code/README.md#the-llm-key-trap-in-detail-f01-f02"
R_MONO = "../../research/ai-monoculture/README.md"
R_LLMCHAIN = "../llm-chain/README.md"
R_MON = "../monitoring-pack/README.md"
R_AUTOPILOT = "../glv-autopilot/README.md"
R_CHAOS = "../chaos/README.md"
R_STRIKES = "../../research/three-strikes/README.md"
R_FAILOVER = "../../failover/README.md"
D_SETUP = DOCS + "/validators/setup-guide"
D_REQ = DOCS + "/validators/system-requirements"
D_UPGRADE = DOCS + "/validators/upgrade"
D_GENVM = DOCS + "/validators/genvm-configuration"
D_MONITOR = DOCS + "/validators/monitoring"
D_EPOCH0 = DOCS + "/validators/epoch-zero"
D_SLASH = DOCS + "/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing"


def from_doctor(ctx, ids, label):
    """Fold one or more glv-doctor results into one status. The doctor's own fix
    text is kept, so the remedy is written once, in the doctor."""
    doc = ctx.doctor()
    if doc is None:
        return SKIP, "glv-doctor did not run (run as root, or see --skip-doctor)", \
            "Run `sudo python3 tools/glv-doctor/glv_doctor.py` and read its %s checks." % label
    rank = {PASS: 0, SKIP: 1, WARN: 2, FAIL: 3}
    found = [doc[i] for i in ids if i in doc]
    if not found:
        return SKIP, "glv-doctor has no %s result" % label, ""
    worst = max(found, key=lambda c: rank.get(c.get("status"), 1))
    st = worst.get("status", SKIP)
    if st == PASS:
        return PASS, "; ".join("%s: %s" % (c.get("title"), c.get("detail")) for c in found), ""
    return st, "%s: %s" % (worst.get("title"), worst.get("detail")), worst.get("fix", "")


# ---- 1. host hardening -----------------------------------------------------------------

@check("host.baseline", "host", "Hardware meets the documented minimums", refs=[D_REQ, R_DOCTOR])
def c_host_baseline(ctx):
    return from_doctor(ctx, ["host.os", "host.cpu", "host.ram", "host.swap", "host.disk"], "host")


@check("host.ssh", "host", "SSH: keys only, no password logins", refs=[R_OPS])
def c_host_ssh(ctx):
    rc, out = ctx.h.run(["sshd", "-T"])
    if rc != 0 or not out.strip():
        return SKIP, "could not read the effective sshd settings (needs root)", "Run as root: `sshd -T | grep -E 'passwordauth|permitroot'`."
    kv = {}
    for ln in out.splitlines():
        p = ln.strip().split(None, 1)
        if len(p) == 2:
            kv[p[0].lower()] = p[1].strip().lower()
    if kv.get("passwordauthentication") == "yes":
        return FAIL, "password logins are allowed", \
            "Set `PasswordAuthentication no` in /etc/ssh/sshd_config.d/ and `systemctl reload ssh` (keep a second session open while you test)."
    if kv.get("permitrootlogin") == "yes":
        return WARN, "root may log in with a password-capable method (PermitRootLogin yes)", \
            "Use `PermitRootLogin prohibit-password`, or log in as a sudo user."
    return PASS, "password logins off; PermitRootLogin %s" % kv.get("permitrootlogin", "?"), ""


@check("host.firewall", "host", "Firewall on, inbound denied by default", refs=[R_DOCTOR])
def c_host_firewall(ctx):
    rc, out = ctx.h.run(["ufw", "status", "verbose"])
    if rc != 0:
        return SKIP, "ufw is not installed or not readable", "Use ufw or an equivalent; allow only SSH inbound."
    low = out.lower()
    if "status: active" not in low:
        return FAIL, "ufw is installed but inactive", "`ufw default deny incoming && ufw allow OpenSSH && ufw enable`."
    if "deny (incoming)" not in low and "reject (incoming)" not in low:
        return WARN, "ufw is active but the default incoming policy is not deny", "`ufw default deny incoming`."
    return PASS, "ufw active, default deny incoming", ""


@check("host.exposure", "host", "Node ports not open to the internet", refs=[R_DOCTOR])
def c_host_exposure(ctx):
    return from_doctor(ctx, ["net.exposure", "mon.alloy_ui"], "exposure")


@check("host.clock", "host", "Clock synchronised", refs=[R_DOCTOR])
def c_host_clock(ctx):
    return from_doctor(ctx, ["host.clock"], "clock")


@check("host.updates", "host", "Unattended security updates on", blocker=False, refs=[R_OPS])
def c_host_updates(ctx):
    rc, out = ctx.h.run(["systemctl", "is-enabled", "unattended-upgrades"])
    if out.strip() == "enabled":
        return PASS, "unattended-upgrades enabled", ""
    return WARN, "unattended-upgrades is %s" % (out.strip() or "not installed"), \
        "`apt-get install unattended-upgrades && dpkg-reconfigure -plow unattended-upgrades`. It patches the OS, not the node."


@check("host.bruteforce", "host", "SSH brute-force protection", blocker=False, refs=[R_OPS])
def c_host_bruteforce(ctx):
    rc, out = ctx.h.run(["systemctl", "is-active", "fail2ban"])
    if out.strip() == "active":
        return PASS, "fail2ban active", ""
    return WARN, "fail2ban is not active", "With key-only SSH this is defence in depth: `apt-get install fail2ban`."


confirmation("host.console", "host", "Out-of-band console works",
             "You can reach this server through your cloud provider's console (not SSH), "
             "and the cloud account has two-factor sign-in.", refs=[R_FAILOVER])


# ---- 2. key handling ---------------------------------------------------------------------

CLI_KEYSTORES = "/root/.genlayer/keystores"


@check("keys.owner_off_host", "keys", "Owner key is not on the validator server", refs=[D_SETUP, R_OPS, R_QUANTUM])
def c_keys_owner(ctx):
    names = ctx.h.listdir(CLI_KEYSTORES) or []
    owners = [n for n in names if "owner" in n.lower()]
    pw = [n for n in (ctx.h.listdir("/root") or []) if "owner" in n.lower() and "pass" in n.lower()]
    if owners or pw:
        what = []
        if owners:
            what.append("%d owner keystore file(s) in ~/.genlayer/keystores" % len(owners))
        if pw:
            what.append("an owner password file in /root")
        return FAIL, "; ".join(what) + " (file names only were read)", \
            "Move the owner keystore and its password off this server (hardware wallet or an offline machine). " \
            "The docs: the owner key 'never touches your server'. Only the operator key belongs here."
    if names is None:
        return SKIP, "could not list the CLI keystore folder", ""
    return PASS, "no owner keystore or owner password file found on this server (names checked, contents never opened)", ""


@check("keys.operator_present", "keys", "Operator keystore installed, owner-only permissions", refs=[D_SETUP])
def c_keys_operator(ctx):
    kdir = os.path.join(ctx.install, "current/data/node/keystore")
    names = ctx.h.listdir(kdir)
    if names is None:
        cfg_ks = dig(ctx.config(), "node", "keystoredir")
        return WARN, "no node keystore folder at the kit's default path%s" % (
            " (config sets keystoredir: %s)" % cfg_ks if cfg_ks else ""), \
            "Install the encrypted operator keystore as the docs show (Import the Operator Key), mode 600."
    if not names:
        return FAIL, "the node keystore folder is empty", "Import the operator keystore before starting the node."
    loose = []
    for n in names:
        st = ctx.h.stat(os.path.join(kdir, n))
        if st and st["mode"] & 0o077:
            loose.append(n)
    dst = ctx.h.stat(kdir)
    if loose or (dst and dst["mode"] & 0o077):
        return FAIL, "keystore files or folder readable by group/others", "`chmod 700 %s && chmod 600 %s/*`" % (kdir, kdir)
    return PASS, "%d keystore file(s), owner-only" % len(names), ""


@check("keys.secrets_file", "keys", "Secrets file is owner-only", refs=[R_DOCTOR])
def c_keys_env(ctx):
    return from_doctor(ctx, ["secrets.file"], "secrets")


@check("keys.config_addresses", "keys", "Operator and validator wallet set in config.yaml", refs=[D_SETUP])
def c_keys_addresses(ctx):
    cfg = ctx.config()
    if not cfg or cfg.get("__error__"):
        return FAIL, "config.yaml not readable or not valid YAML", "Check %s." % ctx.config_path
    op = dig(cfg, "node", "operatorAddress")
    vw = dig(cfg, "node", "validatorWalletAddress")
    bad = [n for n, v in (("operatorAddress", op), ("validatorWalletAddress", vw))
           if not (isinstance(v, str) and re.match(r"^0x[0-9a-fA-F]{40}$", v))]
    if bad:
        return FAIL, "missing or malformed: %s" % ", ".join(bad), "Set both from the wizard's summary."
    if op.lower() == vw.lower():
        return FAIL, "operatorAddress equals validatorWalletAddress", \
            "The validator wallet is the contract the join created; the operator is your hot key."
    return PASS, "operator %s, validator wallet %s" % (short(op), short(vw)), ""


@check("keys.rpc_url_clean", "keys", "No API key inside RPC URLs", refs=[D_SETUP])
def c_keys_url(ctx):
    text = ctx.config_text() or ""
    urls = re.findall(r"(?:https?|wss?)://[^\s\"']+", text)
    leaky = [u for u in urls if re.search(r"[?&](api[_-]?key|key|token)=|/[A-Za-z0-9_\-]{24,}(/|$)", u)]
    if leaky:
        return FAIL, "%d endpoint URL(s) in config.yaml look like they carry a key (not shown)" % len(leaky), \
            "Put the key in the environment (GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY), never in the URL: " \
            "a key in a URL ends up in logs and error texts (setup guide)."
    return PASS, "%d endpoint URL(s), none carries a key-like part" % len(urls), ""


confirmation("keys.owner_cold", "keys", "Owner key in cold storage",
             "The owner key lives on a hardware wallet or an offline machine, is used only for staking "
             "actions, and its backup is stored apart from the server.", refs=[D_SETUP, R_QUANTUM])
confirmation("keys.backup", "keys", "Operator keystore backed up and restore tested",
             "The encrypted operator keystore is backed up in two places that are not this server, the "
             "passphrase is stored separately, and you have tested a restore.", refs=[D_SETUP, R_OPS])
confirmation("keys.single_signer", "keys", "One signer per operator key",
             "No other machine runs a node with this operator key (a failover standby counts only if it is "
             "fenced, as the kit's failover does).", refs=[R_FAILOVER, D_SETUP])
confirmation("keys.rotation_rehearsed", "keys", "Operator rotation rehearsed",
             "You have run `glv-rotate plan` once and know the two on-chain steps and the transfer delay.",
             blocker=False, refs=[R_ROTATE])


# ---- 3. node install and version pin -----------------------------------------------------

@check("node.pin", "node", "Running release matches the version you pinned", refs=[D_UPGRADE, R_OPS])
def c_node_pin(ctx):
    target = ctx.h.realpath(os.path.join(ctx.install, "current"))
    running = os.path.basename(target) if target else None
    if not running:
        return FAIL, "%s/current does not point at a release folder" % ctx.install, \
            "Install the release next to the others and repoint the link (OPERATIONS.md section 4)."
    if not ctx.a.pin:
        return WARN, "running %s; no --pin given, so nothing to compare against" % running, \
            "Pass `--pin vX.Y.Z` with the version announced for your network."
    if ver_tuple(running) != ver_tuple(ctx.a.pin):
        return FAIL, "running %s, pinned %s" % (running, ctx.a.pin), \
            "Point %s/current at the pinned release, or update the pin if the announcement changed." % ctx.install
    rels = [n for n in (ctx.h.listdir(ctx.install) or []) if re.match(r"^v\d+\.\d+\.\d+", n)]
    others = sorted(set(rels) - {running})
    note = ("; previous release kept for rollback: %s" % others[-1]) if others else \
        "; first install, so rollback means reinstalling (keep the tarball)"
    return PASS, "running %s = pin%s" % (running, note), ""


@check("node.checksum", "node", "Release tarball matches its published SHA256", refs=[D_SETUP, R_OPS])
def c_node_checksum(ctx):
    v = ctx.a.pin or os.path.basename(ctx.h.realpath(os.path.join(ctx.install, "current")) or "")
    if not ver_tuple(v):
        return SKIP, "no version to check", "Pass --pin."
    tar = os.path.join(ctx.install, "genlayer-node-linux-amd64-%s.tar.gz" % v)
    sums = os.path.join(ctx.install, "genlayer-node_%s_SHA256SUMS" % v)
    stext = ctx.h.read_text(sums)
    if stext is None:
        return WARN, "no SHA256SUMS file for %s next to the releases" % v, \
            "Keep the sums file and tarball until launch is over, so the install can be re-verified."
    rc, out = ctx.h.run(["sha256sum", tar])
    if rc != 0:
        return WARN, "tarball for %s not found, cannot re-verify" % v, "Keep the tarball until launch is over."
    digest = out.split()[0] if out.split() else ""
    want = [ln.split()[0] for ln in stext.splitlines()
            if ln.strip().endswith(os.path.basename(tar)) and ln.split()]
    if not want:
        return WARN, "the sums file has no line for %s" % os.path.basename(tar), ""
    if digest != want[0]:
        return FAIL, "SHA256 of %s does NOT match the published sum" % os.path.basename(tar), \
            "Do not run this build. Download it again from the official bucket and re-check."
    return PASS, "%s matches its SHA256SUMS line" % os.path.basename(tar), ""


@check("node.version", "node", "Version accepted by glv-doctor", refs=[R_DOCTOR])
def c_node_version(ctx):
    return from_doctor(ctx, ["node.version"], "version")


@check("node.mode", "node", "node.mode is validator, chain id and manifest set", refs=[D_SETUP])
def c_node_mode(ctx):
    cfg = ctx.config()
    if not cfg or cfg.get("__error__"):
        return FAIL, "config.yaml not readable", ""
    mode = dig(cfg, "node", "mode")
    if mode != "validator":
        return FAIL, "node.mode is %r" % mode, "Set `node.mode: validator` explicitly (setup guide)."
    if not dig(cfg, "consensus", "chainid"):
        return FAIL, "consensus.chainid is not set", "Take it from the docs' network-specific configuration."
    mp = dig(cfg, "consensus", "manifestpath") or "configs/node/protocol-manifest.json"
    full = mp if mp.startswith("/") else os.path.join(ctx.install, "current", mp)
    if ctx.h.stat(full) is None:
        return FAIL, "protocol manifest missing at %s" % mp, "Save the network's protocol manifest there (setup guide)."
    return PASS, "validator mode, chain id %s, manifest present" % dig(cfg, "consensus", "chainid"), ""


@check("node.service", "node", "Node runs under supervision and starts on boot", refs=[R_DOCTOR])
def c_node_service(ctx):
    st, det, fix = from_doctor(ctx, ["node.running", "node.restarts", "node.logs"], "node")
    rc, out = ctx.h.run(["systemctl", "is-enabled", ctx.a.unit])
    if out.strip() not in ("enabled", "static") and st != FAIL:
        return WARN, "%s; but %s is not enabled at boot" % (det, ctx.a.unit), "`systemctl enable %s`" % ctx.a.unit
    return st, det, fix


@check("node.sync", "node", "Node is synced with the chain", refs=[R_DOCTOR])
def c_node_sync(ctx):
    return from_doctor(ctx, ["rpc.local", "consensus.chainid", "node.sync"], "sync")


@check("node.webdriver", "node", "GenVM webdriver healthy, capped and supervised", refs=[R_DOCTOR, D_GENVM])
def c_node_webdriver(ctx):
    st, det, fix = from_doctor(ctx, ["webdriver.health", "webdriver.watchdog"], "webdriver")
    rc, out = ctx.h.run(["docker", "inspect", "-f", "{{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}",
                         "genlayer-node-webdriver"])
    if rc == 0 and out.split():
        mem, pol = (out.split() + ["", ""])[:2]
        notes = []
        if mem == "0":
            notes.append("no memory cap")
        if pol in ("", "no"):
            notes.append("no restart policy")
        if notes and st == PASS:
            return WARN, "%s; %s" % (det, ", ".join(notes)), \
                "A memory cap keeps a heavy page render inside the container instead of pushing the node to OOM; " \
                "set `mem_limit` and `restart: unless-stopped` for the webdriver."
    return st, det, fix


confirmation("node.official_doctor", "node", "`genlayernode doctor` passes",
             "`./bin/genlayernode doctor` from the release folder passes every check, including its live LLM probe.",
             refs=[D_UPGRADE])


# ---- 4. LLM configuration -----------------------------------------------------------------

@check("llm.keys_match", "llm", "Every enabled LLM backend has its key (the OPENAIKEY/OPENROUTERKEY trap)",
       refs=[R_DVC, R_OPS, R_AUTOPILOT, R_LLMCHAIN])
def c_llm_keys(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, "Check %s exists; install python3-yaml." % ctx.llm_path
    names = ctx.env_names()
    if names is None:
        return SKIP, "could not list key names in the env file", "Run as root."
    enabled = [b for b in lint["backends"] if b["enabled"]]
    usable = [b for b in enabled if b["usable"]]
    read = {b["key_env"] for b in enabled if b["key_env"]}
    orphan = sorted(n for n in names if n.endswith("KEY") and n not in read and n in (
        "OPENROUTERKEY", "OPENAIKEY", "ANTHROPICKEY", "GEMINIKEY", "XAIKEY", "HEURISTKEY", "ATOMAKEY",
        "COMPUT3KEY", "IOINTELLIGENCEKEY", "LIBERTAI_API_KEY", "MORPHEUS_API_KEY", "UNHARDCODED_API_KEY"))
    if not usable:
        msg = "no enabled backend has its key set, so GenVM switches every backend off " \
              "('no valid backend detected') and the node votes Timeout on LLM transactions"
        if orphan:
            msg += "; %s is set but no enabled backend reads it" % ", ".join(orphan)
        return FAIL, msg, \
            "Use the release LLM config that reads your key (glv-autopilot offers this fix), or set the variable " \
            "the active config reads. See research/docs-vs-code F01/F02. A new key in node.env needs a full restart."
    if orphan:
        return WARN, "%d of %d enabled backend(s) usable; %s set but read by no enabled backend" % (
            len(usable), len(enabled), ", ".join(orphan)), \
            "Either enable a backend that reads it, or remove it so the config says what really runs."
    return PASS, "%d of %d enabled backend(s) have their key set (names only were read)" % (len(usable), len(enabled)), ""


@check("llm.no_literal_keys", "llm", "No API key typed into the LLM config", refs=[R_LLMCHAIN])
def c_llm_literal(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, ""
    lit = [b["name"] for b in lint["backends"] if b["literal"]]
    if lit:
        return FAIL, "backend(s) %s carry a literal key in the YAML (value not shown)" % ", ".join(lit), \
            "Replace with `key: ${ENV[NAME]}` and put the value in node.env (mode 600). Then rotate that key."
    return PASS, "every key is an ${ENV[...]} reference", ""


@check("llm.f02_route", "llm", "Keys go where you think (F02)", blocker=False, refs=[R_DVC])
def c_llm_f02(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, ""
    hits = [b for b in lint["backends"] if b["usable"] and b["key_env"] == "OPENAIKEY" and "openrouter.ai" in b["host"]]
    if hits:
        return WARN, "OPENAIKEY is sent to openrouter.ai by backend '%s'" % hits[0]["name"], \
            "If OPENAIKEY holds an OpenAI key, it will be refused there. Put an OpenRouter key in it, or use the " \
            "release config's openai backend. See docs-vs-code F02."
    return PASS, "no OPENAIKEY-to-OpenRouter routing in use", ""


@check("llm.config_lint", "llm", "glv-llm-chain lint has no failures", refs=[R_LLMCHAIN, D_GENVM])
def c_llm_lint(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, ""
    none_usable = not any(b["usable"] for b in lint["backends"])
    # L01 and L03 have their own checks; with no usable backend at all, L04 only repeats llm.keys_match
    skip = ("L01", "L03", "L04") if none_usable else ("L01", "L03")
    fails = [f for f in lint["findings"] if f["severity"] == "FAIL" and f["code"] not in skip]
    warns = [f for f in lint["findings"] if f["severity"] == "WARN" and f["code"] not in ("L03",)]
    if fails:
        return FAIL, "; ".join("%s %s" % (f["code"], f["message"]) for f in fails), fails[0].get("fix") or ""
    if warns:
        return WARN, "; ".join("%s %s" % (f["code"], f["message"]) for f in warns), warns[0].get("fix") or ""
    return PASS, "every request type (text, json, image-text, image-json) has a candidate", ""


@check("llm.journal", "llm", "No LLM-backend errors in the last 2 hours of the node log", refs=[R_DVC])
def c_llm_journal(ctx):
    counts = ctx.journal_counts()
    if counts is None:
        return SKIP, "could not read the node journal", "Run as root."
    worst = PASS
    parts = []
    for sig, sev in LLM_SIGNATURES.items():
        n = counts.get(sig, 0)
        if n:
            parts.append("%d x '%s'" % (n, sig))
            worst = FAIL if sev == FAIL else (WARN if worst == PASS else worst)
    if parts:
        return worst, "; ".join(parts) + " (counts only; log lines are not copied)", \
            "Match the key names the active config reads with node.env, then restart the node."
    return PASS, "neither signature seen", ""


@check("llm.web_policy", "llm", "Web module keeps its SSRF guard", blocker=False, refs=[D_GENVM])
def c_llm_web(ctx):
    text = ctx.h.read_text(ctx.web_path)
    if text is None:
        return SKIP, "genvm-module-web.yaml not found next to the LLM config", ""
    cfg = load_yaml_text(text) or {}
    allow = dig(cfg, "always_allow_hosts") or []
    if allow:
        return WARN, "always_allow_hosts lists %d host(s): Request calls to them skip the SSRF guard" % len(allow), \
            "Keep this list empty unless a contract you trust needs a private host (GenVM Configuration, Web Module)."
    return PASS, "always_allow_hosts is empty (the default)", ""


confirmation("llm.credit", "llm", "Provider credit and rate limits known",
             "Each provider account has credit for at least a week (or auto top-up), and you know its rate limit tier.",
             blocker=False, refs=[R_LLMCHAIN])


# ---- 5. provider diversity --------------------------------------------------------------

@check("diversity.providers", "diversity", "At least two usable providers on different hosts",
       refs=[R_MONO, R_LLMCHAIN, D_GENVM])
def c_div_providers(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, ""
    usable = [b for b in lint["backends"] if b["usable"]]
    hosts = sorted({b["host"] for b in usable})
    if len(usable) <= 1:
        return FAIL, "%d usable backend: no fallback. A 429 storm or an empty balance means Timeout votes" % len(usable), \
            "Add a second provider with its own key and credit (`glv_llm_chain.py chain`)."
    if len(hosts) == 1:
        return WARN, "%d usable backends, all through %s" % (len(usable), hosts[0]), \
            "One gateway outage or one empty balance still stops every call. Add a backend on a different provider."
    return PASS, "%d usable backends on %d hosts: %s" % (len(usable), len(hosts), ", ".join(hosts)), ""


@check("diversity.per_request", "diversity", "Each request type can fall back to another host",
       blocker=False, refs=[R_LLMCHAIN, R_MONO])
def c_div_request(ctx):
    lint, mod, err = ctx.llm_lint()
    if err:
        return SKIP, err, ""
    single = []
    for rtype, cands in lint["order"].items():
        hosts = {c.rsplit("@", 1)[-1] for c in cands}
        if len(hosts) < 2:
            single.append(rtype)
    if single:
        return WARN, "request type(s) with one host only: %s" % ", ".join(single), \
            "Add a model with the needed supports_json / supports_image flags on another provider."
    first = {r: (c[0].rsplit("@", 1)[-1] if c else "-") for r, c in lint["order"].items()}
    return PASS, "first try per type: %s" % ", ".join("%s->%s" % kv for kv in first.items()), ""


# ---- 6. monitoring ----------------------------------------------------------------------

@check("monitoring.alerts", "monitoring", "Phone alerts configured (down / stalled)", refs=[R_DOCTOR, "../../README.md"])
def c_mon_alerts(ctx):
    return from_doctor(ctx, ["mon.alerts"], "alerts")


@check("monitoring.endpoints", "monitoring", "/health and /metrics answer", refs=[D_MONITOR, R_DOCTOR])
def c_mon_endpoints(ctx):
    return from_doctor(ctx, ["ops.health", "ops.metrics"], "ops")


@check("monitoring.metrics_path", "monitoring", "Metrics reach the monitoring container (the ufw incident)",
       blocker=False, refs=[R_DOCTOR, R_MON])
def c_mon_path(ctx):
    return from_doctor(ctx, ["mon.metrics_path", "mon.alloy"], "metrics path")


@check("monitoring.rules", "monitoring", "monitoring-pack alert rules loaded", blocker=False, refs=[R_MON])
def c_mon_rules(ctx):
    st, body = ctx.h.http_get("http://127.0.0.1:9090/api/v1/rules")
    if st != 200:
        return WARN, "no Prometheus on 127.0.0.1:9090", \
            "Load tools/monitoring-pack (its docker-compose.yml runs the stack on 127.0.0.1)."
    want = ("GenLayerNodeBlocksBehind", "HostDiskSpaceCritical", "GenLayerConsensusSubmitFailing",
            "WebdriverContainerMissing", "GenLayerChainRPCUnreachable")
    missing = [w for w in want if w not in body]
    if missing:
        return WARN, "Prometheus is up but these rules are missing: %s" % ", ".join(missing), \
            "Copy tools/monitoring-pack/prometheus/rules/*.yml into Prometheus and reload."
    return PASS, "the pack's key alerts are loaded (%s)" % ", ".join(want), ""


@check("monitoring.autopilot", "monitoring", "glv-autopilot watching (optional)", blocker=False, refs=[R_AUTOPILOT])
def c_mon_autopilot(ctx):
    rc, out = ctx.h.run(["systemctl", "is-active", "glv-autopilot"])
    if out.strip() == "active":
        return PASS, "glv-autopilot active", ""
    return INFO, "glv-autopilot not running (optional)", "It explains alerts in plain words on Telegram and fixes only after YES."


confirmation("monitoring.test_alert", "monitoring", "A test alert reached a phone today",
             "You sent a test alert today (ntfy, Telegram or your pager) and a person saw it within 5 minutes.",
             refs=[R_MON])


# ---- 7. staking and join ----------------------------------------------------------------

@check("staking.cli", "staking", "GenLayer CLI new enough for the current join flow", blocker=False, refs=[D_SETUP])
def c_stk_cli(ctx):
    rc, out = ctx.cli("--version")
    v = ver_tuple(out)
    if rc != 0 or not v:
        return INFO, "genlayer CLI not on this server (fine if you stake from another machine)", \
            "Where you run it: `npm install -g genlayer@latest`; the docs need 0.40.1 or later."
    if v < (0, 40, 1):
        return FAIL, "genlayer CLI %d.%d.%d is older than 0.40.1" % v, "`npm install -g genlayer@latest`."
    return PASS, "genlayer CLI %d.%d.%d" % v, ""


def _validator_info(ctx):
    v = ctx.validator_address()
    if not v:
        return None, "no validator wallet address (in /root/.gl-validator or config.yaml)"
    if ctx.a.offline:
        return None, "--offline: on-chain reads skipped"
    rc, out = ctx.cli("staking", "validator-info", v, "--json")
    if rc != 0:
        return None, "`genlayer staking validator-info` failed or the CLI is not here"
    s, e = out.find("{"), out.rfind("}")
    try:
        return json.loads(out[s:e + 1]), None
    except ValueError:
        return None, "could not parse validator-info output"


def _gen_amount(text):
    m = re.search(r"([\d][\d,]*(?:\.\d+)?)\s*GEN", str(text or ""), re.I)
    return float(m.group(1).replace(",", "")) if m else None


@check("staking.registered", "staking", "Validator registered; operator on chain matches config",
       refs=[D_SETUP, R_ROTATE])
def c_stk_registered(ctx):
    info, why = _validator_info(ctx)
    if info is None:
        return SKIP, why, "Run `genlayer staking validator-info <validator wallet> --network %s` yourself." % ctx.a.network
    op = str(info.get("operator") or "")
    cfg_op = str(dig(ctx.config(), "node", "operatorAddress") or "")
    if op and cfg_op and op.lower() != cfg_op.lower():
        return FAIL, "chain operator %s differs from config operatorAddress %s" % (short(op), short(cfg_op)), \
            "If you rotated, finish the transfer (`glv-rotate verify`); otherwise fix config.yaml. Never run two nodes on one operator."
    if "pendingOperator" in info and info.get("pendingOperator"):
        return WARN, "an operator transfer is pending (%s)" % short(info["pendingOperator"]), \
            "Complete or cancel it before launch (`glv-rotate status`)."
    return PASS, "registered; operator %s matches config" % short(op), ""


@check("staking.standing", "staking", "Not banned or quarantined", refs=[D_SLASH, R_STRIKES])
def c_stk_standing(ctx):
    info, why = _validator_info(ctx)
    if info is None:
        return SKIP, why, ""
    banned = str(info.get("banned") or "")
    if banned and not banned.lower().startswith("not"):
        return FAIL, "validator-info says: %s" % redact(banned), \
            "Do not restart in a loop. Read the ban-until epoch and fix the cause (usually downtime) first."
    q = str(info.get("quarantined") or "")
    if q and not q.lower().startswith("not") and q.lower() not in ("false", "no", "none"):
        return FAIL, "validator-info shows a quarantine: %s" % redact(q), "See the slashing page on quarantine."
    return PASS, "not banned%s" % ("" if not q else ", not quarantined"), ""


@check("staking.stake", "staking", "Self-stake at or above the deployed minimum", refs=[D_SETUP, D_EPOCH0])
def c_stk_stake(ctx):
    info, why = _validator_info(ctx)
    if info is None:
        return SKIP, why, ""
    stake = _gen_amount(info.get("vStake") or info.get("selfStake"))
    rc, out = ctx.cli("staking", "epoch-info")
    m = re.search(r"Current Epoch:\s*(\d+)", out or "")
    epoch = int(m.group(1)) if m else None
    mm = re.search(r"min[^\n:]*stake[^\n:]*:\s*([\d,\.]+)", out or "", re.I)
    minimum = float(mm.group(1).replace(",", "")) if mm else ctx.a.min_stake
    if stake is None:
        return SKIP, "could not read the self-stake", ""
    if minimum is None:
        return WARN, "self-stake %s GEN; the deployed minimum was not readable here" % format(stake, ",.0f"), \
            "Read it with `genlayer staking epoch-info` (the docs: 42,000 is a default, not a guarantee) and pass --min-stake."
    pend = str(info.get("selfStakePendingDeposits") or "None")
    if stake < minimum:
        note = " (epoch 0: allowed now, but top up before epoch 2 or the stake carries no weight)" if epoch == 0 else ""
        return (WARN if epoch == 0 else FAIL), "self-stake %s GEN is below the minimum %s GEN%s" % (
            format(stake, ",.0f"), format(minimum, ",.0f"), note), \
            "Top up from the owner: `genlayer staking validator-deposit <wallet> --amount <n>gen --account owner`."
    extra = "" if pend in ("None", "", "0") else "; pending deposits: %s (they activate with the epoch)" % redact(pend)
    return PASS, "self-stake %s GEN >= minimum %s GEN%s%s" % (
        format(stake, ",.0f"), format(minimum, ",.0f"), extra, "; epoch %d" % epoch if epoch is not None else ""), ""


confirmation("staking.identity", "staking", "On-chain identity complete",
             "Your identity (moniker, website, contact) is set with every field, because each set-identity "
             "call replaces the whole identity.", blocker=False, refs=[D_SETUP])
confirmation("staking.gas", "staking", "Operator has gas",
             "The operator address holds enough GEN for gas, and someone owns topping it up.", refs=[R_AUTOPILOT])


# ---- 8. go / no-go ----------------------------------------------------------------------

@check("golive.drill", "golive", "A game-day drill was run in the last 14 days", blocker=False, refs=["DRILLS.md", R_CHAOS])
def c_go_drill(ctx):
    d = ctx.a.record_dir
    names = ctx.h.listdir(d) or []
    now = ctx.h.now()
    recent = []
    for n in names:
        if n.startswith("drill-") and n.endswith(".json"):
            st = ctx.h.stat(os.path.join(d, n))
            if st and now - st["mtime"] <= 14 * 86400:
                recent.append(n)
    if recent:
        return PASS, "%d drill record(s) in the last 14 days" % len(recent), ""
    return WARN, "no drill record in %s from the last 14 days" % d, \
        "Run one tabletop before launch: `glv_gameday.py drill run tt-llm-429-storm` (about 20 minutes)."


confirmation("golive.oncall", "golive", "On-call named for the first 48 hours",
             "A named person (and a backup) will answer alerts for the first 48 hours, with this kit's "
             "playbooks open.", refs=["playbooks/README.md"])
confirmation("golive.rollback", "golive", "Rollback known for every change made today",
             "For every change made today you can name the one-line undo (release link, config backup, key).",
             refs=[R_OPS])
confirmation("golive.comms", "golive", "Comms channel and template ready",
             "You know where you will post status updates (your delegators, the GenLayer operator channel) and "
             "have the template in templates/comms.md.", blocker=False, refs=["templates/comms.md"])


# --------------------------------------------------------------------------- runner

STATUS_ORDER = [FAIL, DECLINED, PENDING, WARN, SKIP, INFO, PASS, CONFIRMED]


def verdict_of(results):
    blockers = [r for r in results if r["status"] in (FAIL, DECLINED)
                or (r["status"] == PENDING and r["blocker"])]
    risks = [r for r in results if r["status"] in (WARN, SKIP) or (r["status"] == PENDING and not r["blocker"])]
    if blockers:
        return "NO-GO", blockers, risks
    if risks:
        return "GO WITH RISKS", blockers, risks
    return "GO", blockers, risks


def parse_confirm(args):
    ids = set()
    for x in (args.confirm or "").split(","):
        if x.strip():
            ids.add(x.strip())
    if args.confirm_file:
        with open(args.confirm_file) as fh:
            data = json.load(fh)
        ids |= {k for k, v in data.items() if v is True}
    return ids


def ask(question, inp, out):
    out.write("\n  CONFIRM  %s\n           [y]es / [n]o / [s]kip: " % question)
    out.flush()
    line = inp.readline()
    a = line.strip().lower()[:1]
    return {"y": CONFIRMED, "n": DECLINED}.get(a, PENDING)


def run_launch(host, args, inp=None, out=None):
    inp = inp or sys.stdin
    out = out or sys.stdout
    ctx = Ctx(host, args)
    confirmed = parse_confirm(args)
    started = host.now()
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(started)) + "-launch"
    known = {c["id"] for c in CHECKS}
    unknown = sorted(confirmed - known)
    out.write("glv-gameday %s - launch runbook (%s)%s\n" % (
        VERSION, "read-only", "  [SIMULATED HOST]" if host.simulated else ""))
    if unknown:
        out.write("Note: unknown confirmation id(s) ignored: %s\n" % ", ".join(unknown))
    results = []
    for gid, gtitle in GATES:
        if args.gate and gid not in args.gate:
            continue
        out.write("\n%s\n" % gtitle)
        for c in [c for c in CHECKS if c["gate"] == gid]:
            t0 = host.now()
            if c["kind"] == "confirm":
                if c["id"] in confirmed:
                    st, det = CONFIRMED, "confirmed by the operator (--confirm)"
                elif args.interactive:
                    st = ask(c["confirm"], inp, out)
                    det = {CONFIRMED: "confirmed by the operator", DECLINED: "operator answered no",
                           PENDING: "operator skipped"}[st]
                else:
                    st, det = PENDING, "needs your confirmation: " + c["confirm"]
                fix = "" if st == CONFIRMED else "Confirm with `--confirm %s` once true, or use --interactive." % c["id"]
            else:
                try:
                    st, det, fix = c["fn"](ctx)
                except Refused as e:
                    st, det, fix = SKIP, "refused by glv-gameday's own gate: %s" % e, ""
                except Exception as e:  # noqa: BLE001  one broken check must not hide the others
                    st, det, fix = SKIP, "check could not run (%s)" % type(e).__name__, ""
            t1 = host.now()
            r = {"id": c["id"], "gate": gid, "title": c["title"], "kind": c["kind"], "blocker": c["blocker"],
                 "status": st, "detail": redact(det), "fix": redact(fix or ""), "refs": c["refs"],
                 "started_at": iso(t0), "finished_at": iso(t1)}
            results.append(r)
            tag = "[%s]" % st.upper()
            out.write("  %-11s %s: %s\n" % (tag, c["title"], r["detail"]))
            if r["fix"] and st not in (PASS, CONFIRMED, INFO):
                out.write("              Fix: %s\n" % r["fix"])
    verdict, blockers, risks = verdict_of(results)
    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    rec = {"tool": "glv-gameday", "version": VERSION, "kind": "launch", "run_id": run_id,
           "started_at": iso(started), "finished_at": iso(host.now()), "network": args.network,
           "pin": args.pin, "verdict": verdict, "summary": summary,
           "blockers": [b["id"] for b in blockers], "risks": [r["id"] for r in risks], "checks": results}
    if host.simulated:
        rec["_note"] = "SIMULATED: produced against a simulated host, not a live validator."
    out.write("\nVerdict: %s" % verdict)
    if blockers:
        out.write("  (blockers: %s)" % ", ".join(b["id"] for b in blockers))
    out.write("\nSummary: %s\n" % ", ".join("%d %s" % (summary[k], k) for k in STATUS_ORDER if k in summary))
    if not args.no_record:
        base = os.path.join(args.record_dir, run_id)
        host.write_text(base + ".json", json.dumps(rec, indent=1) + "\n")
        host.write_text(base + ".md", render_launch_md(rec))
        out.write("Recorded: %s.json and .md (mode 600)\n" % base)
    out.write("Nothing on this server was changed.\n")
    return rec, {"GO": 0, "GO WITH RISKS": 1, "NO-GO": 2}[verdict]


def render_launch_md(rec):
    L = ["# Launch runbook record: %s" % rec["verdict"], ""]
    if rec.get("_note"):
        L += ["> %s" % rec["_note"], ""]
    L += ["| | |", "|---|---|",
          "| Run | `%s` |" % rec["run_id"], "| Started | %s |" % rec["started_at"],
          "| Finished | %s |" % rec["finished_at"], "| Network | %s |" % rec["network"],
          "| Pinned version | %s |" % (rec.get("pin") or "not given"),
          "| Verdict | **%s** |" % rec["verdict"], ""]
    if rec["blockers"]:
        L += ["**Blockers:** " + ", ".join("`%s`" % b for b in rec["blockers"]), ""]
    for gid, gtitle in GATES:
        rows = [r for r in rec["checks"] if r["gate"] == gid]
        if not rows:
            continue
        L += ["## " + gtitle, "", "| Status | Check | Detail | At |", "|---|---|---|---|"]
        for r in rows:
            det = r["detail"].replace("|", "\\|")
            if r["fix"] and r["status"] not in (PASS, CONFIRMED, INFO):
                det += "<br>Fix: " + r["fix"].replace("|", "\\|")
            L.append("| %s%s | %s | %s | %s |" % (r["status"].upper(), " (blocker)" if r["blocker"] and r["status"] in (FAIL, DECLINED, PENDING) else "",
                                                   r["title"], det, r["finished_at"][11:19]))
        L.append("")
    L += ["No keys, no full wallet addresses and no IP addresses are in this record.", ""]
    return "\n".join(L)


def cmd_gates(args, out):
    for gid, gtitle in GATES:
        out.write("\n%s\n" % gtitle)
        for c in [c for c in CHECKS if c["gate"] == gid]:
            out.write("  %-26s %-8s %-9s %s\n" % (c["id"], c["kind"], "blocker" if c["blocker"] else "advisory",
                                                  c["title"]))
    out.write("\n%d checks: %d automatic (read-only), %d confirmations.\n" % (
        len(CHECKS), sum(c["kind"] == "auto" for c in CHECKS), sum(c["kind"] == "confirm" for c in CHECKS)))
    return 0


# --------------------------------------------------------------------------- playbooks

def playbook_names():
    return sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(PLAYBOOK_DIR, "*.md"))
                  if not p.endswith("README.md"))


def playbook_meta(name):
    with open(os.path.join(PLAYBOOK_DIR, name + ".md"), encoding="utf-8") as fh:
        text = fh.read()
    title = re.search(r"^# (.+)$", text, re.M)
    sev = re.search(r"\*\*Default severity:\*\*\s*(SEV\d)", text)
    return {"name": name, "title": title.group(1) if title else name, "severity": sev.group(1) if sev else "?",
            "text": text}


def cmd_playbooks(args, out):
    for n in playbook_names():
        m = playbook_meta(n)
        out.write("  %-28s %-5s %s\n" % (n, m["severity"], m["title"]))
    out.write("\nPrint one: glv_gameday.py playbook <name>   (severity scale: playbooks/README.md)\n")
    return 0


def cmd_playbook(args, out):
    if args.name not in playbook_names():
        out.write("unknown playbook %r; choose from: %s\n" % (args.name, ", ".join(playbook_names())))
        return 2
    out.write(playbook_meta(args.name)["text"])
    return 0


# --------------------------------------------------------------------------- drills

def load_drills():
    drills = {}
    for p in sorted(glob.glob(os.path.join(DRILL_DIR, "tabletop", "*.json"))):
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        d["type"] = "tabletop"
        drills[d["id"]] = d
    with open(os.path.join(DRILL_DIR, "technical.json"), encoding="utf-8") as fh:
        for d in json.load(fh)["drills"]:
            d["type"] = "technical"
            drills[d["id"]] = d
    return drills


def cmd_drill_list(args, out):
    for d in load_drills().values():
        out.write("  %-26s %-9s %-5s %s\n" % (d["id"], d["type"], d.get("severity", ""), d["title"]))
    out.write("\nTabletop drills change nothing. Technical drills run glv-chaos, which is a dry run unless you add --live.\n")
    return 0


def cmd_drill_show(args, out):
    d = load_drills().get(args.id)
    if not d:
        out.write("unknown drill %r\n" % args.id)
        return 2
    out.write("%s  (%s, %s)\n%s\n\n" % (d["title"], d["type"], d.get("severity", ""), d.get("summary", "")))
    out.write("Playbook: playbooks/%s.md\n" % d["playbook"])
    t = d.get("targets", {})
    if d["type"] == "tabletop":
        out.write("Targets (scenario time): detect by T+%s min, mitigate by T+%s min\n\n" % (
            t.get("detect_min"), t.get("mitigate_min")))
        out.write("Injects (facilitator reads one at a time):\n")
        for i in d["injects"]:
            out.write("  T+%-3s %s\n" % (i["at_min"], i["text"]))
            if i.get("ask"):
                out.write("        Ask: %s\n" % i["ask"])
        out.write("\nExpected actions:\n")
        for a in d["expected_actions"]:
            out.write("  - %s\n" % a)
        if d.get("debrief"):
            out.write("\nDebrief questions:\n")
            for q in d["debrief"]:
                out.write("  - %s\n" % q)
    else:
        out.write("glv-chaos experiment: %s (risk %s)\n" % (d["experiment"], d.get("risk", "?")))
        out.write("Dry run:  python3 tools/chaos/glv_chaos.py run %s\n" % d["experiment"])
        out.write("Live run: glv_gameday.py drill run %s --live   (glv-chaos still applies every guard)\n" % d["id"])
        out.write("\nWhile it runs, the team practises:\n")
        for a in d["expected_actions"]:
            out.write("  - %s\n" % a)
    return 0


def run_tabletop(d, host, inp, out, team=""):
    """Interactive, time-compressed tabletop. The facilitator advances inject by
    inject; the team marks d (detected) and m (mitigated) when they reach that
    point. Scenario time is the T+ of the inject on screen when they mark it."""
    start = host.now()
    rec = {"tool": "glv-gameday", "version": VERSION, "kind": "drill", "type": "tabletop", "drill": d["id"],
           "title": d["title"], "playbook": d["playbook"], "severity": d.get("severity"),
           "team": team, "started_at": iso(start), "targets": d.get("targets", {}), "events": [],
           "detected_at_min": None, "mitigated_at_min": None, "actions": {}}

    def ev(kind, detail, tmin):
        rec["events"].append({"at": iso(host.now()), "wall_s": round(host.now() - start, 1),
                              "scenario_min": tmin, "event": kind, "detail": redact(detail)})

    out.write("TABLETOP: %s\n%s\nPlaybook to use: playbooks/%s.md\n" % (d["title"], d.get("summary", ""), d["playbook"]))
    out.write("Keys: Enter = next inject, d = we detected it, m = mitigated, n <text> = note, q = end\n")
    injects = d["injects"]
    i = 0
    cur = 0
    ev("start", "drill started", 0)
    while i < len(injects):
        inj = injects[i]
        cur = inj["at_min"]
        out.write("\n[T+%s min] %s\n" % (cur, inj["text"]))
        if inj.get("ask"):
            out.write("   Facilitator asks: %s\n" % inj["ask"])
        ev("inject", "inject %d shown" % (i + 1), cur)
        advance = False
        while not advance:
            out.write("> ")
            out.flush()
            line = inp.readline()
            if line == "":
                advance = True
                i = len(injects)
                break
            cmd = line.strip()
            if cmd == "":
                advance = True
                i += 1
            elif cmd.lower() == "d":
                if rec["detected_at_min"] is None:
                    rec["detected_at_min"] = cur
                    ev("detected", "team identified the incident", cur)
                    out.write("   Detected at T+%s.\n" % cur)
            elif cmd.lower() == "m":
                if rec["mitigated_at_min"] is None:
                    rec["mitigated_at_min"] = cur
                    if rec["detected_at_min"] is None:
                        rec["detected_at_min"] = cur
                        ev("detected", "implied by mitigation", cur)
                    ev("mitigated", "team stated a working mitigation", cur)
                    out.write("   Mitigated at T+%s.\n" % cur)
            elif cmd.lower().startswith("n "):
                ev("note", cmd[2:], cur)
            elif cmd.lower() == "q":
                i = len(injects)
                advance = True
            else:
                out.write("   (Enter, d, m, n <text> or q)\n")
    out.write("\nWhich expected actions did the team take or name? (y/n)\n")
    for a in d["expected_actions"]:
        out.write("  - %s [y/n]: " % a)
        out.flush()
        ans = inp.readline().strip().lower()[:1]
        rec["actions"][a] = (ans == "y")
    rec["finished_at"] = iso(host.now())
    rec["wall_s"] = round(host.now() - start, 1)
    rec["score"] = score_tabletop(rec)
    if host.simulated:
        rec["_note"] = "SIMULATED: produced with a simulated clock and scripted answers."
    return rec


def _timing_points(actual, target, weight):
    """Full points at or under target, then falling off linearly to zero at 3x target."""
    if actual is None:
        return 0.0
    if actual <= target:
        return float(weight)
    if actual >= 3 * target:
        return 0.0
    return round(weight * (1 - (actual - target) / (2.0 * target)), 1)


def grade(points):
    if points >= 85:
        return "Strong"
    if points >= 70:
        return "Solid"
    if points >= 50:
        return "Developing"
    return "Keep practising"


def score_tabletop(rec):
    t = rec.get("targets", {})
    det, mit = rec.get("detected_at_min"), rec.get("mitigated_at_min")
    pd = _timing_points(det, t.get("detect_min", 5), 40)
    pm = _timing_points(mit, t.get("mitigate_min", 20), 40)
    acts = rec.get("actions", {})
    pa = round(20.0 * (sum(1 for v in acts.values() if v) / len(acts)), 1) if acts else 0.0
    total = round(pd + pm + pa, 1)
    notes = []
    notes.append("time to detect: %s (target T+%s)" % ("T+%s min" % det if det is not None else "not reached",
                                                       t.get("detect_min")))
    notes.append("time to mitigate: %s (target T+%s)" % ("T+%s min" % mit if mit is not None else "not reached",
                                                         t.get("mitigate_min")))
    missed = [a for a, v in acts.items() if not v]
    return {"points": total, "of": 100, "grade": grade(total),
            "parts": {"detect": pd, "mitigate": pm, "actions": pa},
            "time_to_detect_min": det, "time_to_mitigate_min": mit, "notes": notes, "missed_actions": missed}


def score_chaos(rep):
    """Score a glv-chaos report.json. Dry runs are not scored: they report readiness."""
    res = rep.get("result", {}) or {}
    exp = rep.get("experiment", {}) or {}
    if rep.get("mode") != "live":
        wr = res.get("would_refuse") or []
        return {"scored": False, "readiness": "ready" if not wr else "blocked",
                "would_refuse": wr,
                "notes": ["dry run: nothing changed; a live run %s" % (
                    "would be refused by: " + ", ".join(wr) if wr else "would be allowed now")]}
    verdict = res.get("verdict")
    if verdict in ("REFUSED", None):
        return {"scored": False, "readiness": "refused", "notes": ["the live run was refused by a guard"]}
    ex = exp.get("expect", {}) or {}
    ttd = res.get("time_to_detect_s")
    outage = res.get("outage_s")
    pd = _timing_points(ttd, ex.get("detect_within_s") or 300, 40)
    pm = _timing_points(outage, ex.get("recover_within_s") or 600, 40)
    clean = bool((rep.get("rollback") or {}).get("clean", True))
    risk = ((res.get("strike_risk") or {}).get("level") or "unknown")
    ph = (10.0 if clean else 0.0) + (10.0 if risk in ("none", "low") else 5.0 if risk == "unknown" else 0.0)
    total = round(pd + pm + ph, 1)
    notes = ["verdict %s" % verdict,
             "time to detect: %s (target %s s)" % ("%s s" % ttd if ttd is not None else "never", ex.get("detect_within_s")),
             "fault to steady state: %s (target %s s, recovered by %s)" % (
                 "%s s" % outage if outage is not None else "never", ex.get("recover_within_s"),
                 res.get("recovered_by", "?")),
             "rollback clean: %s; strike risk: %s" % ("yes" if clean else "NO", risk)]
    return {"scored": True, "points": total, "of": 100, "grade": grade(total),
            "parts": {"detect": pd, "mitigate": pm, "hygiene": ph},
            "time_to_detect_s": ttd, "time_to_mitigate_s": outage, "verdict": verdict, "notes": notes}


def run_technical(d, host, args, out):
    start = host.now()
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(start))
    report_path = os.path.join(args.record_dir, "drill-%s-%s.chaos.json" % (run_id, d["id"]))
    argv = ["python3", CHAOS, "run", d["experiment"], "--report", report_path]
    if args.live:
        argv.insert(4, "--i-understand")
        argv += ["--markdown", report_path[:-5] + ".md"]
    out.write("TECHNICAL DRILL: %s\nPlaybook to use: playbooks/%s.md\n" % (d["title"], d["playbook"]))
    out.write("%s glv-chaos: %s\n\n" % ("LIVE" if args.live else "Dry run of", " ".join(shlex.quote(x) for x in argv[1:])))
    rc = host.run_interactive(argv)
    text = host.read_text(report_path)
    rep = None
    try:
        rep = json.loads(text) if text else None
    except ValueError:
        rep = None
    rec = {"tool": "glv-gameday", "version": VERSION, "kind": "drill", "type": "technical", "drill": d["id"],
           "title": d["title"], "playbook": d["playbook"], "severity": d.get("severity"),
           "experiment": d["experiment"], "live": bool(args.live), "team": args.team or "",
           "started_at": iso(start), "finished_at": iso(host.now()), "chaos_exit_code": rc,
           "chaos_report": os.path.basename(report_path) if rep else None,
           "actions": {a: None for a in d["expected_actions"]}}
    rec["score"] = score_chaos(rep) if rep else {"scored": False, "readiness": "unknown",
                                                 "notes": ["glv-chaos wrote no report (exit %s)" % rc]}
    if host.simulated:
        rec["_note"] = "SIMULATED: glv-chaos was simulated; no fault was injected."
    return rec


def write_drill(host, args, rec, out):
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(host.now()))
    base = os.path.join(args.record_dir, "drill-%s-%s" % (run_id, rec["drill"]))
    host.write_text(base + ".json", json.dumps(rec, indent=1) + "\n")
    host.write_text(base + ".aar.md", render_aar(rec))
    out.write("Recorded: %s.json and the after-action draft %s.aar.md\n" % (base, base))
    return base


def print_score(rec, out):
    s = rec.get("score", {})
    if s.get("scored") is False:
        out.write("\nNot scored (%s).\n" % s.get("readiness"))
    else:
        out.write("\nScore: %s / 100 (%s)  detect %s, mitigate %s, %s %s\n" % (
            s.get("points"), s.get("grade"), s["parts"]["detect"], s["parts"]["mitigate"],
            "actions" if "actions" in s["parts"] else "hygiene", s["parts"].get("actions", s["parts"].get("hygiene"))))
    for n in s.get("notes", []):
        out.write("  - %s\n" % n)
    for a in s.get("missed_actions", []):
        out.write("  - to practise: %s\n" % a)


def cmd_drill_run(args, host, inp, out):
    d = load_drills().get(args.id)
    if not d:
        out.write("unknown drill %r\n" % args.id)
        return 2
    if d["type"] == "tabletop":
        rec = run_tabletop(d, host, inp, out, team=args.team or "")
    else:
        rec = run_technical(d, host, args, out)
    print_score(rec, out)
    if not args.no_record:
        write_drill(host, args, rec, out)
    return 0


def cmd_drill_score(args, host, out):
    text = host.read_text(args.file)
    if text is None:
        out.write("cannot read %s\n" % args.file)
        return 2
    data = json.loads(text)
    if data.get("tool") == "glv-chaos":
        s = score_chaos(data)
        rec = {"score": s}
    elif data.get("type") == "tabletop":
        rec = {"score": score_tabletop(data)}
    else:
        rec = data
    print_score(rec, out)
    if args.json:
        out.write(json.dumps(rec["score"], indent=1) + "\n")
    return 0


def render_aar(rec):
    with open(os.path.join(TEMPLATE_DIR, "after-action.md"), encoding="utf-8") as fh:
        tpl = fh.read()
    s = rec.get("score", {})
    if s.get("scored") is False:
        score_line = "Not scored (%s)" % s.get("readiness")
    else:
        score_line = "%s / 100 (%s)" % (s.get("points"), s.get("grade"))
    tl = []
    for e in rec.get("events", []):
        tl.append("| %s | T+%s min | %s | %s |" % (e["at"][11:19], e["scenario_min"], e["event"], e["detail"]))
    if not tl:
        tl.append("| | | see the glv-chaos report `%s` | |" % (rec.get("chaos_report") or "-"))
    went_well = [a for a, v in (rec.get("actions") or {}).items() if v]
    to_improve = s.get("missed_actions", []) or [n for n in s.get("notes", []) if "never" in n or "NO" in n]
    fill = {
        "TITLE": rec.get("title", ""), "DRILL": rec.get("drill", ""), "TYPE": rec.get("type", ""),
        "DATE": (rec.get("started_at") or "")[:10], "STARTED": rec.get("started_at", ""),
        "FINISHED": rec.get("finished_at", ""), "TEAM": rec.get("team") or "(names)",
        "PLAYBOOK": rec.get("playbook", ""), "SEVERITY": rec.get("severity") or "",
        "SCORE": score_line,
        "TTD": _fmt_time(s, "detect"), "TTM": _fmt_time(s, "mitigate"),
        "TIMELINE": "\n".join(tl),
        "WENT_WELL": "\n".join("- " + a for a in went_well) or "- (fill in)",
        "IMPROVE": "\n".join("- " + a for a in to_improve) or "- (fill in)",
        "NOTE": ("> " + rec["_note"]) if rec.get("_note") else "",
    }
    for k, v in fill.items():
        tpl = tpl.replace("{{%s}}" % k, str(v))
    return tpl


def _fmt_time(s, which):
    if "time_to_%s_min" % which in s:
        v = s["time_to_%s_min" % which]
        return "T+%s min (scenario time)" % v if v is not None else "not reached"
    v = s.get("time_to_%s_s" % which)
    return "%s s" % v if v is not None else "not measured"


def cmd_aar(args, host, out):
    text = host.read_text(args.file)
    if text is None:
        out.write("cannot read %s\n" % args.file)
        return 2
    md = render_aar(json.loads(text))
    if args.output:
        host.write_text(args.output, md, mode=0o644)
        out.write("Wrote %s\n" % args.output)
    else:
        out.write(md)
    return 0


# --------------------------------------------------------------------------- CLI

def default_record_dir():
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return "/var/lib/glv-gameday"
    return os.path.join(os.path.expanduser("~"), ".glv-gameday")


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="glv-gameday", description=__doc__.split("\n\n")[0])
    p.add_argument("--version", action="version", version="glv-gameday " + VERSION)
    p.add_argument("--sim", metavar="FIXTURE.json",
                   help="run against a simulated host (tests and walkthroughs); nothing real is touched")
    p.add_argument("--record-dir", default=None, help="where records go (default /var/lib/glv-gameday as root)")
    p.add_argument("--no-record", action="store_true", help="print only, write no record")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("gates", help="list gates and checks")
    sp = sub.add_parser("launch", help="walk the launch gates (read-only)")
    sp.add_argument("--network", default="testnet-clarke", help="network name as the genlayer CLI knows it")
    sp.add_argument("--pin", metavar="vX.Y.Z", help="the node version announced for your network")
    sp.add_argument("--min-stake", type=float, help="deployed self-stake minimum in GEN, if epoch-info does not show it")
    sp.add_argument("--install-dir", default="/opt/genlayer")
    sp.add_argument("--config")
    sp.add_argument("--env-file")
    sp.add_argument("--llm-config")
    sp.add_argument("--unit", default="genlayer-node")
    sp.add_argument("--gate", action="append", choices=[g for g, _ in GATES], help="only this gate (repeatable)")
    sp.add_argument("--offline", action="store_true", help="skip the on-chain and internet reads")
    sp.add_argument("--skip-doctor", action="store_true", help="do not run glv-doctor")
    sp.add_argument("--confirm", default="", help="comma-separated confirmation ids that are true")
    sp.add_argument("--confirm-file", help='JSON {"keys.backup": true, ...}')
    sp.add_argument("--interactive", action="store_true", help="ask each confirmation on the terminal")

    sub.add_parser("playbooks", help="list incident playbooks")
    sp = sub.add_parser("playbook", help="print one playbook")
    sp.add_argument("name")

    dp = sub.add_parser("drill", help="game-day drills")
    dsub = dp.add_subparsers(dest="dcmd", required=True)
    dsub.add_parser("list")
    sp = dsub.add_parser("show")
    sp.add_argument("id")
    sp = dsub.add_parser("run")
    sp.add_argument("id")
    sp.add_argument("--team", help="names for the record (optional)")
    sp.add_argument("--live", action="store_true",
                    help="technical drills: let glv-chaos inject (it still applies all its guards)")
    sp = dsub.add_parser("score")
    sp.add_argument("file")
    sp.add_argument("--json", action="store_true")

    sp = sub.add_parser("aar", help="after-action report from a drill record")
    sp.add_argument("file")
    sp.add_argument("-o", "--output")
    a = p.parse_args(argv)
    if a.record_dir is None:
        a.record_dir = default_record_dir() if not a.sim else "/var/lib/glv-gameday"
    return a


def make_host(args):
    if args.sim:
        with open(args.sim, encoding="utf-8") as fh:
            return SimHost(json.load(fh), record_dir=args.record_dir)
    return LiveHost(record_dir=args.record_dir)


def main(argv=None, host=None, inp=None, out=None):
    args = parse_args(argv)
    out = out or sys.stdout
    inp = inp or sys.stdin
    host = host or make_host(args)
    if args.cmd == "gates":
        return cmd_gates(args, out)
    if args.cmd == "launch":
        _, code = run_launch(host, args, inp, out)
        return code
    if args.cmd == "playbooks":
        return cmd_playbooks(args, out)
    if args.cmd == "playbook":
        return cmd_playbook(args, out)
    if args.cmd == "aar":
        return cmd_aar(args, host, out)
    if args.cmd == "drill":
        if args.dcmd == "list":
            return cmd_drill_list(args, out)
        if args.dcmd == "show":
            return cmd_drill_show(args, out)
        if args.dcmd == "run":
            return cmd_drill_run(args, host, inp, out)
        if args.dcmd == "score":
            return cmd_drill_score(args, host, out)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
