"""A pretend Clarke validator host for testing course-check.sh.

A host is a dict (see `full_state()` and `fresh_state()`). `Host.build()` turns it into:

  root/      the fake file tree (passed to course-check.sh as COURSE_ROOT)
  fakebin/   fake `systemctl`, `ufw`, `journalctl`, `genlayer`, `patchelf` and glv-doctor
  toolbin/   links to the few real tools the script needs (bash, python3, grep, ...)
  calls.log  one JSON line per fake command call: its name, arguments and HOME

PATH is set to fakebin:toolbin only, so a real `patchelf`, `ufw` or `genlayer` on the test
machine can never leak in. Every address here is synthetic (repeated digits), not a real one.
"""
import copy
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COURSE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(COURSE))
SCRIPT = os.path.join(COURSE, "course-check.sh")

VALIDATOR = "0x" + "1" * 40
OPERATOR = "0x" + "2" * 40
OWNER = "0x" + "3" * 40
VER = "v0.6.1"
GOOD_INTERP = "/opt/genlayer/%s/opt/genvm/lib/ld-musl-x86_64.so.1" % VER
SECRET = "THIS-SECRET-VALUE-MUST-NEVER-BE-PRINTED"

REAL_TOOLS = ("bash", "sh", "env", "python3", "grep", "sed", "awk", "head", "tr", "sort", "wc",
              "readlink", "dirname", "basename", "stat", "find", "mktemp", "rm", "timeout", "id",
              "cat", "sleep", "tail", "cut")

SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"   # real tools come from the system folders first

DOCTOR_IDS = ("host.os", "host.cpu", "host.ram", "host.swap", "host.disk", "host.load", "host.python",
              "docker.daemon", "node.running", "node.restarts", "node.logs", "node.version",
              "net.ports", "net.exposure", "rpc.local", "rpc.upstream", "host.clock", "node.sync",
              "ops.health", "ops.metrics", "webdriver.health", "webdriver.watchdog", "secrets.file",
              "llm.provider", "secrets.names", "mon.alerts", "mon.alloy", "mon.metrics_path",
              "mon.alloy_ui")

UFW_OK = """Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), deny (routed)
New profiles: skip

To                         Action      From
--                         ------      ----
22/tcp (OpenSSH)           ALLOW IN    Anywhere
9153/tcp                   ALLOW IN    172.16.0.0/12              # alloy metrics
22/tcp (OpenSSH (v6))      ALLOW IN    Anywhere (v6)
"""
UFW_NO_9153 = "\n".join(l for l in UFW_OK.splitlines() if "9153" not in l) + "\n"
UFW_INACTIVE = "Status: inactive\n"

JOURNAL_OK = """starting genlayer node
precompiling GenVM runners
all metrics collectors started successfully mode=validator network=clarke
synced to chain head
"""


def full_state():
    """Every module finished: what a host looks like at the end of module 8 with Alloy on."""
    return {
        "files": True,
        "patchelf": True,
        "musl": False,
        "genlayer": True,
        "cli_version": "0.40.3",
        "interp": GOOD_INTERP,
        "owner_keystore": True,
        "node_keystore": True,
        "password_file_mode": 0o600,
        "systemd": {"active": "active", "enabled": "enabled", "restart": "always",
                    "since": "Sat 2026-12-05 10:00:00 UTC"},
        "ufw": UFW_OK,
        "journal": JOURNAL_OK,
        "chain": {"validator": VALIDATOR, "owner": OWNER, "operator": OPERATOR,
                  "vStake": "42000 GEN", "banned": "Not banned"},
        "doctor": {i: "pass" for i in DOCTOR_IDS},
    }


def fresh_state():
    """A new Ubuntu server before module 2: ufw present but off, nothing else."""
    doctor = {i: "pass" for i in ("host.os", "host.cpu", "host.ram", "host.swap", "host.disk",
                                  "host.load", "host.python", "docker.daemon", "net.ports",
                                  "net.exposure", "host.clock", "mon.metrics_path")}
    doctor.update({"docker.daemon": "fail", "node.running": "fail", "node.restarts": "skip",
                   "node.logs": "skip", "node.version": "skip", "rpc.local": "fail",
                   "rpc.upstream": "skip", "node.sync": "skip", "ops.health": "fail",
                   "ops.metrics": "fail", "webdriver.health": "skip", "webdriver.watchdog": "warn",
                   "secrets.file": "fail", "llm.provider": "skip", "secrets.names": "skip",
                   "mon.alerts": "warn", "mon.alloy": "skip", "mon.alloy_ui": "skip"})
    return {
        "files": False, "patchelf": False, "musl": False, "genlayer": False, "cli_version": None,
        "interp": None, "owner_keystore": False, "node_keystore": False,
        "password_file_mode": None,
        "systemd": {"active": "inactive", "enabled": "not-found", "restart": "", "since": ""},
        "ufw": UFW_INACTIVE, "journal": "", "chain": None, "doctor": doctor,
    }


