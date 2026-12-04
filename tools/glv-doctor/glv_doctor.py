#!/usr/bin/env python3
"""glv-doctor: read-only health check for a GenLayer validator host.

Prints a pass / warn / fail checklist with a plain-language fix for every
problem it finds. It changes nothing on the host: it only runs a fixed list of
read-only commands, reads a few non-secret files, and makes HTTP requests to
the node's own ports.

It never reads the node's env file (node.env). To see whether an LLM provider
is configured it asks `grep -c` to COUNT lines that start with a known
variable name; only that number comes back, never a value.

Python standard library only. Usage: sudo python3 glv_doctor.py [--json]
"""
import argparse
import email.utils
import ipaddress
import json
import os
import re
import shutil
import stat as statmod
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
PASS, WARN, FAIL, SKIP = "pass", "warn", "fail", "skip"

# --- facts taken from the kit and the official docs -------------------------
MIN_CORES = 8                    # docs.genlayer.com/validators/setup-guide
MIN_RAM_GB = 16                  # same page
MIN_DISK_GB = 128                # same page ("128 GB SSD/NVMe")
MIN_NODE_VERSION = "v0.6.1"      # same page: Clarke needs v0.6.1 or later
NODE_UNIT = "genlayer-node"      # kit: systemd/genlayer-node.service
NODE_CONTAINER = "genlayer-node"             # docs: Docker Compose install
WEBDRIVER = "genlayer-node-webdriver"        # kit + docs
ALLOY = "genlayer-node-alloy"                # docs: monitoring profile
DOCKER_RANGE = "172.16.0.0/12"               # Docker's default private range
TAGS_URL = ("https://hub.docker.com/v2/repositories/yeagerai/genlayer-node/"
            "tags?page_size=100&ordering=last_updated")
LLM_KEY_NAMES = (  # variable names listed in the setup guide
    "HEURISTKEY", "ANTHROPICKEY", "OPENAIKEY", "XAIKEY", "GEMINIKEY",
    "OPENROUTERKEY", "COMPUT3KEY", "IOINTELLIGENCEKEY", "MORPHEUS_API_KEY",
    "LIBERTAI_API_KEY", "ATOMAKEY", "UNHARDCODED_API_KEY")
RPC_KEY_NAME = "GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY"
PASSWORD_NAME = "GENLAYERNODE_PASSWORD"

# Every command the doctor may run. Anything else is refused before it starts.
ALLOWED_COMMANDS = (
    ("uname", "-m"),
    ("docker", "version"),
    ("docker", "inspect"),
    ("docker", "port"),
    ("docker", "logs"),
    ("systemctl", "is-active"),
    ("systemctl", "show"),
    ("journalctl", "-u"),
    ("timedatectl", "show"),
    ("ss", "-H", "-ltn"),
    ("ufw", "status", "verbose"),
    ("grep", "-c", "-E"),
)
# Files whose contents the doctor must never load.
SECRET_PATH_PARTS = ("node.env", ".env", "keystore", ".ntfy_topic", "password")


class Refused(Exception):
    """Raised when code asks for something outside the read-only allowlist."""


class Host:
    """Everything the doctor learns about the machine goes through here."""

    def run(self, argv, timeout=15):
        if not any(tuple(argv[:len(a)]) == a for a in ALLOWED_COMMANDS):
            raise Refused("command not on the read-only allowlist: %s" % argv[0])
        if shutil.which(argv[0]) is None:
            return 127, ""
        try:
            p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               timeout=timeout, text=True, errors="replace")
            return p.returncode, p.stdout
        except (subprocess.TimeoutExpired, OSError):
            return 124, ""

    def read_text(self, path, limit=65536):
        low = path.lower()
        if any(part in low for part in SECRET_PATH_PARTS):
            raise Refused("refusing to read a file that may hold secrets: %s" % path)
        try:
            with open(path, "r", errors="replace") as fh:
                return fh.read(limit)
        except OSError:
            return None

    def stat(self, path):
        """(permission bits, size) or None. Never opens the file."""
        try:
            st = os.stat(path)
            return statmod.S_IMODE(st.st_mode), st.st_size
        except OSError:
            return None

    def readlink(self, path):
        try:
            return os.path.realpath(path) if os.path.islink(path) else None
        except OSError:
            return None

    def http(self, url, body=None, timeout=6):
        """(status, text, headers) or (None, error text, {})."""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers={
            "Content-Type": "application/json", "User-Agent": "glv-doctor/" + VERSION})
        local = re.match(r"https?://(127\.0\.0\.1|localhost)[:/]", url)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local \
            else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read(4_000_000).decode("utf-8", "replace"), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, "", dict(e.headers or {})
        except Exception as e:  # connection refused, timeout, DNS, TLS
            return None, type(e).__name__, {}

    def cpu_count(self):
        return os.cpu_count() or 0

    def disk(self, path):
        """(total bytes, free bytes) or None."""
        try:
            u = shutil.disk_usage(path)
            return u.total, u.free
        except OSError:
            return None

    def is_root(self):
        return os.geteuid() == 0

    def now(self):
        return time.time()

    def python_version(self):
        return sys.version_info[:3]


class Result:
    def __init__(self, cid, title, status, detail, fix=""):
        self.id, self.title, self.status, self.detail, self.fix = cid, title, status, detail, fix

    def as_dict(self):
        return {"id": self.id, "title": self.title, "status": self.status,
                "detail": self.detail, "fix": self.fix}


