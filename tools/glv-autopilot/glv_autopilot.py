#!/usr/bin/env python3
"""glv-autopilot: a watchdog for a GenLayer validator that asks before it fixes.

It runs glv-doctor's read-only checks (plus a few of its own) on a timer. When it
finds a known fault it sends the operator a plain-English Telegram message with
the evidence and, if a reviewed fix exists, a one-time approval code. Only a
reply of "YES <code>" from the operator's own chat, before the code expires,
runs that fix. Every fix is a fixed list of commands from this file, takes a
backup first, and comes with a one-line undo.

It never reads or sends secrets. node.env is never opened by this program; key
NAMES are listed with `grep -o`, which prints only the part of a line up to '='.

Python standard library only (PyYAML is used if present). See README.md.
"""
import argparse
import configparser
import fcntl
import hashlib
import json
import os
import re
import secrets as pysecrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.realpath(__file__))


# --- glv-doctor is the check engine -----------------------------------------
def _import_doctor():
    """glv-doctor's checks are reused, not copied. Look next to this file first
    (the install layout), then in the kit's tools/glv-doctor folder."""
    cands = [os.environ.get("GLV_DOCTOR_DIR", ""), HERE, os.path.join(HERE, "..", "glv-doctor"),
             "/opt/glv-autopilot"]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "glv_doctor.py")):
            if c not in sys.path:
                sys.path.insert(0, c)
            break
    import glv_doctor  # noqa: E402
    return glv_doctor


doctor = _import_doctor()

FAIL, WARN, INFO = "fail", "warn", "info"
NODE_UNIT = doctor.NODE_UNIT
WEBDRIVER = doctor.WEBDRIVER
DOCKER_RANGE = doctor.DOCKER_RANGE
CODE_ALPHABET = "ACDEFHJKMNPQRTUVWXY34679"   # no 0/O, 1/I/L, 2/Z, 5/S, 8/B lookalikes
TOKEN_RE = re.compile(r"^\d{5,16}:[A-Za-z0-9_-]{30,64}$")
ENV_REF = re.compile(r"\$\{ENV\[([A-Za-z_][A-Za-z0-9_]*)\]\}")
NAME_LINE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(\"\"|'')?\s*$")
# The only two grep patterns autopilot may run against the env file. With -o, grep
# prints just the matched text: "NAME=" (or NAME="" for an empty value). Values never match.
ENV_NAMES_ALL = r"^(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*="
ENV_NAMES_EMPTY = r"^(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*=(\"\"|'')?[[:space:]]*$"
GEN_DECIMALS = 18


class Refused(Exception):
    """A command or file outside what autopilot is allowed to touch."""


# --- configuration ------------------------------------------------------------
DEFAULTS = {
    "telegram": {"token_file": "/etc/glv-autopilot/telegram.token", "chat_id": "",
                 "allowed_user_ids": "", "api_base": "https://api.telegram.org"},
    "autopilot": {"mode": "approve", "label": "validator", "interval_s": "60",
                  "approval_ttl_s": "900", "realert_after_s": "21600", "verify_after_s": "45",
                  "fix_cooldown_s": "1800", "max_fixes_per_day": "6",
                  "state_dir": "/var/lib/glv-autopilot"},
    "node": {"install_dir": "/opt/genlayer", "config": "", "env_file": "",
             "llm_config": "", "llm_release_config": ""},
    "checks": {"doctor_online": "false",
               "ignore": "node.version, host.cpu, mon.alloy, mon.alloy_ui, mon.alerts",
               "journal_window_min": "15", "min_operator_balance_gen": "1",
               "operator_address": ""},
    "fixes": {"enabled": "all"},
}
MODES = ("approve", "notify", "dry-run")
SAFE_PATH = re.compile(r"^/[A-Za-z0-9_./+-]+$")


class Config:
    def __init__(self, path=None, overrides=None):
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_dict(DEFAULTS)
        if path:
            if not cp.read(path):
                raise SystemExit("config file not found: %s" % path)
        for (sec, key), val in (overrides or {}).items():
            cp.set(sec, key, str(val))
        g = lambda s, k: cp.get(s, k).strip()  # noqa: E731
        self.path = path
        self.token_file = g("telegram", "token_file")
        cid = g("telegram", "chat_id")
        self.chat_id = int(cid) if re.match(r"^-?\d+$", cid) else None
        self.allowed_user_ids = {int(x) for x in re.split(r"[,\s]+", g("telegram", "allowed_user_ids"))
                                 if re.match(r"^\d+$", x)}
        self.api_base = g("telegram", "api_base").rstrip("/")
        self.mode = g("autopilot", "mode")
        if self.mode not in MODES:
            raise SystemExit("mode must be one of %s, not %r" % (", ".join(MODES), self.mode))
        self.label = re.sub(r"[^A-Za-z0-9 ._-]", "", g("autopilot", "label"))[:40] or "validator"
        ints = {}
        for k, lo, hi in (("interval_s", 15, 3600), ("approval_ttl_s", 60, 3600),
                          ("realert_after_s", 300, 7 * 86400), ("verify_after_s", 0, 600),
                          ("fix_cooldown_s", 0, 86400), ("max_fixes_per_day", 0, 50)):
            v = int(g("autopilot", k))
            if not lo <= v <= hi:
                raise SystemExit("%s must be between %d and %d" % (k, lo, hi))
            ints[k] = v
        self.__dict__.update(ints)
        self.state_dir = g("autopilot", "state_dir")
        self.install_dir = g("node", "install_dir")
        self.node_config = g("node", "config") or os.path.join(
            self.install_dir, "current/configs/node/config.yaml")
        self.env_file = g("node", "env_file") or os.path.join(self.install_dir, "node.env")
        self.llm_config = g("node", "llm_config") or os.path.join(
            self.install_dir, "current/opt/genvm/current/config/genvm-module-llm.yaml")
        self.llm_release = g("node", "llm_release_config") or os.path.join(
            os.path.dirname(self.llm_config), "genvm-modules-llm-release.yaml")
        for name in ("state_dir", "install_dir", "node_config", "env_file", "llm_config", "llm_release"):
            if not SAFE_PATH.match(getattr(self, name)) or ".." in getattr(self, name):
                raise SystemExit("%s must be a plain absolute path" % name)
        self.doctor_online = cp.getboolean("checks", "doctor_online")
        self.ignore = {x for x in re.split(r"[,\s]+", g("checks", "ignore")) if x}
        self.journal_window_min = max(1, min(240, int(g("checks", "journal_window_min"))))
        self.min_balance = float(g("checks", "min_operator_balance_gen"))
        oa = g("checks", "operator_address")
        if oa and not re.match(r"^0x[0-9a-fA-F]{40}$", oa):
            raise SystemExit("operator_address must be a 0x address")
        self.operator_address = oa
        en = g("fixes", "enabled")
        self.fixes_enabled = set(FIXES) if en in ("all", "") else \
            {x for x in re.split(r"[,\s]+", en) if x} if en != "none" else set()
        unknown = self.fixes_enabled - set(FIXES)
        if unknown:
            raise SystemExit("unknown fix id(s) in [fixes] enabled: %s" % ", ".join(sorted(unknown)))

    def read_token(self):
        """The bot token is read from a root-only file and kept only in memory."""
        try:
            st = os.stat(self.token_file)
        except OSError:
            raise SystemExit("token file %s does not exist" % self.token_file)
        if st.st_mode & 0o077:
            raise SystemExit("token file %s must be readable by its owner only (chmod 600)"
                             % self.token_file)
        with open(self.token_file) as fh:
            tok = fh.read().strip()
        if not TOKEN_RE.match(tok):
            raise SystemExit("token file %s does not hold a Telegram bot token" % self.token_file)
        return tok