def elf_with_interp(path, interp):
    """A minimal 64-bit little-endian ELF whose only program header is PT_INTERP."""
    data = interp.encode() + b"\0"
    off = 64 + 56
    ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8)
    header = ident + struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    phdr = struct.pack("<IIQQQQQQ", 3, 4, off, off, off, len(data), len(data), 1)
    with open(path, "wb") as f:
        f.write(header + phdr + data)


FAKE_COMMON = r'''#!%(py)s
import json, os, sys
STATE = json.load(open(%(state)r))
NAME = %(name)r
with open(%(log)r, "a") as f:
    f.write(json.dumps({"cmd": NAME, "args": sys.argv[1:], "home": os.environ.get("HOME", "")}) + "\n")
args = sys.argv[1:]
'''

FAKES = {
    "systemctl": r'''
sd = STATE["systemd"]
if args[:1] == ["is-active"]:
    print(sd["active"]); sys.exit(0 if sd["active"] == "active" else 3)
if args[:1] == ["is-enabled"]:
    print(sd["enabled"]); sys.exit(0 if sd["enabled"] == "enabled" else 1)
if args[:1] == ["show"] and "-p" in args:
    prop = args[args.index("-p") + 1]
    val = {"Restart": sd["restart"], "ActiveEnterTimestamp": sd["since"]}.get(prop, "")
    print(val if "--value" in args else "%s=%s" % (prop, val)); sys.exit(0)
sys.stderr.write("fake systemctl: unsupported %r\n" % args); sys.exit(1)
''',
    "ufw": r'''
if args[:1] == ["status"]:
    sys.stdout.write(STATE["ufw"]); sys.exit(0)
sys.stderr.write("fake ufw: unsupported %r\n" % args); sys.exit(1)
''',
    "journalctl": r'''
sys.stdout.write(STATE["journal"]); sys.exit(0)
''',
    "patchelf": r'''
sys.exit(1)
''',
    "glv-doctor": r'''
checks = [{"id": i, "title": i, "status": s, "detail": "fake detail for " + i,
           "fix": "fake fix for " + i if s in ("warn", "fail") else ""}
          for i, s in STATE["doctor"].items()]
print(json.dumps({"tool": "glv-doctor", "version": "fake", "checks": checks}))
sys.exit(2 if any(c["status"] == "fail" for c in checks) else 0)
''',
    "genlayer": r'''
if args[:2] == ["staking", "validator-info"] and "--json" in args:
    if STATE["chain"] is None:
        sys.stderr.write("Failed to get validator info\n"); sys.exit(1)
    flaky = STATE.get("chain_flaky", 0)
    if flaky:
        cnt = os.path.join(os.environ["COURSE_ROOT"], "..", "chain-tries")
        n = int(open(cnt).read()) if os.path.exists(cnt) else 0
        open(cnt, "w").write(str(n + 1))
        if n < flaky:
            sys.stderr.write("RPC error: rate limited\n"); sys.exit(1)
    sys.stdout.write(STATE.get("chain_preamble", ""))
    print(json.dumps(STATE["chain"], indent=2)); sys.exit(0)
sys.stderr.write("fake genlayer: unsupported %r\n" % args); sys.exit(1)
''',
}