class Ctx:
    """Shared, lazily collected facts so each command runs once."""

    def __init__(self, host, args):
        self.h, self.a, self._c = host, args, {}

    def memo(self, key, fn):
        if key not in self._c:
            self._c[key] = fn()
        return self._c[key]

    def config(self):
        def load():
            text = self.h.read_text(self.a.config)
            return parse_simple_yaml(text) if text else {}
        return self.memo("config", load)

    def port(self, name, default):
        try:
            return int(self.config().get("node.%s.port" % name, default))
        except (TypeError, ValueError):
            return default

    def listeners(self):
        def load():
            rc, out = self.h.run(["ss", "-H", "-ltn"])
            return parse_ss(out) if rc == 0 else None
        return self.memo("ss", load)

    def container(self, name):
        """dict(status, health, image, ips) or None when the container is absent."""
        def load():
            fmt = ("{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"
                   "|{{.Config.Image}}|{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}")
            rc, out = self.h.run(["docker", "inspect", "-f", fmt, name])
            if rc != 0 or "|" not in out:
                return None
            s, hl, img, ips = (out.strip().split("|") + ["", "", ""])[:4]
            return {"status": s, "health": hl, "image": img, "ips": ips.split()}
        return self.memo("ct:" + name, load)

    def docker_ok(self):
        def load():
            rc, out = self.h.run(["docker", "version", "--format", "{{.Server.Version}}"])
            return (rc, out.strip())
        return self.memo("docker", load)

    def node_mode(self):
        """'systemd', 'docker' or None, plus whether the node is running."""
        def load():
            rc, out = self.h.run(["systemctl", "is-active", NODE_UNIT])
            state = out.strip()
            if state == "active":
                return "systemd", True, state
            c = self.container(NODE_CONTAINER)
            if c:
                return "docker", c["status"] == "running", c["status"]
            if rc != 127 and state and state != "inactive":
                return "systemd", False, state
            unit = self.h.stat("/etc/systemd/system/%s.service" % NODE_UNIT)
            return ("systemd" if unit else None), False, state or "not found"
        return self.memo("mode", load)

    def metrics(self):
        def load():
            st, text, _ = self.h.http("http://127.0.0.1:%d/metrics" % self.port("ops", 9153))
            return st, (text if st == 200 else "")
        return self.memo("metrics", load)

    def ufw(self):
        def load():
            rc, out = self.h.run(["ufw", "status", "verbose"])
            if rc == 127:
                return {"state": "absent"}
            if rc != 0 or "Status:" not in out:
                return {"state": "unknown"}
            return parse_ufw(out)
        return self.memo("ufw", load)

    def env_count(self, names):
        """How many lines of the env file set one of `names` to a non-empty value.

        Only grep opens the file, and only its count is returned."""
        if self.a.no_env_scan or self.h.stat(self.a.env_file) is None:
            return None
        pat = r"^[[:space:]]*(export[[:space:]]+)?(%s)=[\"']?[^\"'[:space:]]" % "|".join(names)
        rc, out = self.h.run(["grep", "-c", "-E", pat, self.a.env_file])
        try:
            return int(out.strip())
        except ValueError:
            return None


# --- small parsers -----------------------------------------------------------
def parse_simple_yaml(text):
    """Flatten nested 'key: value' YAML into {'a.b.c': 'value'}. Scalars only."""
    out, stack = {}, []
    for raw in text.splitlines():
        line = raw.split(" #")[0].rstrip()
        m = re.match(r"^(\s*)([A-Za-z0-9_\-]+):\s*(.*)$", line)
        if not m:
            continue
        indent, key, val = len(m.group(1)), m.group(2), m.group(3).strip().strip("'\"")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = ".".join([k for _, k in stack] + [key])
        if val == "":
            stack.append((indent, key))
        else:
            out[path] = val
    return out


def parse_ss(out):
    """{port: set(bind addresses)} from `ss -H -ltn`."""
    ports = {}
    for line in out.splitlines():
        f = line.split()
        if len(f) < 4 or ":" not in f[3]:
            continue
        addr, _, port = f[3].rpartition(":")
        if port.isdigit():
            ports.setdefault(int(port), set()).add(addr.strip("[]").split("%")[0])
    return ports


def is_loopback(addr):
    return addr.startswith("127.") or addr == "::1"


def parse_ufw(out):
    """Parse `ufw status verbose` into state, default policy and ordered rules."""
    info = {"state": "inactive", "default_in": "deny", "rules": []}
    m = re.search(r"^Status:\s*(\w+)", out, re.M)
    if m:
        info["state"] = m.group(1).lower()
    m = re.search(r"^Default:\s*(\w+)\s*\(incoming\)", out, re.M)
    if m:
        info["default_in"] = m.group(1).lower()
    for line in out.splitlines():
        cols = re.split(r"\s{2,}", line.strip())
        if len(cols) < 3 or not re.match(r"^(ALLOW|DENY|REJECT|LIMIT)\b", cols[1]):
            continue
        action = cols[1].split()
        if len(action) > 1 and action[1] != "IN":
            continue  # OUT and FWD rules do not decide incoming traffic
        v6 = "(v6)" in line
        to = re.sub(r"\(.*?\)", "", cols[0])
        to = re.sub(r"\s+on\s+\S+", "", to).strip()
        src = re.sub(r"\(.*?\)", "", cols[2])
        src = re.sub(r"\s+on\s+\S+", "", src).strip()
        info["rules"].append({"action": action[0], "to": to, "src": src.split()[0] if src else "",
                              "v6": v6})
    return info


def _port_match(spec, port):
    """Does a ufw 'To' column cover TCP `port`? None means the spec names an app."""
    tok = spec.split()
    if tok and re.match(r"^[0-9a-fA-F:.]+(/\d+)?$", tok[0]) and ("." in tok[0] or ":" in tok[0]):
        tok = tok[1:]  # leading destination address
    if not tok or tok[0] == "Anywhere":
        tok = tok[1:]
        if not tok:
            return True
    ports, _, proto = tok[0].partition("/")
    if proto not in ("", "tcp"):
        return False
    hit = False
    for part in ports.split(","):
        lo, _, hi = part.partition(":")
        if not lo.isdigit():
            return None
        if int(lo) <= port <= int(hi or lo):
            hit = True
    return hit