# --- reading the host ---------------------------------------------------------
class Host(doctor.Host):
    """glv-doctor's read-only host, plus exactly two more read-only commands:
    the names-only greps of the env file and a time-windowed journal read."""

    def __init__(self, env_file):
        self.env_file = env_file

    def run(self, argv, timeout=15):
        if argv[:3] == ["grep", "-o", "-E"]:
            if argv[3:] not in ([ENV_NAMES_ALL, self.env_file], [ENV_NAMES_EMPTY, self.env_file]):
                raise Refused("only the two names-only greps of the env file are allowed")
            return self._exec(argv, timeout)
        if argv[:2] == ["journalctl", "-u"] and "--since" in argv:
            if argv[2] != NODE_UNIT or not re.match(r"^-\d+ ?min$", argv[argv.index("--since") + 1]):
                raise Refused("journal read outside the node unit")
            return self._exec(argv, timeout)
        return super().run(argv, timeout)

    def sha256(self, path):
        """Fingerprint of a config file, to prove a backup matches what it replaced."""
        if any(part in path.lower() for part in doctor.SECRET_PATH_PARTS):
            raise Refused("refusing to read a file that may hold secrets")
        try:
            return _sha256(path)
        except OSError:
            return None

    def _exec(self, argv, timeout):
        if shutil.which(argv[0]) is None:
            return 127, ""
        try:
            p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               timeout=timeout, text=True, errors="replace")
            return p.returncode, p.stdout
        except (subprocess.TimeoutExpired, OSError):
            return 124, ""


def env_key_names(host, env_file):
    """Names of variables set to a non-empty value in the env file. Values are
    never seen: grep -o prints only 'NAME=' (or 'NAME=\"\"' for an empty one)."""
    if host.stat(env_file) is None:
        return None
    rc1, all_out = host.run(["grep", "-o", "-E", ENV_NAMES_ALL, env_file])
    rc2, empty_out = host.run(["grep", "-o", "-E", ENV_NAMES_EMPTY, env_file])
    if rc1 not in (0, 1) or rc2 not in (0, 1):
        return None

    def names(text):
        out = set()
        for ln in (text or "").splitlines():
            m = NAME_LINE.match(ln.strip())
            if m:   # anything that is not a bare NAME= line is dropped, never echoed
                out.add(m.group(1))
        return out
    return names(all_out) - names(empty_out)


def parse_llm_backends(text):
    """{backend: {enabled, host, key_env, literal_key}} from genvm-module-llm.yaml.
    A literal key is recorded only as True; its value is never kept."""
    data = None
    try:
        import yaml  # python3-yaml, installed by the kit's install.sh
        data = yaml.safe_load(text)
    except Exception:
        data = None
    out = {}
    if isinstance(data, dict) and isinstance(data.get("backends"), dict):
        for name, conf in data["backends"].items():
            conf = conf if isinstance(conf, dict) else {}
            out[str(name)] = _backend_entry(conf.get("enabled"), conf.get("host"), conf.get("key"))
        return out
    # Fallback: a small indentation reader for the backends block only.
    lines = text.splitlines()
    i = 0
    while i < len(lines) and not re.match(r"^backends:\s*(#.*)?$", lines[i]):
        i += 1
    b_ind = child_ind = None
    cur = None
    fields = {}
    for raw in lines[i + 1:]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        ind = len(raw) - len(raw.lstrip())
        if ind == 0:
            break
        m = re.match(r"^\s*([A-Za-z0-9_.-]+):\s*(.*?)\s*$", raw)
        if not m:
            continue
        if b_ind is None:
            b_ind = ind
        if ind == b_ind:
            if cur:
                out[cur] = _backend_entry(fields.get("enabled"), fields.get("host"), fields.get("key"))
            cur, fields, child_ind = m.group(1), {}, None
            continue
        if cur is None or ind < b_ind:
            continue
        if child_ind is None:
            child_ind = ind
        if ind == child_ind and m.group(1) in ("enabled", "host", "key"):
            v = re.sub(r"\s+#.*$", "", m.group(2)).strip().strip("'\"")
            fields[m.group(1)] = v
    if cur:
        out[cur] = _backend_entry(fields.get("enabled"), fields.get("host"), fields.get("key"))
    return out


def _backend_entry(enabled, host, key):
    if isinstance(enabled, str):
        enabled = enabled.strip().lower() not in ("false", "no", "off", "0")
    elif enabled is None:
        enabled = True
    key = "" if key is None else str(key)
    m = ENV_REF.search(key)
    return {"enabled": bool(enabled), "host": str(host or ""),
            "key_env": m.group(1) if m else None, "literal_key": bool(key.strip()) and not m}


def usable_backends(backends, names):
    return [b for b, c in backends.items()
            if c["enabled"] and (c["literal_key"] or (c["key_env"] and c["key_env"] in names))]


# --- findings -----------------------------------------------------------------
class Finding:
    def __init__(self, key, severity, title, plain, evidence, fix=None, manual="", source="autopilot"):
        self.key, self.severity, self.title, self.plain = key, severity, title, plain
        self.evidence, self.fix, self.manual, self.source = list(evidence), fix, manual, source
        self.note = ""       # why a fix is held back, if it is

    def as_dict(self):
        return {"key": self.key, "severity": self.severity, "title": self.title, "plain": self.plain,
                "evidence": self.evidence, "fix": self.fix, "manual": self.manual, "note": self.note}


# Known journal signatures. Only the count and the time of the newest match are
# reported; journal lines themselves are never sent anywhere.
JOURNAL_SIGNS = [
    ("no valid backend detected", FAIL, "llm",
     "GenVM's LLM module found no backend with a key and did not start"),
    ("could not detect key for backend", WARN, "llm",
     "GenVM switched off an LLM backend because its key variable is empty"),
    ("NO_PROVIDER_FOR_PROMPT", WARN, "llm",
     "a request reached GenVM but no configured model could serve it"),
    ("WEBDRIVER_UNAVAILABLE", FAIL, "webdriver",
     "contracts that read the web are failing because the webdriver is not answering"),
    ("genvm interpreter path is stale", FAIL, "genvm",
     "GenVM's setup was run from the wrong folder, so the node exits at start"),
    ("401 Unauthorized", FAIL, "rpc",
     "the chain RPC refused the node's key (Conduit key missing, wrong or expired)"),
    ("precompil", INFO, "precompile", "GenVM is precompiling after a start"),
]