class Host:
    def __init__(self, base, state):
        self.base = base
        self.state = copy.deepcopy(state)
        self.root = os.path.join(base, "root")
        self.fakebin = os.path.join(base, "fakebin")
        self.toolbin = os.path.join(base, "toolbin")
        self.log = os.path.join(base, "calls.log")
        self.state_file = os.path.join(base, "state.json")

    # ---- building

    def build(self):
        for d in (self.root, self.fakebin, self.toolbin):
            if os.path.exists(d):
                shutil.rmtree(d)
            os.makedirs(d)
        open(self.log, "w").close()
        for tool in REAL_TOOLS:
            real = shutil.which(tool, path=SYSTEM_PATH) or shutil.which(tool)
            if real:
                os.symlink(real, os.path.join(self.toolbin, tool))
        self._tree()
        self._fakes()
        return self

    def _w(self, rel, text="", mode=0o644):
        p = os.path.join(self.root, rel.lstrip("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        os.chmod(p, mode)
        return p

    def _tree(self):
        s = self.state
        os.makedirs(os.path.join(self.root, "root"), exist_ok=True)
        os.chmod(os.path.join(self.root, "root"), 0o700)
        if not s["files"]:
            return
        g = "opt/genlayer"
        os.makedirs(os.path.join(self.root, g, VER), exist_ok=True)
        os.symlink(VER, os.path.join(self.root, g, "current"))
        self._w(g + "/VERSION", VER + "\n")
        with open(os.path.join(KIT, "config", "config.clarke.yaml")) as f:
            cfg = f.read().replace("__VALIDATOR__", VALIDATOR).replace("__OPERATOR__", OPERATOR)
        self._w(g + "/%s/configs/node/config.yaml" % VER, cfg)
        self._w(g + "/%s/configs/node/protocol-manifest.json" % VER, '{"fake": "manifest"}\n')
        binp = os.path.join(self.root, g, VER, "opt/genvm/current/bin/genvm-modules")
        os.makedirs(os.path.dirname(binp), exist_ok=True)
        elf_with_interp(binp, s["interp"])
        self._w(GOOD_INTERP, "fake loader\n", 0o755)
        if s["node_keystore"]:
            self._w(g + "/%s/data/node/keystore/operator.json" % VER, SECRET, 0o600)
        self._w(g + "/node.env", "OPENROUTERKEY=%s\n" % SECRET, 0o600)
        if s.get("gl_validator_file", True):
            self._w("root/.gl-validator", VALIDATOR + "\n")
        if s.get("monitor_script") is not None:
            self._w("root/gl-monitor.sh", s["monitor_script"], 0o700)
        ks = os.path.join(self.root, "root/.genlayer/keystores")
        self._w("root/.genlayer/keystores/operator.json", SECRET, 0o600)
        if s["owner_keystore"]:
            self._w("root/.genlayer/keystores/owner.json", SECRET, 0o600)
        os.chmod(ks, 0o700)
        if s["password_file_mode"] is not None:
            self._w("root/owner-password.txt", SECRET, s["password_file_mode"])
        self._w("root/.ntfy_topic", SECRET, 0o600)
        with open(os.path.join(KIT, "systemd", "genlayer-node.service")) as f:
            self._w("etc/systemd/system/genlayer-node.service", f.read())
        self._w("etc/cron.d/gl-webdriver-watchdog", "*/5 * * * * root /root/webdriver-watchdog.sh\n", 0o600)
        self._w("etc/cron.d/gl-monitor", "*/5 * * * * root /root/gl-monitor.sh\n", 0o600)
        if s["musl"]:
            self._w("lib/ld-musl-x86_64.so.1", "fake musl\n", 0o755)

    def _fakes(self):
        with open(self.state_file, "w") as f:
            json.dump(self.state, f)
        for name, body in FAKES.items():
            if name == "patchelf" and not self.state["patchelf"]:
                continue
            if name == "genlayer":
                continue
            p = os.path.join(self.fakebin, name)
            with open(p, "w") as f:
                f.write(FAKE_COMMON % {"py": sys.executable, "state": self.state_file,
                                       "name": name, "log": self.log} + body)
            os.chmod(p, 0o755)
        if self.state["genlayer"]:
            pkg = os.path.join(self.base, "npm/lib/node_modules/genlayer")
            if os.path.exists(pkg):
                shutil.rmtree(pkg)
            os.makedirs(os.path.join(pkg, "dist"))
            with open(os.path.join(pkg, "package.json"), "w") as f:
                json.dump({"name": "genlayer", "version": self.state["cli_version"]}, f)
            entry = os.path.join(pkg, "dist", "index.js")
            with open(entry, "w") as f:
                f.write(FAKE_COMMON % {"py": sys.executable, "state": self.state_file,
                                       "name": "genlayer", "log": self.log} + FAKES["genlayer"])
            os.chmod(entry, 0o755)
            os.symlink(entry, os.path.join(self.fakebin, "genlayer"))

    # ---- running

    def run(self, *args, env=None):
        e = {"PATH": self.fakebin + ":" + self.toolbin, "COURSE_ROOT": self.root,
             "COURSE_DOCTOR": os.path.join(self.fakebin, "glv-doctor"), "HOME": "/nonexistent-home",
             "TMPDIR": os.path.join(self.base, "tmp"), "COURSE_RETRY_SLEEP": "0"}
        os.makedirs(e["TMPDIR"], exist_ok=True)
        e.update(env or {})
        p = subprocess.run([os.path.join(self.toolbin, "bash"), SCRIPT] + list(args), env=e,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        return p

    def calls(self):
        with open(self.log) as f:
            return [json.loads(l) for l in f if l.strip()]

    def snapshot(self):
        """Every path under the fake root with its type, mode, size, content hash or link target."""
        out = {}
        for dirpath, dirnames, filenames in os.walk(self.root, followlinks=False):
            for n in sorted(dirnames + filenames):
                p = os.path.join(dirpath, n)
                st = os.lstat(p)
                rel = os.path.relpath(p, self.root)
                if stat.S_ISLNK(st.st_mode):
                    out[rel] = ("link", os.readlink(p))
                elif stat.S_ISDIR(st.st_mode):
                    out[rel] = ("dir", oct(st.st_mode & 0o7777))
                else:
                    with open(p, "rb") as f:
                        h = hashlib.sha256(f.read()).hexdigest()
                    out[rel] = ("file", oct(st.st_mode & 0o7777), st.st_size, h, st.st_mtime_ns)
        return out


def verdicts(stdout):
    """{module number: PASS | FAIL | SKIP} from course-check output."""
    out = {}
    for line in stdout.splitlines():
        if line.startswith("=> Module "):
            n, v = line[len("=> Module "):].split(": ")
            out[int(n)] = v.strip()
    return out