def ufw_allows(info, port, ip):
    """First matching ufw rule decides, as in ufw itself. Returns True/False."""
    addr = ipaddress.ip_address(ip)
    for r in info["rules"]:
        if r["v6"] != (addr.version == 6):
            continue
        if not _port_match(r["to"], port):
            continue
        if r["src"] != "Anywhere":
            try:
                if addr not in ipaddress.ip_network(r["src"], strict=False):
                    continue
            except ValueError:
                continue
        return r["action"] in ("ALLOW", "LIMIT")
    return info["default_in"] == "allow"


def ver_tuple(v):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def meminfo(text):
    return {m.group(1): int(m.group(2)) * 1024
            for m in re.finditer(r"^(\w+):\s+(\d+) kB", text or "", re.M)}


def metric_value(text, name):
    m = re.search(r"^%s(?:\{[^}]*\})?\s+([0-9.eE+\-]+)" % re.escape(name), text, re.M)
    return float(m.group(1)) if m else None


def rpc(h, url, method):
    """(result, problem, headers). problem starts with 'no answer' when nothing replied."""
    st, text, hdr = h.http(url, {"jsonrpc": "2.0", "method": method, "params": [], "id": 1})
    if st is None:
        return None, "no answer: %s" % text, hdr
    if st != 200:
        return None, "HTTP %s" % st, hdr
    try:
        doc = json.loads(text)
    except ValueError:
        return None, "reply was not JSON", hdr
    if not isinstance(doc, dict) or "result" not in doc:
        return None, "the method returned an error", hdr
    return doc["result"], None, hdr


def gb(n):
    return n / 1024 ** 3


# --- checks ------------------------------------------------------------------
def check_os(c):
    rc, arch = c.h.run(["uname", "-m"])
    name = re.search(r'^PRETTY_NAME="?([^"\n]+)', c.h.read_text("/etc/os-release") or "", re.M)
    label = "%s, %s" % (name.group(1) if name else "unknown OS", arch.strip() or "unknown CPU type")
    if arch.strip() not in ("x86_64", "amd64"):
        return Result("host.os", "Operating system", FAIL, label,
                      "GenLayer publishes the node for 64-bit AMD64 (x86_64) Linux only. "
                      "Move the validator to an x86_64 server.")
    return Result("host.os", "Operating system", PASS, label)


def check_cpu(c):
    n = c.h.cpu_count()
    if n < MIN_CORES:
        return Result("host.cpu", "CPU cores", WARN, "%d cores; the docs ask for %d" % (n, MIN_CORES),
                      "Resize the server to at least %d vCPU. A smaller box can time out on "
                      "transactions, and timeouts count as idleness." % MIN_CORES)
    return Result("host.cpu", "CPU cores", PASS, "%d cores" % n)


def check_ram(c):
    mi = c.memo("mem", lambda: meminfo(c.h.read_text("/proc/meminfo")))
    total, avail = mi.get("MemTotal"), mi.get("MemAvailable")
    if not total:
        return Result("host.ram", "Memory", SKIP, "could not read /proc/meminfo")
    # A "16 GB" cloud server reports about 15.2-15.6 GiB, so allow a small margin.
    if gb(total) < MIN_RAM_GB - 1.5:
        return Result("host.ram", "Memory", WARN,
                      "%.1f GB installed; the docs ask for %d GB" % (gb(total), MIN_RAM_GB),
                      "Resize the server to %d GB RAM or more." % MIN_RAM_GB)
    if avail is not None and avail / total < 0.10:
        return Result("host.ram", "Memory", WARN,
                      "only %.1f GB of %.1f GB is free for new work" % (gb(avail), gb(total)),
                      "Find what is using memory with `ps aux --sort=-%mem | head`. If it is the "
                      "webdriver, `docker restart genlayer-node-webdriver` frees it.")
    return Result("host.ram", "Memory", PASS,
                  "%.1f GB installed, %.1f GB available" % (gb(total), gb(avail or 0)))


def check_swap(c):
    mi = c.memo("mem", lambda: meminfo(c.h.read_text("/proc/meminfo")))
    total, free = mi.get("SwapTotal"), mi.get("SwapFree", 0)
    if total is None:
        return Result("host.swap", "Swap", SKIP, "could not read /proc/meminfo")
    if total == 0:
        return Result("host.swap", "Swap", WARN, "no swap; the docs recommend swap on top of RAM",
                      "Add a swap file: `fallocate -l 16G /swapfile && chmod 600 /swapfile && "
                      "mkswap /swapfile && swapon /swapfile`, then add "
                      "`/swapfile none swap sw 0 0` to /etc/fstab.")
    used = 1 - free / total
    if used > 0.5:
        return Result("host.swap", "Swap", WARN,
                      "%.0f%% of %.0f GB swap is in use" % (used * 100, gb(total)),
                      "Heavy swap use means the server is short of RAM. Check memory use and "
                      "consider a bigger server.")
    return Result("host.swap", "Swap", PASS, "%.0f GB swap, %.0f%% used" % (gb(total), used * 100))


def check_disk(c):
    d = c.h.disk(c.a.install_dir) or c.h.disk("/")
    if not d:
        return Result("host.disk", "Disk space", SKIP, "could not measure the disk")
    total, free = d
    pct = free / total * 100
    detail = "%.0f GB free of %.0f GB (%.0f%% free)" % (gb(free), gb(total), pct)
    cleanup = ("See what is large with `du -sh %s/*` and `docker system df`. Remove old Docker "
               "images with `docker image prune`. Do not delete the node's data folder."
               % c.a.install_dir)
    if pct < 10:
        return Result("host.disk", "Disk space", FAIL, detail, cleanup)
    if pct < 20:
        return Result("host.disk", "Disk space", WARN, detail, cleanup)
    if gb(total) < MIN_DISK_GB * 0.9:
        return Result("host.disk", "Disk space", WARN,
                      detail + "; the docs ask for a %d GB disk" % MIN_DISK_GB,
                      "Plan a bigger disk or volume before the node's data grows into it.")
    return Result("host.disk", "Disk space", PASS, detail)