def read_journal(host, minutes):
    rc, out = host.run(["journalctl", "-u", NODE_UNIT, "--since", "-%d min" % minutes,
                        "-o", "short-unix", "--no-pager"], timeout=30)
    if rc != 0:
        return None
    hits = {}
    for ln in out.splitlines():
        for sig, _, _, _ in JOURNAL_SIGNS:
            if sig.lower() in ln.lower():
                m = re.match(r"^(\d+)\.", ln)
                h = hits.setdefault(sig, {"count": 0, "last": None})
                h["count"] += 1
                if m:
                    h["last"] = max(h["last"] or 0, int(m.group(1)))
    return hits


def hhmm(ts):
    return time.strftime("%H:%M UTC", time.gmtime(ts)) if ts else "unknown time"


def journal_evidence(hits, sig, minutes):
    h = hits.get(sig)
    return "journal: %d line(s) with \"%s\" in the last %d min, newest %s" % (
        h["count"], sig, minutes, hhmm(h["last"]))


# Doctor checks that have a reviewed fix, and when it applies.
DOCTOR_FIXES = {
    "node.running": ("node-down", lambda r: "start-node" if "systemd node is" in r.detail else None),
    "node.logs": ("node-stalled", lambda r: "restart-node"),
    "node.sync": ("falling-behind", lambda r: "restart-node" if r.status == FAIL else None),
    "host.disk": ("disk-low", lambda r: "prune-docker-images"),
    "host.clock": ("clock-drift", lambda r: "enable-ntp" if "not synchronised" in r.detail else None),
    "webdriver.health": ("webdriver", lambda r: "restart-webdriver"
                         if ("unhealthy" in r.detail or "container is " in r.detail) else None),
    "secrets.file": ("env-file-perms", lambda r: "env-file-owner-only"
                     if "other users" in r.detail else None),
    "mon.metrics_path": ("metrics-blocked", lambda r: "ufw-allow-docker-metrics"
                         if "ufw blocks" in r.detail else None),
    "node.restarts": ("node-crashloop", lambda r: None),
}
# Checks that fail as a consequence when the node itself is not running.
NODE_DEPENDENT = {"rpc.local", "ops.health", "ops.metrics", "net.ports", "node.sync", "node.logs",
                  "node.restarts"}
PLAIN = {
    "node-down": "The validator node is not running, so it cannot vote. Every minute down counts "
                 "towards idleness.",
    "node-stalled": "The node is running but has written nothing to its log for a while. That "
                    "usually means it is stuck.",
    "falling-behind": "The node is behind the chain tip, so it may miss rounds it should vote in.",
    "disk-low": "The disk is nearly full. When it fills up the node stops writing and stops.",
    "clock-drift": "The server clock is not being kept in time, which can make signatures and "
                   "timeouts misbehave.",
    "webdriver": "The webdriver (the browser GenVM uses to read web pages) is not working, so "
                 "contracts that read the web fail.",
    "env-file-perms": "Other accounts on this server can read the node's secrets file.",
    "metrics-blocked": "The firewall stops the monitoring container from reading the node's "
                       "metrics. Logs still arrive, so nothing looks wrong on the dashboard.",
    "node-crashloop": "systemd keeps restarting the node, which means it is crashing. A restart "
                      "will not fix this; the cause is in the log.",
}


def detect(cfg, host, ctx=None):
    """One pass. Returns (findings, ctx). Reads only; changes nothing."""
    ctx = ctx if ctx is not None else {}
    findings = []
    args = doctor.parse_args(["--install-dir", cfg.install_dir, "--config", cfg.node_config,
                              "--env-file", cfg.env_file] + ([] if cfg.doctor_online else ["--offline"]))
    results = doctor.run_checks(host, args)
    ctx["doctor"] = {r.id: r for r in results}
    hits = read_journal(host, cfg.journal_window_min) or {}
    ctx["journal"] = hits
    ctx["precompiling"] = "precompil" in hits
    names = env_key_names(host, cfg.env_file)
    ctx["env_names"] = names

    llm = llm_finding(cfg, host, names, hits)
    findings.extend(llm)
    llm_keys = {f.key for f in llm}

    node_down = ctx["doctor"].get("node.running")
    node_down = node_down is not None and node_down.status == FAIL
    knock_on = []
    for r in results:
        if r.status not in (WARN, FAIL) or r.id in cfg.ignore:
            continue
        if r.id == "llm.provider" and "llm-key-mismatch" in llm_keys:
            continue   # the more specific finding already covers it
        if node_down and r.id in NODE_DEPENDENT:
            knock_on.append(r.title)   # one alert for the cause, not six for its effects
            continue
        key, pick = DOCTOR_FIXES.get(r.id, ("doctor:" + r.id, lambda _r: None))
        fix = pick(r)
        if fix is None and key in ("env-file-perms", "metrics-blocked"):
            key = "doctor:" + r.id      # a different problem from the one the plain text describes
        f = Finding(key, r.status, r.title, PLAIN.get(key, r.detail[0].upper() + r.detail[1:] + "."),
                    ["glv-doctor %s: %s" % (r.id, r.detail)], fix, r.fix, "glv-doctor")
        if key == "node-crashloop":
            for sig, _, _, why in JOURNAL_SIGNS:
                if sig in hits and sig != "precompil":
                    f.evidence.append(journal_evidence(hits, sig, cfg.journal_window_min))
        if key == "webdriver" and "WEBDRIVER_UNAVAILABLE" in hits:
            f.evidence.append(journal_evidence(hits, "WEBDRIVER_UNAVAILABLE", cfg.journal_window_min))
        findings.append(f)

    if knock_on:
        for f in findings:
            if f.key == "node-down":
                f.evidence.append("also failing because the node is down: " + ", ".join(knock_on))
    have = {f.key for f in findings}
    for sig, sev, area, why in JOURNAL_SIGNS:
        if sig not in hits or sev == INFO or area == "llm":
            continue
        if area == "webdriver" and "webdriver" in have:
            continue
        fix = "restart-webdriver" if area == "webdriver" else None
        manual = {"genvm": "Re-run GenVM setup from the real release folder, not the 'current' "
                           "link: docs/TROUBLESHOOTING.md item 1.",
                  "rpc": "Set the Conduit key again with `bash /root/setkey.sh`, then restart the "
                         "node: docs/TROUBLESHOOTING.md item 4.",
                  "webdriver": "`docker restart %s`" % WEBDRIVER}.get(area, "")
        findings.append(Finding("journal:" + area, sev, "Node log: " + why.split(",")[0],
                                why[0].upper() + why[1:] + ".",
                                [journal_evidence(hits, sig, cfg.journal_window_min)], fix, manual))

    bal = balance_finding(cfg, host, ctx)
    if bal:
        findings.append(bal)
    if ctx["precompiling"]:
        for f in findings:
            if f.fix in ("restart-node", "start-node", "llm-use-release-config"):
                f.note = ("GenVM is precompiling (seen in the log in the last %d min). A restart "
                          "now would start it over, so this fix waits until it finishes."
                          % cfg.journal_window_min)
    return findings, ctx


def llm_finding(cfg, host, names, hits):
    """The incident this tool was built for: the active LLM config reads one key
    variable, node.env sets another, and GenVM quietly has no backend."""
    text = host.read_text(cfg.llm_config)
    if text is None:
        return []
    backends = parse_llm_backends(text)
    if not backends:
        return []
    out = []
    win = cfg.journal_window_min
    reads = ["%s (%s)" % (c["key_env"], b) for b, c in sorted(backends.items())
             if c["enabled"] and c["key_env"]]
    if any(c["literal_key"] for c in backends.values()):
        out.append(Finding("llm-literal-key", WARN, "An API key is written into the LLM config",
                           "The active GenVM LLM config has a key typed into it instead of a "
                           "${ENV[NAME]} reference. Keys belong in node.env, which is locked to "
                           "root. Autopilot will not copy or back up this file while it does.",
                           ["active config %s: a backend's key: line is not an ${ENV[...]} "
                            "reference (value not shown)" % os.path.basename(cfg.llm_config)],
                           None, "Move the key into node.env and put `key: ${ENV[NAME]}` in the "
                           "config, then restart the node."))
    if names is None:
        return out
    usable = usable_backends(backends, names)
    llm_names = sorted(n for n in names if n in doctor.LLM_KEY_NAMES or
                       n in {c["key_env"] for c in backends.values()})
    dev = backends.get("dev")
    if dev and dev["enabled"] and dev["key_env"] == "OPENAIKEY" and "OPENAIKEY" in names \
            and "openrouter.ai" in dev["host"]:
        out.append(Finding("llm-openaikey-to-openrouter", WARN,
                           "Your OPENAIKEY is sent to openrouter.ai",
                           "In this LLM config the enabled backend that reads OPENAIKEY is 'dev', "
                           "which calls openrouter.ai. If OPENAIKEY holds an OpenAI key, it goes "
                           "to the wrong company and every call fails over.",
                           ["active config: backend 'dev' is enabled, reads OPENAIKEY, host "
                            "openrouter.ai", "node.env sets OPENAIKEY (value not read)",
                            "background: research/docs-vs-code finding F02"],
                           None, "Put an OpenRouter key in OPENAIKEY, or disable 'dev' and enable "
                           "the 'openai' backend."))
    enabled = [b for b, c in backends.items() if c["enabled"]]
    if usable or not enabled:
        return out
    ev = ["active LLM config reads: %s" % (", ".join(reads) or "no key variables"),
          "node.env sets (names only): %s" % (", ".join(llm_names) or "no LLM key names"),
          "no enabled backend has a key, so GenVM switches every one off"]
    for sig in ("no valid backend detected", "could not detect key for backend"):
        if sig in hits:
            ev.append(journal_evidence(hits, sig, win))
    fix = None
    manual = ("Either set one of the variables the config reads (`bash /root/setllm.sh` writes "
              "OPENROUTERKEY), or point the config at a key you have, then restart the node.")
    rel_text = host.read_text(cfg.llm_release)
    if rel_text is not None:
        rel = parse_llm_backends(rel_text)
        rel_usable = usable_backends(rel, names)
        if rel_usable and not any(c["literal_key"] for c in rel.values()) \
                and not any(c["literal_key"] for c in backends.values()):
            fix = "llm-use-release-config"
            ev.append("release config %s would use: %s" % (
                os.path.basename(cfg.llm_release),
                ", ".join("%s (%s)" % (rel[b]["key_env"], b) for b in sorted(rel_usable))))
    have = ", ".join(llm_names) or "a key"
    want = ", ".join(sorted({c["key_env"] for c in backends.values() if c["enabled"] and c["key_env"]}))
    out.append(Finding("llm-key-mismatch", FAIL, "LLM backend is switched off (key name mismatch)",
                       "GenVM's LLM config looks for %s, but node.env only sets %s. With no "
                       "matching key GenVM turns the LLM backend off without stopping the node, "
                       "so the validator votes Timeout on every transaction that needs an LLM."
                       % (want or "a key", have), ev, fix, manual))
    return out


def balance_finding(cfg, host, ctx):
    """Low operator balance. The operator signs the node's transactions, so it pays their gas."""
    if cfg.min_balance <= 0:
        return None
    conf = doctor.parse_simple_yaml(host.read_text(cfg.node_config) or "")
    addr = cfg.operator_address or conf.get("node.operatorAddress", "")
    if not re.match(r"^0x[0-9a-fA-F]{40}$", addr or ""):
        return None
    port = conf.get("node.rpc.port", "9151")
    urls = ["http://127.0.0.1:%s" % port]
    if cfg.doctor_online and conf.get("rollup.genlayerchainrpcurl", "").startswith("https://"):
        urls.append(conf["rollup.genlayerchainrpcurl"])
    for url in urls:
        st, text, _ = host.http(url, {"jsonrpc": "2.0", "method": "eth_getBalance",
                                      "params": [addr, "latest"], "id": 1})
        try:
            wei = int(json.loads(text)["result"], 16) if st == 200 else None
        except (ValueError, KeyError, TypeError):
            wei = None
        if wei is None:
            continue
        gen = wei / 10 ** GEN_DECIMALS
        ctx["operator_balance_gen"] = gen
        if gen >= cfg.min_balance:
            return None
        short = addr[:6] + "..." + addr[-4:]
        return Finding("operator-balance-low", FAIL if gen == 0 else WARN,
                       "Operator balance is low",
                       "The operator account pays the gas for the node's votes. When it runs "
                       "out, votes stop being sent.",
                       ["operator %s holds %.4f GEN; your alert level is %g GEN" % (short, gen, cfg.min_balance)],
                       None, "Send GEN to the operator address from your owner wallet. Autopilot "
                       "never moves funds.")
    return None


# --- the fix library ----------------------------------------------------------
class Fix:
    """A reviewed change: fixed argv steps, an undo, and an optional backup path.
    A fix counts as verified when a fresh detection pass no longer finds its problem."""

    def __init__(self, fid, title, what, steps, undo, backup=None):
        self.id, self.title, self.what = fid, title, what
        self._steps, self._undo, self._backup = steps, undo, backup

    def steps(self, cfg, backup_path=None):
        return [list(s) for s in self._steps(cfg, backup_path)]

    def undo(self, cfg, backup_path=None, extra=None):
        """List of argv, or [] when a fix needs no undo, or None when it cannot be undone."""
        u = self._undo(cfg, backup_path, extra or {})
        return None if u is None else [list(s) for s in u]


def _llm_steps(cfg, bk):
    return [["cp", "-p", cfg.llm_config, bk], ["cp", "-p", cfg.llm_release, cfg.llm_config],
            ["systemctl", "restart", NODE_UNIT]]