def check_load(c):
    txt = c.h.read_text("/proc/loadavg") or ""
    cores = max(c.h.cpu_count(), 1)
    try:
        l15 = float(txt.split()[2])
    except (IndexError, ValueError):
        return Result("host.load", "CPU load", SKIP, "could not read /proc/loadavg")
    detail = "15-minute load %.2f on %d cores" % (l15, cores)
    if l15 > cores * 1.5:
        return Result("host.load", "CPU load", WARN, detail,
                      "The CPU has been overloaded for 15 minutes. Run `top` to see what is "
                      "using it. If it is always the node, the server is too small.")
    return Result("host.load", "CPU load", PASS, detail)


def check_clock(c):
    rc, out = c.h.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"])
    synced = out.strip()
    skew = c.memo("skew", lambda: None)
    fix = ("Turn on time sync: `timedatectl set-ntp true`, wait a minute, then check with "
           "`timedatectl status`.")
    if skew is not None and abs(skew) > 30:
        return Result("host.clock", "Clock sync", FAIL,
                      "clock is about %d seconds off the chain RPC server's time" % round(abs(skew)),
                      fix)
    if rc != 0 or synced not in ("yes", "no"):
        return Result("host.clock", "Clock sync", SKIP, "timedatectl is not available here")
    if synced == "no":
        return Result("host.clock", "Clock sync", WARN, "the system clock is not synchronised", fix)
    extra = "" if skew is None else "; %.0f s from the chain RPC server's clock" % abs(skew)
    return Result("host.clock", "Clock sync", PASS, "synchronised by NTP" + extra)


def check_python(c):
    v = c.h.python_version()
    if v < (3, 10):
        return Result("host.python", "Python 3", WARN,
                      "python3 is %d.%d; the docs ask for 3.10 or newer" % v[:2],
                      "Use Ubuntu 22.04 or 24.04, which ship a new enough python3. GenVM's setup "
                      "script needs it.")
    return Result("host.python", "Python 3", PASS, "python3 %d.%d.%d" % v)


def check_docker(c):
    rc, ver = c.docker_ok()
    if rc == 127:
        return Result("docker.daemon", "Docker", FAIL, "docker is not installed",
                      "Install it: `curl -fsSL https://get.docker.com | sh && systemctl enable "
                      "--now docker`. The webdriver the node needs runs in Docker.")
    if rc != 0 or not ver:
        return Result("docker.daemon", "Docker", FAIL, "the Docker daemon did not answer",
                      "Start it with `systemctl enable --now docker`. If you are not root, run "
                      "this check with sudo.")
    return Result("docker.daemon", "Docker", PASS, "daemon running, version %s" % ver)


def check_node(c):
    mode, running, state = c.node_mode()
    if mode is None:
        return Result("node.running", "Node process", FAIL,
                      "found neither the %s systemd service nor a %s container"
                      % (NODE_UNIT, NODE_CONTAINER),
                      "Install the node first (the kit's install.sh does this), or pass "
                      "--install-dir and --config if it lives somewhere unusual.")
    if not running:
        fix = ("Start it: `systemctl start genlayer-node`, then read why it stopped: "
               "`journalctl -u genlayer-node -n 50 --no-pager`." if mode == "systemd" else
               "Start it: `docker compose --profile node up -d`, then read why it stopped: "
               "`docker logs --tail 50 genlayer-node`.")
        return Result("node.running", "Node process", FAIL, "%s node is %s" % (mode, state), fix)
    return Result("node.running", "Node process", PASS, "running (%s)" % mode)


def check_restarts(c):
    mode, running, _ = c.node_mode()
    if mode != "systemd":
        return Result("node.restarts", "Node restarts", SKIP, "only checked for the systemd service")
    rc, out = c.h.run(["systemctl", "show", NODE_UNIT, "-p", "NRestarts", "--value"])
    if rc != 0 or not out.strip().isdigit():
        return Result("node.restarts", "Node restarts", SKIP, "systemd did not report a restart count")
    n = int(out.strip())
    if n > 5:
        return Result("node.restarts", "Node restarts", WARN,
                      "systemd has restarted the node %d times since boot" % n,
                      "The node may be crash-looping. Read the last errors with `journalctl -u "
                      "genlayer-node -p err -n 30 --no-pager` and compare them with "
                      "docs/TROUBLESHOOTING.md in the kit.")
    return Result("node.restarts", "Node restarts", PASS, "%d restarts since boot" % n)