FIXES = {f.id: f for f in [
    Fix("start-node", "Start the node",
        "Starts the genlayer-node service. Changes no files.",
        lambda c, b: [["systemctl", "start", NODE_UNIT]],
        lambda c, b, e: []),
    Fix("restart-node", "Restart the node",
        "Restarts the genlayer-node service once. Changes no files. The first minutes after a "
        "start may be spent precompiling GenVM.",
        lambda c, b: [["systemctl", "restart", NODE_UNIT]],
        lambda c, b, e: []),
    Fix("llm-use-release-config", "Use the release LLM config",
        "Backs up the active GenVM LLM config, copies the release config that ships with the node "
        "over it, and restarts the node. Exactly what fixed our Clarke validator by hand.",
        _llm_steps,
        lambda c, b, e: [["cp", "-p", b, c.llm_config], ["systemctl", "restart", NODE_UNIT]],
        backup=lambda c: c.llm_config + ".orig-backup"),
    Fix("restart-webdriver", "Restart the webdriver container",
        "Restarts the genlayer-node-webdriver container. Changes no files.",
        lambda c, b: [["docker", "restart", WEBDRIVER]],
        lambda c, b, e: []),
    Fix("prune-docker-images", "Remove unused Docker images",
        "Removes dangling (untagged, unused) Docker images only. Never touches the node's data "
        "folder, containers in use, or volumes.",
        lambda c, b: [["docker", "image", "prune", "-f"]],
        lambda c, b, e: None),
    Fix("enable-ntp", "Turn on clock sync",
        "Turns on NTP time sync with timedatectl.",
        lambda c, b: [["timedatectl", "set-ntp", "true"]],
        lambda c, b, e: [["timedatectl", "set-ntp", "false"]]),
    Fix("env-file-owner-only", "Lock the secrets file to root",
        "Sets node.env to mode 600 (owner read/write only). The file is not opened.",
        lambda c, b: [["chmod", "600", c.env_file]],
        lambda c, b, e: [["chmod", e.get("old_mode", "600"), c.env_file]]),
    Fix("ufw-allow-docker-metrics", "Let monitoring reach port 9153",
        "Adds one ufw rule that lets Docker's private range (%s) reach the metrics port. It does "
        "not open the port to the internet." % DOCKER_RANGE,
        lambda c, b: [["ufw", "allow", "from", DOCKER_RANGE, "to", "any", "port", "9153", "proto", "tcp"]],
        lambda c, b, e: [["ufw", "delete", "allow", "from", DOCKER_RANGE, "to", "any", "port", "9153",
                          "proto", "tcp"]]),
]}
# Modes an undo may restore on node.env: never world-writable, never executable.
SAFE_MODE = re.compile(r"^[46][0246][04]$")
SECRET_ARG = re.compile(r"(node\.env|keystore|passw|\.ntfy_topic|\.ssh|telegram\.token)", re.I)


def allowed_commands(cfg):
    """The complete set of commands autopilot may ever run to change something."""
    ok = set()
    for f in FIXES.values():
        for s in f.steps(cfg, "<backup>"):
            ok.add(tuple(s))
        for s in (f.undo(cfg, "<backup>", {"old_mode": "<mode>"}) or []):
            ok.add(tuple(s))
    return ok


def check_argv(cfg, argv):
    """The one gate every changing command passes. Exact match against the fix
    library; the only variable parts are a backup path and a file mode, and both
    are checked here."""
    bk = re.compile(r"^%s\.orig-backup(-\d{8}T\d{6}Z)?$" % re.escape(cfg.llm_config))
    tmpl = []
    for a in argv:
        if bk.match(a):
            tmpl.append("<backup>")
        elif SAFE_MODE.match(a) and argv[0] == "chmod" and argv[-1] == cfg.env_file \
                and a != "600":
            tmpl.append("<mode>")
        else:
            tmpl.append(a)
    if tuple(tmpl) not in allowed_commands(cfg):
        raise Refused("not on the fix allowlist: %s" % " ".join(argv[:3]))
    for a in argv:
        if SECRET_ARG.search(a) and not (argv[0] == "chmod" and a == cfg.env_file):
            raise Refused("refusing a command that names a secret file")
    return True


def short_steps(steps):
    """Numbered steps for a phone screen: a long shared folder is printed once."""
    paths = [a for st in steps for a in st if a.startswith("/")]
    folder = os.path.commonpath(paths) if len(paths) > 1 else ""
    if folder in paths:
        folder = os.path.dirname(folder)
    if len(folder) < 20 or folder == "/":
        return ["  %d. %s" % (i + 1, " ".join(st)) for i, st in enumerate(steps)]
    out = ["  (in %s/)" % folder]
    for i, st in enumerate(steps):
        out.append("  %d. %s" % (i + 1, " ".join(a[len(folder) + 1:] if a.startswith(folder + "/") else a
                                                for a in st)))
    return out


def shell_line(steps):
    return " && ".join(" ".join(_q(a) for a in s) for s in steps)


def _q(a):
    return a if re.match(r"^[A-Za-z0-9_./:=+-]+$", a) else "'%s'" % a.replace("'", "'\\''")