def check_logs_fresh(c):
    mode, running, _ = c.node_mode()
    if mode != "systemd" or not running:
        return Result("node.logs", "Node log activity", SKIP, "needs the running systemd service")
    rc, out = c.h.run(["journalctl", "-u", NODE_UNIT, "-n", "1", "-o", "short-unix", "--no-pager"])
    m = re.match(r"^(\d+)\.", out.strip().splitlines()[-1]) if out.strip() else None
    if rc != 0 or not m:
        return Result("node.logs", "Node log activity", SKIP, "could not read the journal (try sudo)")
    age = c.h.now() - int(m.group(1))
    if age > 900:
        return Result("node.logs", "Node log activity", WARN,
                      "the node has logged nothing for %d minutes" % (age // 60),
                      "A silent node is usually stalled. Restart it with `systemctl restart "
                      "genlayer-node` and watch `journalctl -u genlayer-node -f`.")
    return Result("node.logs", "Node log activity", PASS, "last log line %d seconds ago" % age)


def installed_version(c):
    st, text = c.metrics()
    m = re.search(r'^genlayer_node_info\{[^}]*\bversion="([^"]+)"', text, re.M)
    if m:
        return m.group(1), "the running node"
    mode = c.node_mode()[0]
    if mode == "docker":
        img = (c.container(NODE_CONTAINER) or {}).get("image", "")
        return (img.rpartition(":")[2] if ":" in img else None), "the container image tag"
    v = (c.h.read_text(os.path.join(c.a.install_dir, "VERSION")) or "").strip()
    if v:
        return v, "the VERSION file"
    link = c.h.readlink(os.path.join(c.a.install_dir, "current"))
    return (os.path.basename(link) if link else None), "the 'current' link"


def latest_version(c):
    if c.a.latest:
        return c.a.latest, "given with --latest"
    if c.a.offline:
        return None, "offline"
    st, text, _ = c.h.http(TAGS_URL, timeout=8)
    if st != 200:
        return None, "Docker Hub did not answer"
    try:
        names = [r.get("name", "") for r in json.loads(text).get("results", [])]
    except (ValueError, AttributeError):
        return None, "Docker Hub reply not understood"
    stable = [n for n in names if ver_tuple(n)]
    return (max(stable, key=ver_tuple) if stable else None), "newest tag of yeagerai/genlayer-node"


def check_version(c):
    cur, src = installed_version(c)
    if not ver_tuple(cur):
        return Result("node.version", "Node version", SKIP,
                      "could not tell which node version is installed")
    if ver_tuple(cur) < ver_tuple(MIN_NODE_VERSION):
        return Result("node.version", "Node version", FAIL,
                      "%s is older than %s, the oldest the docs allow on Clarke"
                      % (cur, MIN_NODE_VERSION),
                      "Upgrade the node. The steps are in the kit's docs/OPERATIONS.md, "
                      "section 4 (install next to the old release, then repoint the link).")
    latest, how = latest_version(c)
    if not ver_tuple(latest):
        return Result("node.version", "Node version", WARN,
                      "%s installed (from %s); could not look up the newest release: %s"
                      % (cur, src, how),
                      "Check the release announcement, or re-run with `--latest vX.Y.Z`.")
    if ver_tuple(cur) < ver_tuple(latest):
        return Result("node.version", "Node version", WARN,
                      "%s installed, %s is available (%s)" % (cur, latest, how),
                      "Confirm in the validator release announcement that %s is meant for your "
                      "network, then upgrade using docs/OPERATIONS.md section 4." % latest)
    return Result("node.version", "Node version", PASS, "%s (newest known: %s)" % (cur, latest))


def check_ports(c):
    ls = c.listeners()
    if ls is None:
        return Result("net.ports", "Node ports listening", SKIP, "`ss` is not available")
    want = [(c.port("rpc", 9151), "RPC"), (c.port("ops", 9153), "health and metrics"),
            (c.port("admin", 9155), "admin")]
    missing = ["%d (%s)" % (p, n) for p, n in want if p not in ls]
    if missing:
        running = c.node_mode()[1]
        return Result("net.ports", "Node ports listening", FAIL,
                      "nothing is listening on " + ", ".join(missing),
                      ("The node is running but has not opened these ports. Right after a start "
                       "it may still be precompiling; wait a few minutes and run this again. "
                       "If it stays this way, check the port numbers in config.yaml."
                       if running else "Start the node; these ports open once it is up."))
    return Result("net.ports", "Node ports listening", PASS,
                  ", ".join("%d %s" % (p, n) for p, n in want))


def check_exposure(c):
    ls, fw = c.listeners(), c.ufw()
    if ls is None:
        return Result("net.exposure", "Ports closed to the internet", SKIP, "`ss` is not available")
    if fw["state"] == "unknown":
        return Result("net.exposure", "Ports closed to the internet", SKIP,
                      "could not read the firewall state (run with sudo)")
    names = {c.port("rpc", 9151): "RPC", c.port("ops", 9153): "ops", c.port("admin", 9155): "admin",
             3999: "GenVM manager", 4444: "webdriver", 2375: "Docker API proxy"}
    public = "198.51.100.7"  # a documentation address standing in for "any internet host"
    open_ports = []
    for p, n in sorted(names.items()):
        if p in ls and not all(is_loopback(a) for a in ls[p]):
            if fw["state"] != "active" or ufw_allows(fw, p, public):
                open_ports.append("%d (%s)" % (p, n))
    if open_ports:
        why = "ufw is not active" if fw["state"] != "active" else "a ufw rule lets everyone in"
        return Result("net.exposure", "Ports closed to the internet", WARN,
                      "%s and these ports accept outside connections: %s"
                      % (why, ", ".join(open_ports)),
                      "Unless your cloud provider's firewall already blocks them, close them: "
                      "`ufw allow OpenSSH && ufw --force enable`, and delete any rule that opens "
                      "a node port to Anywhere (`ufw status numbered`, `ufw delete <n>`).")
    return Result("net.exposure", "Ports closed to the internet", PASS,
                  "node ports are not open to outside addresses")


def check_rpc(c):
    url = "http://127.0.0.1:%d" % c.port("rpc", 9151)
    res, err, _ = rpc(c.h, url, "eth_chainId")
    want = c.config().get("consensus.chainid")
    if res is None and err.startswith("no answer"):
        return Result("rpc.local", "Node RPC answers", FAIL,
                      "no answer from the node's RPC on port %d" % c.port("rpc", 9151),
                      "Check the node is running and past startup: `journalctl -u genlayer-node "
                      "-n 30 --no-pager`. The RPC port opens only after the node has started.")
    if res is None:
        return Result("rpc.local", "Node RPC answers", WARN,
                      "the RPC port answered, but not with a chain id (%s)" % err,
                      "The port is open, so the node is up. Check that the `ethereum` endpoint "
                      "group is enabled under `node.rpc.endpoints` in config.yaml, or run "
                      "`./bin/genlayernode doctor` from the install folder for a deeper check.")
    try:
        got = int(res, 16)
    except (TypeError, ValueError):
        return Result("rpc.local", "Node RPC answers", WARN, "RPC answered with an odd chain id",
                      "Run `./bin/genlayernode doctor` from the install folder for a deeper check.")
    if want and str(got) != str(want):
        return Result("rpc.local", "Node RPC answers", FAIL,
                      "node reports chain id %d but config.yaml says %s" % (got, want),
                      "The node is pointed at a different chain than its config expects. Compare "
                      "`rollup` and `consensus` in config.yaml with the kit's "
                      "config/config.clarke.yaml.")
    return Result("rpc.local", "Node RPC answers", PASS, "chain id %d" % got)


def check_upstream(c):
    if c.a.offline:
        return Result("rpc.upstream", "Chain RPC reachable", SKIP, "skipped (--offline)")
    url = c.config().get("rollup.genlayerchainrpcurl")
    if not url or not url.startswith("https://"):
        return Result("rpc.upstream", "Chain RPC reachable", SKIP,
                      "no chain RPC address found in config.yaml")
    res, err, hdr = rpc(c.h, url, "eth_chainId")
    date = hdr.get("Date") or hdr.get("date")
    if date:
        try:
            c._c["skew"] = c.h.now() - email.utils.parsedate_to_datetime(date).timestamp()
        except (TypeError, ValueError):
            pass
    host = re.sub(r"^https://([^/]+).*$", r"\1", url)
    if res is None:
        return Result("rpc.upstream", "Chain RPC reachable", WARN,
                      "could not reach %s from this server (%s)" % (host, err.replace("no answer: ", "")),
                      "Check outbound internet access (`curl -I https://%s`). The node itself "
                      "also needs your Conduit key for the WebSocket link; see "
                      "docs/TROUBLESHOOTING.md item 4." % host)
    return Result("rpc.upstream", "Chain RPC reachable", PASS, "%s answered" % host)


def check_sync(c):
    res, err, _ = rpc(c.h, "http://127.0.0.1:%d" % c.port("rpc", 9151), "gen_syncing")
    if not isinstance(res, dict) or "blocksBehind" not in res:
        return Result("node.sync", "Sync status", SKIP if res is None else WARN,
                      "the node did not answer gen_syncing",
                      "" if res is None else "Run `./bin/genlayernode doctor` for a deeper check.")
    behind = int(res["blocksBehind"])
    detail = "%d blocks behind the chain tip" % behind
    if behind >= 100:
        return Result("node.sync", "Sync status", FAIL, detail,
                      "The node is far behind. If it just started, let it catch up and watch the "
                      "number fall. If it is not falling, check the chain RPC link and your "
                      "Conduit key (docs/TROUBLESHOOTING.md item 4), then restart the node.")
    if behind >= 5:
        return Result("node.sync", "Sync status", WARN, detail,
                      "Run this again in a few minutes. It should drop to 0. If it grows, the "
                      "node is falling behind: check CPU load and the chain RPC link.")
    return Result("node.sync", "Sync status", PASS, detail)


def check_health(c):
    port = c.port("ops", 9153)
    st, _, _ = c.h.http("http://127.0.0.1:%d/health" % port)
    if st == 200:
        return Result("ops.health", "Health endpoint", PASS, "/health on port %d returned 200" % port)
    if st is None:
        return Result("ops.health", "Health endpoint", FAIL,
                      "no answer from /health on port %d" % port,
                      "The ops server is not up. Check that `node.ops.endpoints.health` is true "
                      "in config.yaml and that the node is running.")
    return Result("ops.health", "Health endpoint", FAIL, "/health returned HTTP %s" % st,
                  "The node says it is not healthy. Read its recent log: `journalctl -u "
                  "genlayer-node -n 50 --no-pager`.")


def check_metrics(c):
    port = c.port("ops", 9153)
    st, text = c.metrics()
    if st != 200:
        return Result("ops.metrics", "Metrics endpoint", FAIL,
                      "no metrics from port %d (%s)" % (port, st if st else "no answer"),
                      "Set `node.ops.endpoints.metrics: true` in config.yaml and restart the "
                      "node. Test with `curl -s localhost:%d/metrics | head`." % port)
    n = len(set(re.findall(r"^(genlayer_node_[a-z0-9_]+)", text, re.M)))
    if n == 0:
        return Result("ops.metrics", "Metrics endpoint", WARN,
                      "/metrics answered but has no genlayer_node_ series yet",
                      "Give the node a minute after start. If it stays empty, check the "
                      "`metrics.collectors` block in config.yaml.")
    return Result("ops.metrics", "Metrics endpoint", PASS,
                  "%d different genlayer_node_ metrics on port %d" % (n, port))


def check_webdriver(c):
    if c.docker_ok()[0] != 0:
        return Result("webdriver.health", "Webdriver container", SKIP, "Docker is not available")
    w = c.container(WEBDRIVER)
    up = "`cd %s && docker compose up -d`" % c.a.install_dir
    if not w:
        return Result("webdriver.health", "Webdriver container", FAIL,
                      "the %s container does not exist" % WEBDRIVER,
                      "Start it: %s. Without it, contracts that read the web fail with "
                      "WEBDRIVER_UNAVAILABLE." % up)
    if w["status"] != "running":
        return Result("webdriver.health", "Webdriver container", FAIL,
                      "container is %s" % w["status"], "Start it: `docker start %s`." % WEBDRIVER)
    if w["health"] == "unhealthy":
        return Result("webdriver.health", "Webdriver container", FAIL,
                      "container is running but unhealthy (the browser inside has hung)",
                      "Restart it: `docker restart %s`. Docker does not restart an unhealthy "
                      "container by itself; the kit's webdriver-watchdog.sh does." % WEBDRIVER)
    ls = c.listeners() or {}
    if 4444 in ls and not all(is_loopback(a) for a in ls[4444]):
        return Result("webdriver.health", "Webdriver container", WARN,
                      "healthy, but port 4444 is published on all addresses",
                      "Docker-published ports skip ufw. In docker-compose.yaml publish it as "
                      "`127.0.0.1:4444:4444`, then %s." % up)
    return Result("webdriver.health", "Webdriver container", PASS,
                  "running, health: %s" % w["health"])


def check_watchdog(c):
    if c.h.stat("/etc/cron.d/gl-webdriver-watchdog"):
        return Result("webdriver.watchdog", "Webdriver watchdog", PASS, "cron job is installed")
    return Result("webdriver.watchdog", "Webdriver watchdog", WARN,
                  "no watchdog cron job found",
                  "Install the kit's watchdog so a hung webdriver is restarted for you: copy "
                  "scripts/webdriver-watchdog.sh to /root/ and add "
                  "`*/5 * * * * root /root/webdriver-watchdog.sh` to "
                  "/etc/cron.d/gl-webdriver-watchdog.")


def check_envfile(c):
    st = c.h.stat(c.a.env_file)
    if st is None:
        return Result("secrets.file", "Secrets file", FAIL, "%s does not exist" % c.a.env_file,
                      "Create it with the kit's helpers: `bash /root/setkey.sh`, `bash "
                      "/root/setllm.sh`, `bash /root/setnodepass.sh`.")
    mode, size = st
    if mode & 0o077:
        return Result("secrets.file", "Secrets file", FAIL,
                      "other users on this server can read it (mode %o)" % mode,
                      "Lock it down: `chmod 600 %s`." % c.a.env_file)
    if size == 0:
        return Result("secrets.file", "Secrets file", FAIL, "the file is empty",
                      "Run `bash /root/setkey.sh`, `bash /root/setllm.sh` and `bash "
                      "/root/setnodepass.sh`.")
    return Result("secrets.file", "Secrets file", PASS, "present, owner-only (mode %o)" % mode)


def check_llm(c):
    n = c.env_count(LLM_KEY_NAMES)
    live = ("For a live test of the key, run the node's own check: `cd %s/current && set -a && "
            ". %s && set +a && ./bin/genlayernode doctor`." % (c.a.install_dir, c.a.env_file))
    if n is None:
        return Result("llm.provider", "LLM provider configured", SKIP,
                      "not checked (no env file, or --no-env-scan)", live)
    if n == 0:
        return Result("llm.provider", "LLM provider configured", FAIL,
                      "no LLM provider key name is set in the env file",
                      "Add one with `bash /root/setllm.sh` (it hides what you type), then "
                      "restart the node. " + live)
    return Result("llm.provider", "LLM provider configured", PASS,
                  "%d provider key name(s) set; the value was not read" % n)


def check_node_secrets(c):
    need = []
    for name, helper in ((RPC_KEY_NAME, "setkey.sh"), (PASSWORD_NAME, "setnodepass.sh")):
        n = c.env_count((name,))
        if n is None:
            return Result("secrets.names", "RPC key and node password set", SKIP,
                          "not checked (no env file, or --no-env-scan)")
        if n == 0:
            need.append("`bash /root/%s`" % helper)
    if need:
        return Result("secrets.names", "RPC key and node password set", FAIL,
                      "%d required setting(s) missing from the env file" % len(need),
                      "Run " + " and ".join(need) + ", then restart the node.")
    return Result("secrets.names", "RPC key and node password set", PASS,
                  "both names present; the values were not read")


def check_alerts(c):
    cron = c.h.stat("/etc/cron.d/gl-monitor")
    topic = c.h.stat("/root/.ntfy_topic")
    if cron and topic and topic[1] > 0:
        return Result("mon.alerts", "Phone alerts", PASS, "monitor cron job and ntfy topic are set")
    if not cron:
        return Result("mon.alerts", "Phone alerts", WARN, "the kit's monitor cron job is not installed",
                      "Copy scripts/gl-monitor.sh to /root/ and add `*/5 * * * * root "
                      "/root/gl-monitor.sh` to /etc/cron.d/gl-monitor.")
    return Result("mon.alerts", "Phone alerts", WARN, "no ntfy topic set, so no alerts are sent",
                  "Install the ntfy app, subscribe to a long random topic name, then run "
                  "`echo your-topic-name > /root/.ntfy_topic`.")


def check_alloy(c):
    if c.docker_ok()[0] != 0:
        return Result("mon.alloy", "Alloy monitoring container", SKIP, "Docker is not available")
    a = c.container(ALLOY)
    if not a:
        return Result("mon.alloy", "Alloy monitoring container", WARN,
                      "not installed, so no metrics or logs are pushed to a central Grafana",
                      "Optional. To set it up, follow docs.genlayer.com/validators/monitoring, "
                      "then start it with `docker compose --profile monitoring up -d`.")
    if a["status"] != "running" or a["health"] == "unhealthy":
        return Result("mon.alloy", "Alloy monitoring container", FAIL,
                      "container is %s, health: %s" % (a["status"], a["health"]),
                      "Read why: `docker logs --tail 50 %s`. It stops itself when any CENTRAL_ "
                      "setting in its .env is empty." % ALLOY)
    return Result("mon.alloy", "Alloy monitoring container", PASS,
                  "running, health: %s" % a["health"])


def check_metrics_path(c):
    """The incident this check exists for: ufw on, Alloy in Docker, metrics on the host."""
    title = "Metrics reach the monitoring container"
    port = c.port("ops", 9153)
    alloy = c.container(ALLOY) if c.docker_ok()[0] == 0 else None
    fw = c.ufw()
    ls = c.listeners() or {}
    if alloy and port in ls and all(is_loopback(a) for a in ls[port]):
        return Result("mon.metrics_path", title, FAIL,
                      "port %d listens on localhost only, so a container cannot reach it" % port,
                      "Let the ops server listen on all addresses (the default), keep ufw on, "
                      "and allow only Docker in: `ufw allow from %s to any port %d proto tcp`."
                      % (DOCKER_RANGE, port))
    if fw["state"] == "absent":
        return Result("mon.metrics_path", title, PASS, "ufw is not installed, nothing blocks it")
    if fw["state"] == "unknown":
        return Result("mon.metrics_path", title, SKIP,
                      "could not read ufw rules (run with sudo)")
    if fw["state"] != "active":
        return Result("mon.metrics_path", title, PASS, "ufw is not active, nothing blocks it")
    ips = (alloy or {}).get("ips") or ["172.17.0.2"]
    blocked = [ip for ip in ips if not ufw_allows(fw, port, ip)]
    if not blocked:
        return Result("mon.metrics_path", title, PASS,
                      "ufw lets Docker containers reach port %d" % port)
    fix = ("Allow Docker's private address range to reach that one port: `sudo ufw allow from "
           "%s to any port %d proto tcp`. This does not open the port to the internet. Then "
           "check the target shows UP at http://localhost:12345/targets, or run this again."
           % (DOCKER_RANGE, port))
    if not alloy:
        return Result("mon.metrics_path", title, WARN,
                      "ufw would block a monitoring container from port %d" % port,
                      "Not a problem until you turn on Alloy or another containerised scraper. "
                      "When you do: " + fix)
    errs = alloy_scrape_errors(c)
    extra = ("; Alloy's log shows %d failed scrapes in the last 15 minutes" % errs) if errs else ""
    return Result("mon.metrics_path", title, FAIL,
                  "ufw blocks the Alloy container from port %d, so logs arrive but metrics do "
                  "not%s" % (port, extra), fix)


def alloy_scrape_errors(c):
    rc, out = c.h.run(["docker", "logs", "--since", "15m", ALLOY])
    if rc != 0:
        return 0
    bad = ("context deadline exceeded", "connection refused", "i/o timeout", "no route to host")
    return sum(1 for ln in out.splitlines()
               if ("9153" in ln or "genlayer_node" in ln) and any(b in ln for b in bad))


def check_alloy_ui(c):
    title = "Alloy web page not public"
    if c.docker_ok()[0] != 0 or not c.container(ALLOY):
        return Result("mon.alloy_ui", title, SKIP, "Alloy is not installed")
    rc, out = c.h.run(["docker", "port", ALLOY])
    if rc != 0:
        return Result("mon.alloy_ui", title, SKIP, "could not list the container's ports")
    if re.search(r"->\s*(0\.0\.0\.0|\[?::\]?):12345", out):
        return Result("mon.alloy_ui", title, WARN,
                      "Alloy's page on port 12345 is published on all addresses",
                      "Ports published by Docker are not filtered by ufw. Unless your cloud "
                      "provider's firewall blocks 12345, change the mapping in "
                      "docker-compose.yaml to `127.0.0.1:12345:12345` and run `docker compose "
                      "--profile monitoring up -d`.")
    return Result("mon.alloy_ui", title, PASS, "port 12345 is not published to outside addresses")


CHECKS = [check_os, check_cpu, check_ram, check_swap, check_disk, check_load, check_python,
          check_docker, check_node, check_restarts, check_logs_fresh, check_version,
          check_ports, check_exposure, check_rpc, check_upstream, check_clock, check_sync,
          check_health, check_metrics, check_webdriver, check_watchdog, check_envfile,
          check_llm, check_node_secrets, check_alerts, check_alloy, check_metrics_path,
          check_alloy_ui]


def run_checks(host, args):
    ctx, out = Ctx(host, args), []
    for fn in CHECKS:
        try:
            out.append(fn(ctx))
        except Refused:
            raise
        except Exception as e:  # one broken check must not hide the others
            cid = fn.__name__.replace("check_", "")
            out.append(Result(cid, cid, SKIP, "check could not run (%s)" % type(e).__name__))
    return out


def summarise(results):
    s = {k: 0 for k in (PASS, WARN, FAIL, SKIP)}
    for r in results:
        s[r.status] += 1
    return s


def exit_code(results):
    s = summarise(results)
    return 2 if s[FAIL] else 1 if s[WARN] else 0


def render_json(results, host):
    return json.dumps({"tool": "glv-doctor", "version": VERSION,
                       "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(host.now())),
                       "ran_as_root": host.is_root(), "summary": summarise(results),
                       "exit_code": exit_code(results),
                       "checks": [r.as_dict() for r in results]}, indent=2)


def render_text(results, host, color=False):
    tint = {PASS: "32", WARN: "33", FAIL: "31", SKIP: "90"}
    lines = ["glv-doctor %s - read-only check of a GenLayer validator host" % VERSION]
    if not host.is_root():
        lines.append("Note: not running as root, so some checks are skipped. Use sudo.")
    lines.append("")
    for r in results:
        tag = "[%s]" % r.status.upper()
        if color:
            tag = "\033[%sm%s\033[0m" % (tint[r.status], tag)
        lines.append("%s %s: %s" % (tag, r.title, r.detail))
        if r.fix and r.status in (WARN, FAIL):
            lines.append("       Fix: " + r.fix)
    s = summarise(results)
    lines += ["", "Summary: %d pass, %d warn, %d fail, %d skipped" % (s[PASS], s[WARN], s[FAIL], s[SKIP]),
              "Nothing on this server was changed."]
    return "\n".join(lines)


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="glv-doctor", description=__doc__.split("\n\n")[0])
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--offline", action="store_true",
                   help="skip the two checks that contact the internet")
    p.add_argument("--latest", metavar="vX.Y.Z",
                   help="newest node release to compare against (skips the Docker Hub lookup)")
    p.add_argument("--install-dir", default="/opt/genlayer", help="default: /opt/genlayer")
    p.add_argument("--config", help="node config.yaml (default: <install-dir>/current/configs/node/config.yaml)")
    p.add_argument("--env-file", help="env file to check for key NAMES (default: <install-dir>/node.env)")
    p.add_argument("--no-env-scan", action="store_true",
                   help="do not let grep count key names in the env file")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--version", action="version", version="glv-doctor " + VERSION)
    a = p.parse_args(argv)
    a.config = a.config or os.path.join(a.install_dir, "current/configs/node/config.yaml")
    a.env_file = a.env_file or os.path.join(a.install_dir, "node.env")
    return a


def main(argv=None, host=None):
    args = parse_args(argv)
    host = host or Host()
    results = run_checks(host, args)
    if args.json:
        print(render_json(results, host))
    else:
        print(render_text(results, host, color=sys.stdout.isatty() and not args.no_color))
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