# --- Telegram -------------------------------------------------------------------
class Telegram:
    """Bot API over HTTPS with the operator's own token. Long polling only: no
    webhook, so nothing listens on this server."""

    def __init__(self, api_base, token):
        self.base, self._token = api_base, token

    def redact(self, s):
        return str(s).replace(self._token, "<token>") if self._token else str(s)

    def _call(self, method, payload, timeout):
        url = "%s/bot%s/%s" % (self.base, self._token, method)
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={
            "Content-Type": "application/json", "User-Agent": "glv-autopilot/" + VERSION})
        local = re.match(r"^http://(127\.0\.0\.1|localhost)[:/]", url)
        if not (url.startswith("https://") or local):
            raise Refused("Telegram API base must be https://")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local \
            else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=timeout) as r:
                doc = json.loads(r.read(2_000_000).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise TelegramError("HTTP %s from Telegram on %s" % (e.code, method))
        except Exception as e:
            raise TelegramError(self.redact("%s on %s" % (type(e).__name__, method)))
        if not doc.get("ok"):
            raise TelegramError("Telegram refused %s: %s" % (method, self.redact(doc.get("description", ""))[:200]))
        return doc.get("result")

    def send(self, chat_id, text):
        return self._call("sendMessage", {"chat_id": chat_id, "text": text[:4000],
                                          "disable_web_page_preview": True}, 20)

    def updates(self, offset, wait):
        body = {"timeout": wait, "allowed_updates": ["message"]}
        if offset is not None:
            body["offset"] = offset
        return self._call("getUpdates", body, wait + 15) or []


class TelegramError(Exception):
    pass


# --- state and audit log --------------------------------------------------------
class State:
    def __init__(self, state_dir):
        self.dir = state_dir
        os.makedirs(state_dir, mode=0o700, exist_ok=True)
        self.path = os.path.join(state_dir, "state.json")
        self.log_path = os.path.join(state_dir, "actions.jsonl")
        self.d = {"offset": None, "pending": {}, "used_codes": [], "alerted": {}, "actions": {},
                  "fix_runs": []}
        if os.path.exists(self.path):
            with open(self.path) as fh:
                self.d.update(json.load(fh))

    def save(self):
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(self.d, fh, indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    def log(self, event, **kw):
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event}
        rec.update(kw)
        fd = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")


# --- the autopilot ----------------------------------------------------------------
class Autopilot:
    def __init__(self, cfg, host, tg=None, state=None, clock=time.time, sleep=time.sleep,
                 executor=None, out=None):
        self.cfg, self.host, self.tg = cfg, host, tg
        self.state = state or State(cfg.state_dir)
        self.clock, self.sleep = clock, sleep
        self.exec = executor or self._exec
        self.out = out or sys.stdout
        self.findings, self.ctx = [], {}
        self.started = clock()

    # ---- output
    def say(self, text):
        text = self.tg.redact(text) if self.tg else text
        if self.tg and self.cfg.chat_id is not None:
            try:
                self.tg.send(self.cfg.chat_id, text)
                self.state.log("sent", chars=len(text), first_line=text.splitlines()[0][:120])
                return True
            except TelegramError as e:
                self.state.log("send_failed", error=str(e))
                print("telegram send failed: %s" % e, file=sys.stderr)
                return False
        print(text, file=self.out)
        return True

    # ---- detection
    def scan(self):
        self.findings, self.ctx = detect(self.cfg, self.host)
        return self.findings

    def tick(self):
        """One detection pass: alert on new findings, offer fixes, note resolved ones."""
        now = self.clock()
        self.scan()
        current = {f.key: f for f in self.findings}
        alerted = self.state.d["alerted"]
        for key in list(alerted):
            if key not in current:
                self.say("%s: resolved: %s" % (self.cfg.label, alerted[key]["title"]))
                self.state.log("resolved", key=key)
                del alerted[key]
                for code, p in list(self.state.d["pending"].items()):
                    if p["key"] == key:
                        self._retire(code, "resolved")
        for f in self.findings:
            prev = alerted.get(f.key)
            fresh = prev is None or prev["severity"] != f.severity or \
                now - prev["at"] >= self.cfg.realert_after_s
            if not fresh:
                continue
            if any(p["key"] == f.key for p in self.state.d["pending"].values()):
                continue
            code = self._propose(f, now)
            if not self.say(self.render(f, code)):
                if code:
                    self._retire(code, "not delivered")
                continue   # not delivered: try again on the next pass
            alerted[f.key] = {"at": now, "severity": f.severity, "title": f.title}
            self.state.log("alert", key=f.key, severity=f.severity, fix=f.fix)
        self.expire()
        self.state.save()

    def _fix_allowed(self, f):
        if not f.fix or self.cfg.mode == "notify" or f.fix not in self.cfg.fixes_enabled or f.note:
            return False
        return True

    def _propose(self, f, now):
        if not self._fix_allowed(f):
            return None
        code = self._new_code()
        self.state.d["pending"][code] = {"key": f.key, "fix": f.fix, "created": now,
                                         "expires": now + self.cfg.approval_ttl_s}
        self.state.log("proposed", code=code, key=f.key, fix=f.fix, expires=now + self.cfg.approval_ttl_s)
        return code

    def _new_code(self):
        used = set(self.state.d["used_codes"]) | set(self.state.d["pending"])
        while True:
            c = "".join(pysecrets.choice(CODE_ALPHABET) for _ in range(4))
            if c not in used:
                return c

    def _retire(self, code, why):
        self.state.d["pending"].pop(code, None)
        self.state.d["used_codes"] = (self.state.d["used_codes"] + [code])[-500:]
        self.state.log("retired", code=code, why=why)

    def expire(self):
        now = self.clock()
        for code, p in list(self.state.d["pending"].items()):
            if now >= p["expires"]:
                self._retire(code, "expired")
                self.say("%s: approval %s expired. Nothing was changed. Send 'status' for a new "
                         "code if you still want the fix." % (self.cfg.label, code))

    def render(self, f, code):
        tag = {FAIL: "PROBLEM", WARN: "WARNING"}.get(f.severity, "NOTE")
        lines = ["%s %s: %s" % (tag, self.cfg.label, f.title), "", f.plain, "", "Evidence:"]
        lines += ["- " + e for e in f.evidence]
        fix = FIXES.get(f.fix) if f.fix else None
        if fix and fix.id in self.cfg.fixes_enabled:
            bk = fix._backup(self.cfg) if fix._backup else None
            steps = fix.steps(self.cfg, bk)
            undo = fix.undo(self.cfg, bk, {"old_mode": "<old mode>"})
            lines += ["", "Fix: %s" % fix.title, fix.what]
            lines += short_steps(steps)
            if undo is None:
                lines.append("Undo: none (this fix cannot be reversed; it only removes what is unused).")
            elif not undo:
                lines.append("Undo: not needed (no file is changed).")
            if f.note:
                lines += ["", "On hold: " + f.note]
            elif code:
                if undo:
                    lines.append("Undo: sudo glv-autopilot undo %s" % code)
                ttl = int(self.cfg.approval_ttl_s // 60)
                lines += ["", "Reply YES %s to run this (expires %s, in %d min). Reply NO %s to "
                          "skip." % (code, hhmm(self.state.d["pending"][code]["expires"]), ttl, code)]
                if self.cfg.mode == "dry-run":
                    lines.append("Dry-run mode: YES will only show what would run.")
            else:
                lines += ["", "Autopilot is in notify-only mode. To do it yourself, as root:"]
                lines += ["  " + " ".join(_q(a) for a in s) for s in steps]
                if undo:
                    lines.append("To undo, as root:")
                    lines += ["  " + " ".join(_q(a) for a in s) for s in undo]
        elif f.manual:
            lines += ["", "What to do: " + f.manual]
        return "\n".join(lines)

    # ---- incoming messages
    def poll(self, wait):
        if not self.tg:
            self.sleep(wait)
            return
        if self.state.d["offset"] is None:
            # First start: skip anything already queued, so an old "YES" can never count.
            try:
                old = self.tg.updates(-1, 0)
            except TelegramError as e:
                self.state.log("poll_failed", error=str(e))
                self.sleep(min(wait, 10))
                return
            self.state.d["offset"] = (old[-1]["update_id"] + 1) if old else 0
            self.state.log("backlog_skipped", count=len(old))
            self.state.save()
        try:
            ups = self.tg.updates(self.state.d["offset"], wait)
        except TelegramError as e:
            self.state.log("poll_failed", error=str(e))
            self.sleep(min(wait, 10))
            return
        for u in ups:
            self.state.d["offset"] = max(self.state.d["offset"], u.get("update_id", 0) + 1)
            self.state.save()   # advance first: a crash mid-fix never replays this update
            try:
                self.handle(u)
            except Exception as e:   # never let one message stop the watchdog
                self.state.log("handle_error", error=type(e).__name__)
                self.say("%s: something went wrong handling that message (%s). Nothing more "
                         "was done; see `glv-autopilot log` on the server."
                         % (self.cfg.label, type(e).__name__))
        self.state.save()

    def handle(self, u):
        m = u.get("message") or {}
        chat = (m.get("chat") or {}).get("id")
        sender = m.get("from") or {}
        if chat != self.cfg.chat_id or sender.get("is_bot") or \
                (self.cfg.allowed_user_ids and sender.get("id") not in self.cfg.allowed_user_ids):
            # Not the operator. No reply at all, so a stranger learns nothing.
            self.state.log("ignored", update_id=u.get("update_id"), reason="not the operator chat"
                           if chat != self.cfg.chat_id else "sender not allowed")
            return
        text = (m.get("text") or "").strip()
        sent_at = m.get("date", 0)
        words = text.upper().replace("/", "").split()
        if not words:
            return
        cmd, arg = words[0].split("@")[0], (words[1] if len(words) > 1 else None)
        if cmd in ("YES", "NO"):
            return self.answer(cmd, arg, sent_at)
        if cmd == "STATUS":
            return self.status()
        if cmd == "PENDING":
            p = self.state.d["pending"]
            return self.say("No approvals waiting." if not p else "\n".join(
                "%s: %s for %s (expires %s)" % (c, v["fix"], v["key"], hhmm(v["expires"]))
                for c, v in sorted(p.items())))
        self.say("glv-autopilot %s commands:\nYES <code>  run a proposed fix\nNO <code>  skip it\n"
                 "status  check now\npending  list open approvals" % VERSION)

    def answer(self, cmd, code, sent_at):
        pend = self.state.d["pending"]
        if code is None:
            if len(pend) != 1:
                return self.say("Please include the code, for example: YES %s"
                                % (sorted(pend)[0] if pend else "K7QH"))
            code = next(iter(pend))
        if code in self.state.d["used_codes"]:
            self.state.log("replay_refused", code=code)
            return self.say("Code %s was already used or has expired. Nothing was changed." % code)
        p = pend.get(code)
        if not p:
            self.state.log("unknown_code", code=code[:8])
            return self.say("No open approval with code %s. Nothing was changed." % code[:8])
        if self.clock() >= p["expires"] or sent_at >= p["expires"]:
            self._retire(code, "expired")
            return self.say("Approval %s expired. Nothing was changed." % code)
        if sent_at and sent_at < p["created"] - 5:
            # A message written before the proposal existed cannot approve it.
            self.state.log("stale_reply_refused", code=code)
            return self.say("That reply is older than approval %s. Nothing was changed." % code)
        self._retire(code, "answered " + cmd.lower())
        self.state.save()
        if cmd == "NO":
            self.state.log("declined", code=code, fix=p["fix"])
            return self.say("OK, skipped %s. I will not ask again about this for %d hours unless it "
                            "gets worse." % (code, self.cfg.realert_after_s // 3600))
        self.state.log("approved", code=code, fix=p["fix"], key=p["key"])
        self.apply(code, p)

    def status(self):
        """Check now. Fixable findings without an open approval get a fresh code."""
        fs = self.scan()
        if not fs:
            return self.say("%s: all checks pass." % self.cfg.label)
        self.say("%s: %d open item(s):\n%s" % (self.cfg.label, len(fs), "\n".join(
            "- [%s] %s" % (f.severity, f.title) for f in fs)))
        now = self.clock()
        for f in fs:
            if self._fix_allowed(f) and not any(p["key"] == f.key
                                                for p in self.state.d["pending"].values()):
                self.say(self.render(f, self._propose(f, now)))
                self.state.d["alerted"][f.key] = {"at": now, "severity": f.severity, "title": f.title}
        self.state.save()

    # ---- running a fix
    def _exec(self, argv):
        check_argv(self.cfg, argv)
        if shutil.which(argv[0]) is None:
            return 127
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=180)
        return p.returncode

    def _cooldown_reason(self, fix_id):
        now = self.clock()
        runs = [r for r in self.state.d["fix_runs"] if now - r["at"] < 86400]
        self.state.d["fix_runs"] = runs
        if len(runs) >= self.cfg.max_fixes_per_day:
            return "the daily limit of %d fixes is reached" % self.cfg.max_fixes_per_day
        last = [r for r in runs if r["fix"] == fix_id]
        if last and now - last[-1]["at"] < self.cfg.fix_cooldown_s:
            return "%s already ran %d min ago" % (fix_id, (now - last[-1]["at"]) // 60)
        return None

    def apply(self, code, p):
        fix = FIXES[p["fix"]]
        cfg = self.cfg
        # 1. Is the problem still there? Detect again right before acting.
        self.scan()
        f = next((x for x in self.findings if x.key == p["key"]), None)
        if f is None or f.fix != fix.id:
            self.state.log("not_needed", code=code)
            return self.say("%s: the problem is gone already, so I did nothing." % code)
        if f.note:
            return self.say("%s: on hold, nothing changed. %s" % (code, f.note))
        why = self._cooldown_reason(fix.id)
        if why:
            self.state.log("cooldown", code=code, why=why)
            return self.say("%s: not run, because %s. Nothing was changed." % (code, why))
        bk = None
        if fix._backup:
            bk = fix._backup(cfg)
            if self.host.stat(bk) is not None:
                bk += "-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(self.clock()))
        extra = {}
        if fix.id == "env-file-owner-only":
            st = self.host.stat(cfg.env_file)
            old = "%03o" % st[0] if st else "600"
            extra["old_mode"] = old if SAFE_MODE.match(old) else "600"
        steps, undo = fix.steps(cfg, bk), fix.undo(cfg, bk, extra)
        for s in steps + (undo or []):
            check_argv(cfg, s)   # all of it is checked before the first step runs
        if cfg.mode == "dry-run":
            self.state.log("dry_run", code=code, steps=steps)
            return self.say("DRY RUN %s: would run\n%s\nNothing was changed." % (
                code, "\n".join("  " + " ".join(s) for s in steps)))
        self.say("%s: approved. Running: %s ..." % (code, fix.title))
        self.state.d["fix_runs"].append({"fix": fix.id, "at": self.clock()})
        rec = {"code": code, "fix": fix.id, "key": p["key"], "at": self.clock(), "backup": bk,
               "undo": undo, "steps": [], "ok": False}
        if bk:
            rec["backup_of_sha256"] = self.host.sha256(cfg.llm_config)
        self.state.d["actions"][code] = rec
        self.state.save()
        for s in steps:
            check_argv(cfg, s)
            rc = self.exec(s)
            rec["steps"].append({"argv": s, "rc": rc})
            self.state.log("step", code=code, argv=s, rc=rc)
            if rc != 0:
                self.state.save()
                return self.say("%s: step failed (exit %d): %s\nStopped there.%s" % (
                    code, rc, " ".join(s), self._undo_hint(code, undo)))
        if bk:
            rec["backup_sha256"] = self.host.sha256(bk)
            if rec["backup_sha256"] != rec["backup_of_sha256"]:
                self.state.save()
                return self.say("%s: backup check failed; stopping.%s" % (code, self._undo_hint(code, undo)))
        rec["ok"] = True
        self.state.save()
        # 2. Did it work? Detect again after a pause.
        self.sleep(cfg.verify_after_s)
        self.scan()
        still = [x for x in self.findings if x.key == p["key"]]
        rec["verified"] = not still
        self.state.log("verified" if not still else "not_verified", code=code)
        self.state.save()
        if still:
            return self.say("%s: done, but the check still fails: %s%s" % (
                code, still[0].evidence[0] if still[0].evidence else still[0].title,
                self._undo_hint(code, undo)))
        self.state.d["alerted"].pop(p["key"], None)
        self.state.save()
        self.say("%s: done and verified. A fresh check %d s later no longer finds: %s.%s" % (
            code, cfg.verify_after_s, f.title, self._undo_hint(code, undo)))

    def _undo_hint(self, code, undo):
        if not undo:
            return ""
        return "\nUndo: sudo glv-autopilot undo %s, which runs:\n%s" % (code, "\n".join(short_steps(undo)))

    def undo(self, code):
        rec = self.state.d["actions"].get(code.upper())
        if not rec:
            raise SystemExit("no recorded action %s (see: glv-autopilot log)" % code)
        if not rec.get("undo"):
            raise SystemExit("action %s (%s) has nothing to undo" % (code, rec["fix"]))
        if rec.get("undone"):
            raise SystemExit("action %s was already undone" % code)
        for s in rec["undo"]:
            check_argv(self.cfg, s)
        if rec.get("backup") and self.host.stat(rec["backup"]) is None:
            raise SystemExit("backup %s is missing; not undoing" % rec["backup"])
        for s in rec["undo"]:
            if self.cfg.mode == "dry-run":
                print("would run: " + " ".join(s), file=self.out)
                continue
            check_argv(self.cfg, s)
            rc = self.exec(s)
            self.state.log("undo_step", code=code, argv=s, rc=rc)
            if rc != 0:
                raise SystemExit("undo step failed (exit %d): %s" % (rc, " ".join(s)))
        if self.cfg.mode != "dry-run":
            rec["undone"] = True
            self.state.save()
            self.say("%s: undone by the operator on the server." % code)
        return 0

    # ---- main loop
    def run(self, max_ticks=None):
        n = 0
        while max_ticks is None or n < max_ticks:
            start = self.clock()
            try:
                self.tick()
            except Exception as e:  # a broken pass must not stop the watchdog
                self.state.log("tick_error", error=type(e).__name__)
            n += 1
            deadline = start + self.cfg.interval_s
            while self.clock() < deadline:
                self.poll(int(max(1, min(25, deadline - self.clock()))))
                if max_ticks is not None:
                    break


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# --- command line -----------------------------------------------------------------
def print_check(cfg, findings, out):
    ap = Autopilot.__new__(Autopilot)
    ap.cfg, ap.tg = cfg, None
    ap.state = type("S", (), {"d": {"pending": {}}})()
    print("glv-autopilot %s - one read-only pass (mode: %s)\n" % (VERSION, cfg.mode), file=out)
    if not findings:
        print("All checks pass. Nothing to do.", file=out)
    for f in findings:
        text = ap.render(f, None)
        if f.fix and f.fix in cfg.fixes_enabled and cfg.mode != "notify" and not f.note:
            text = text.replace("Autopilot is in notify-only mode. To do it yourself, as root:",
                                "With your YES on Telegram, autopilot would run, as root:")
        print(text + "\n" + "-" * 60, file=out)
    print("Nothing on this server was changed.", file=out)


def print_fixes(cfg, out):
    print("The complete list of changes glv-autopilot can make. Nothing else can run.\n", file=out)
    for f in FIXES.values():
        bk = f._backup(cfg) if f._backup else None
        on = "enabled" if f.id in cfg.fixes_enabled else "disabled in config"
        print("%s  (%s)\n  %s" % (f.id, on, f.what), file=out)
        for s in f.steps(cfg, bk):
            print("    run:  " + " ".join(s), file=out)
        u = f.undo(cfg, bk, {"old_mode": "<previous mode>"})
        print("    undo: " + ("none possible" if u is None else "not needed" if not u else shell_line(u)),
              file=out)
        print("", file=out)


def find_chat(tg, out):
    """Setup helper: list the chats that recently messaged the bot. It does not
    confirm the updates, so nothing is consumed."""
    seen = {}
    for u in tg.updates(None, 0):
        m = u.get("message") or {}
        c, f = m.get("chat") or {}, m.get("from") or {}
        if "id" in c:
            seen[c["id"]] = (c.get("type", "?"), re.sub(r"[^\w .-]", "", f.get("first_name", ""))[:30])
    if not seen:
        print("No messages yet. Open your bot in Telegram, send it 'hello', then run this again.",
              file=out)
        return 1
    print("Chats that messaged your bot (put yours in chat_id):", file=out)
    for cid, (typ, name) in seen.items():
        print("  chat_id = %d    (%s chat, from %s)" % (cid, typ, name or "unknown"), file=out)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="glv-autopilot", description=__doc__.split("\n\n")[0])
    p.add_argument("--config", default="/etc/glv-autopilot/glv-autopilot.ini")
    p.add_argument("--dry-run", action="store_true", help="never change anything (overrides mode)")
    p.add_argument("--notify-only", action="store_true", help="alert, never offer fixes")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="one read-only pass, printed here; no Telegram")
    sub.add_parser("fixes", help="list every command autopilot may run, with its undo")
    sub.add_parser("find-chat", help="show the chat id of whoever last messaged your bot")
    sub.add_parser("test-telegram", help="send one test message to your chat")
    sub.add_parser("run", help="the watchdog loop (what the systemd unit runs)")
    u = sub.add_parser("undo", help="undo a fix by its approval code")
    u.add_argument("code")
    lg = sub.add_parser("log", help="show the local action log")
    lg.add_argument("-n", type=int, default=30)
    p.add_argument("--version", action="version", version="glv-autopilot " + VERSION)
    a = p.parse_args(argv)
    ov = {}
    if a.dry_run:
        ov[("autopilot", "mode")] = "dry-run"
    if a.notify_only:
        ov[("autopilot", "mode")] = "notify"
    cfg = Config(a.config if os.path.exists(a.config) or a.cmd not in ("check", "fixes") else None, ov)
    host = Host(cfg.env_file)
    if a.cmd == "fixes":
        print_fixes(cfg, sys.stdout)
        return 0
    if a.cmd == "check":
        findings, _ = detect(cfg, host)
        print_check(cfg, findings, sys.stdout)
        return 2 if any(f.severity == FAIL for f in findings) else 1 if findings else 0
    state = State(cfg.state_dir)
    if a.cmd == "log":
        if os.path.exists(state.log_path):
            with open(state.log_path) as fh:
                for ln in fh.readlines()[-a.n:]:
                    print(ln.rstrip())
        return 0
    if a.cmd == "undo":
        tg = Telegram(cfg.api_base, cfg.read_token()) if cfg.chat_id is not None else None
        return Autopilot(cfg, host, tg, state).undo(a.code)
    tg = Telegram(cfg.api_base, cfg.read_token())
    if a.cmd == "find-chat":
        return find_chat(tg, sys.stdout)
    if cfg.chat_id is None:
        raise SystemExit("set chat_id in [telegram] first: send your bot any message, then run "
                         "`glv-autopilot find-chat`")
    if a.cmd == "test-telegram":
        tg.send(cfg.chat_id, "glv-autopilot %s on %s can reach you. Mode: %s." % (VERSION, cfg.label, cfg.mode))
        print("Sent. Check Telegram.")
        return 0
    lock = open(os.path.join(cfg.state_dir, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("another glv-autopilot is already running")
    ap = Autopilot(cfg, host, tg, state)
    state.log("started", version=VERSION, mode=cfg.mode)
    ap.say("glv-autopilot %s started on %s (mode: %s). Send 'status' any time." % (VERSION, cfg.label, cfg.mode))
    ap.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
