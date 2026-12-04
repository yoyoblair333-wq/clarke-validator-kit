#!/usr/bin/env python3
"""glv-chaos: chaos experiments for ONE GenLayer validator that you operate yourself.

Each experiment is a YAML file with a steady-state hypothesis, one fault, an observation
window and an automatic rollback. The harness checks the hypothesis holds, injects the
fault, watches how the node and the kit's self-healing respond, removes the fault, and
writes a JSON report with time to detect, time to recover, failed consensus submissions
and the idleness-strike risk. Dry run is the default: nothing changes unless you name the
experiment AND pass --i-understand.

Safety rules the code enforces (see README, "Safety"):
  * faults come from a fixed library; YAML only picks one and sets checked parameters,
    it can never supply a command;
  * every command goes through one gate: an allow-list of programs and a deny-list of
    secret paths (node.env, keystores, passwords, the ntfy topic);
  * before any fault, a dead-man timer is armed with systemd-run: if this process dies,
    systemd runs the rollback script at the hard limit;
  * rollback runs in `finally`, on SIGINT/SIGTERM/SIGHUP, from the wrapper's trap, and
    from the dead-man timer; every rollback step is idempotent;
  * guards refuse to start near an epoch boundary, while the node is busy in a round,
    on a failover standby, or when the node is not healthy to begin with.
"""
import argparse
import datetime
import hashlib
import http.server
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
KIT_ROOT = os.path.dirname(os.path.dirname(HERE))

GLOBAL_MAX_HARD_LIMIT_S = 1800       # no experiment may run longer than 30 minutes
DEADMAN_GRACE_S = 60                 # dead-man timer fires this long after the hard limit
CLOCK_SKEW_CEILING_S = 300           # never skew the clock by more than 5 minutes
DISK_FREE_FLOOR_PCT = 5.0            # never fill the disk below 5% free
DISK_FREE_FLOOR_BYTES = 2 * 1024 ** 3  # ... or below 2 GiB free
NETEM_MAX_DELAY_MS = 2000
NETEM_MAX_LOSS_PCT = 30.0
CLARKE_STAKING = "0x711d111510Af2Bb35c3929b709677a1E9f8ffce2"  # genlayer-js testnetClarke (CLI 0.40.3)
CHAIN_ID_HEX = "0x107d"              # 4221
# Python's default "Python-urllib/3.x" User-Agent got HTTP 403 from the public chain RPC on a live
# Clarke server (3 Dec 2026). Send our own; the one retry uses "node", what the genlayer CLI's fetch sends.
USER_AGENT = "glv-chaos/%s" % VERSION
RETRY_USER_AGENT = "node"
CLI_NETWORK = "testnet-clarke"

# --------------------------------------------------------------------------- keccak / ABI
# Function selectors are computed, not copied, so a typo cannot select the wrong function.
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
       0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
       0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
       0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
       0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56],
        [27, 20, 39, 8, 14]]
_M64 = (1 << 64) - 1


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _M64 if n else x


def keccak256(data):
    rate = 136
    p = bytearray(data)
    p.append(1)
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for i in range(0, len(p), rate):
        blk = p[i:i + rate]
        for j in range(rate // 8):
            a[j % 5][j // 5] ^= int.from_bytes(blk[8 * j:8 * j + 8], "little")
        for rc in _RC:
            c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
            d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
            a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
            b = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    b[y][(2 * x + 3 * y) % 5] = _rol(a[x][y], _ROT[x][y])
            a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)]
                 for x in range(5)]
            a[0][0] ^= rc
    return b"".join(a[j % 5][j // 5].to_bytes(8, "little") for j in range(4))


def selector(sig):
    return "0x" + keccak256(sig.encode()).hex()[:8]


def abi_words(hexdata):
    h = (hexdata or "")[2:] if (hexdata or "").startswith("0x") else (hexdata or "")
    return [int(h[i:i + 64], 16) for i in range(0, len(h) - len(h) % 64, 64)]


def abi_address_array(hexdata):
    w = abi_words(hexdata)
    if len(w) < 2:
        return []
    start = w[0] // 32
    n = w[start]
    return ["0x%040x" % v for v in w[start + 1:start + 1 + n]]


# --------------------------------------------------------------------------- safety gate
class SafetyError(Exception):
    """A command or path was refused by the safety gate. Never caught silently."""


DENY = re.compile(r"(node\.env|keystore|/\.genlayer(/|$)|passw|\.ntfy_topic|\.ssh/|"
                  r"/etc/clarke-failover\.env|private[_-]?key|mnemonic)", re.I)
ALLOWED_PROGRAMS = {
    "docker", "systemctl", "systemd-run", "journalctl", "iptables", "ip6tables", "tc", "ip",
    "ss", "df", "fallocate", "rm", "cp", "sha256sum", "kill", "timedatectl", "date",
    "stress-ng", "nproc", "genlayer", sys.executable, "/usr/bin/python3", "python3", "true",
}
SHELL_META = re.compile(r"[;&|`$<>\n\\]")


def _check_argv_base(argv, state_dir, install_dir):
    if not argv or not isinstance(argv, (list, tuple)):
        raise SafetyError("empty command")
    prog = argv[0]
    if prog not in ALLOWED_PROGRAMS:
        raise SafetyError("program not on the allow-list: %s" % prog)
    for a in argv:
        if not isinstance(a, str):
            raise SafetyError("non-string argument")
        if DENY.search(a):
            raise SafetyError("command touches a secret path or name: refused")
    if prog in ("python3", "/usr/bin/python3", sys.executable):
        if len(argv) < 2 or os.path.realpath(argv[1]) not in (
                os.path.realpath(os.path.join(HERE, "glv_chaos.py")),
                os.path.realpath(os.path.join(KIT_ROOT, "tools", "glv-doctor", "glv_doctor.py"))):
            raise SafetyError("python3 may only run this tool or glv-doctor")
    if prog in ("rm", "fallocate"):
        targets = [a for a in argv[1:] if not a.startswith("-") and not a.isdigit()]
        for t in targets:
            if not (_under(t, state_dir) or re.search(r"/glv-chaos-fill-[A-Za-z0-9T._-]+\.bin$", t)):
                raise SafetyError("%s may only touch files the harness created: %s" % (prog, t))
    if prog == "cp":
        if len(argv) < 3 or not _under(argv[-2], state_dir):
            raise SafetyError("cp may only restore a backup from the state directory")
    if prog == "docker":
        if len(argv) < 2 or argv[1] not in ("inspect", "stop", "start", "pause", "unpause", "compose"):
            raise SafetyError("docker %s is never used by this tool" % (argv[1] if len(argv) > 1 else ""))
        if argv[1] == "compose" and (len(argv) != 6 or argv[2] != "-f" or argv[4:] != ["up", "-d"]):
            raise SafetyError("docker compose is limited to `-f <kit compose file> up -d`")
    if prog in ("iptables", "ip6tables"):
        if len(argv) < 2 or argv[1] not in ("-S", "-I", "-D"):
            raise SafetyError("%s is limited to -S, -I and -D" % prog)
        if argv[1] in ("-I", "-D") and not any(a.startswith("glv-chaos:") for a in argv):
            raise SafetyError("%s may only add or delete rules tagged glv-chaos:<run>" % prog)
    if prog == "tc" and argv[1:3] not in (["qdisc", "show"], ["qdisc", "add"], ["qdisc", "del"], ["filter", "add"]):
        raise SafetyError("tc is limited to qdisc show/add/del and filter add")
    if prog == "genlayer":
        if len(argv) not in (5, 7) or argv[1] != "staking" or argv[2] not in ("epoch-info", "active-validators") \
                or argv[3] != "--network" or not NAME_RE.match(argv[4]) or \
                (len(argv) == 7 and (argv[5] != "--staking-address" or not re.match(r"^0x[0-9a-fA-F]{40}$", argv[6]))):
            raise SafetyError("genlayer CLI is limited to read-only `staking epoch-info|active-validators --network X`")
    if prog == "kill":
        pid = argv[-1]
        if not pid.isdigit() or int(pid) <= 1:
            raise SafetyError("refusing to signal pid %s" % pid)
    return True


def _under(path, root):
    rp, rr = os.path.realpath(path), os.path.realpath(root)
    return rp == rr or rp.startswith(rr.rstrip("/") + "/")


def check_path_read(path):
    if DENY.search(path):
        raise SafetyError("refusing to read a secret path")


# --------------------------------------------------------------------------- host layer
class Host:
    """Everything that touches the machine goes through here. Tests swap in a fake."""

    def __init__(self, state_dir="/var/lib/glv-chaos", install_dir="/opt/genlayer"):
        self.state_dir = state_dir
        self.install_dir = install_dir
        self.log = []          # every command issued, in order: [(argv, rc)]

    # commands ---------------------------------------------------------------
    def run(self, argv, timeout=30, input_text=None):
        check_argv(argv, self.state_dir, self.install_dir)
        rc, out, err = self._exec(list(argv), timeout, input_text)
        self.log.append((list(argv), rc))
        return rc, out, err

    def _exec(self, argv, timeout, input_text):
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                               input=input_text, env=_clean_env())
            return p.returncode, p.stdout, p.stderr
        except FileNotFoundError:
            return 127, "", "%s: not found" % argv[0]
        except subprocess.TimeoutExpired:
            return 124, "", "timed out after %ss" % timeout

    def which(self, prog):
        for d in os.environ.get("PATH", "/usr/sbin:/usr/bin:/sbin:/bin").split(":"):
            if os.access(os.path.join(d, prog), os.X_OK):
                return True
        return False

    # files ------------------------------------------------------------------
    def exists(self, path):
        return os.path.exists(path)

    def read_text(self, path):
        check_path_read(path)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def read_bytes(self, path):
        check_path_read(path)
        with open(path, "rb") as fh:
            return fh.read()

    def write_text(self, path, text, mode=0o600):
        check_path_read(path)
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, mode=0o700, exist_ok=True)
        tmp = path + ".tmp-glv-chaos"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)

    def remove(self, path):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass

    def makedirs(self, path):
        os.makedirs(path, mode=0o700, exist_ok=True)

    def listdir(self, path):
        try:
            return sorted(os.listdir(path))
        except OSError:
            return []

    # network ----------------------------------------------------------------
    def http(self, url, body=None, timeout=4, method=None, headers=None, source_ip=None):
        """(status or None, text, headers dict)."""
        data = json.dumps(body).encode() if body is not None else None
        hdr = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if body is not None:
            hdr["Content-Type"] = "application/json"
        hdr.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdr, method=method)
        try:
            if source_ip:
                return _http_from(url, source_ip, timeout)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(2_000_000).decode("utf-8", "replace"), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, (e.read(20000) or b"").decode("utf-8", "replace"), dict(e.headers or {})
        except Exception as e:  # noqa: BLE001 (every failure is an observation)
            return None, str(e)[:200], {}

    def resolve(self, hostname):
        try:
            infos = socket.getaddrinfo(hostname, 443, proto=socket.IPPROTO_TCP)
        except OSError:
            return []
        return sorted({i[4][0] for i in infos})

    def tcp_open(self, hostname, port, timeout=3):
        try:
            with socket.create_connection((hostname, port), timeout=timeout):
                return True
        except OSError:
            return False

    # time -------------------------------------------------------------------
    def wall(self):
        return time.time()

    def mono(self):
        return time.monotonic()

    def boottime(self):
        return time.clock_gettime(time.CLOCK_BOOTTIME)

    def sleep(self, s):
        time.sleep(max(0.0, s))

    def euid(self):
        return os.geteuid()

    def env(self, name):
        return os.environ.get(name, "")


def _clean_env():
    keep = ("PATH", "LANG", "LC_ALL", "HOME", "TERM")
    env = {k: v for k, v in os.environ.items() if k in keep or k.startswith("GLV_CHAOS_")}
    env.setdefault("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    env["SYSTEMD_PAGER"] = ""
    return env


def _http_from(url, source_ip, timeout):
    """GET from a chosen source address: the way a Docker-bridge client reaches the host."""
    u = urllib.parse.urlparse(url)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.bind((source_ip, 0))
        s.connect((u.hostname, u.port or 80))
        s.sendall(("GET %s HTTP/1.0\r\nHost: %s\r\n\r\n" % (u.path or "/", u.hostname)).encode())
        buf = b""
        while len(buf) < 300000:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        m = re.match(rb"HTTP/\d\.\d (\d{3})", head)
        return (int(m.group(1)) if m else None), rest.decode("utf-8", "replace"), {}
    except OSError as e:
        return None, str(e)[:200], {}
    finally:
        s.close()


# --------------------------------------------------------------------------- settings
class Settings:
    def __init__(self, a):
        self.install_dir = a.install_dir
        self.config = a.config or os.path.join(a.install_dir, "current", "configs", "node", "config.yaml")
        self.llm_config = a.llm_config or os.path.join(
            a.install_dir, "current", "opt", "genvm", "current", "config", "genvm-module-llm.yaml")
        self.state_dir = a.state_dir
        self.unit = a.unit
        self.webdriver = a.webdriver
        self.alloy = a.alloy
        self.ops_url = a.ops_url
        self.rpc_url = a.rpc_url
        self.prom_url = a.prom_url
        self.chain_rpc = a.chain_rpc            # None: from config.yaml
        self.staking = a.staking_address
        self.validator_file = a.validator_file
        self.monitor_state = a.monitor_state
        self.compose_file = os.path.join(a.install_dir, "docker-compose.yaml")
        self.epoch_margin_before_s = a.epoch_margin_before
        self.epoch_margin_after_s = a.epoch_margin_after
        self.failover_threshold_min = a.failover_threshold
        self.activity_sample_s = a.activity_sample
        self.doctor = os.path.join(KIT_ROOT, "tools", "glv-doctor", "glv_doctor.py")


def node_config(host, st):
    """The few non-secret facts the harness needs from config.yaml."""
    txt = host.read_text(st.config) or ""
    out = {"rpc_urls": [], "permits": 32}
    for key in ("genlayerchainrpcurl", "genlayerchainwebsocketurl"):
        m = re.search(r"^\s*%s:\s*['\"]?([^'\"\s]+)" % key, txt, re.M)
        if m:
            out["rpc_urls"].append(m.group(1))
    m = re.search(r"^genvm:\s*\n(?:[ \t]+.*\n)*?[ \t]+permits:\s*(\d+)", txt, re.M)
    if m:
        out["permits"] = int(m.group(1))
    return out


def url_host(u):
    try:
        return (urllib.parse.urlparse(u).hostname or "").lower()
    except ValueError:
        return ""


# --------------------------------------------------------------------------- metrics
def parse_prom(text):
    """{name: [(labels dict, value)]} from Prometheus text format."""
    out = {}
    for ln in (text or "").splitlines():
        if not ln or ln.startswith("#"):
            continue
        m = re.match(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{([^}]*)\})?\s+([0-9.eE+\-]+|NaN|\+Inf|-Inf)", ln)
        if not m:
            continue
        labels = dict(re.findall(r'(\w+)="((?:[^"\\]|\\.)*)"', m.group(3) or ""))
        try:
            v = float(m.group(4))
        except ValueError:
            continue
        out.setdefault(m.group(1), []).append((labels, v))
    return out


def msum(metrics, name, where=None):
    rows = metrics.get(name)
    if rows is None:
        return None
    return sum(v for lb, v in rows if where is None or where(lb))


def executions(m):
    """GenVM execution counter; the Foundation's repo uses both names."""
    if not m:
        return None
    vals = [msum(m, n) for n in ("genlayer_node_genvm_executions_total", "genlayer_node_genvm_executions")]
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


SUCCESS_OUTCOMES = {"success", "ok", "succeeded", "accepted"}


# --------------------------------------------------------------------------- probes
class Probe:
    def __init__(self, name, value, ok, detail=""):
        self.name, self.value, self.ok, self.detail = name, value, ok, detail

    def as_dict(self):
        return {"value": self.value, "ok": self.ok, "detail": self.detail}


def rpc_call(host, url, method, params=None, timeout=4, headers=None):
    st, text, hdr = host.http(url, {"jsonrpc": "2.0", "method": method, "params": params or [], "id": 1},
                              timeout=timeout, headers=headers)
    if st != 200:
        return None, ("no answer" if st is None else "HTTP %s" % st), hdr
    try:
        doc = json.loads(text)
    except ValueError:
        return None, "not JSON", hdr
    if not isinstance(doc, dict) or "result" not in doc:
        return None, "RPC error", hdr
    return doc["result"], None, hdr


def probe_node_active(ctx, spec):
    rc, out, _ = ctx.host.run(["systemctl", "is-active", ctx.st.unit], timeout=10)
    v = (out or "").strip() or "unknown"
    return Probe("node_active", v, v == "active")


def probe_node_log_age(ctx, spec):
    rc, out, _ = ctx.host.run(["journalctl", "-u", ctx.st.unit, "-n", "1", "-o", "short-unix",
                               "--no-pager", "-q"], timeout=15)
    m = re.match(r"\s*(\d+(?:\.\d+)?)", (out or "").strip().splitlines()[-1] if (out or "").strip() else "")
    if not m:
        return Probe("node_log_age_s", None, False, "no journal line")
    age = max(0.0, ctx.host.wall() - float(m.group(1)))
    return Probe("node_log_age_s", round(age, 1), age <= spec.get("max", 300))


def probe_health(ctx, spec):
    st, _, _ = ctx.host.http(ctx.st.ops_url.rstrip("/") + "/health", timeout=3)
    return Probe("health_http", st, st == 200)


def probe_chain_id(ctx, spec):
    res, err, _ = rpc_call(ctx.host, ctx.st.rpc_url, "eth_chainId", timeout=3)
    return Probe("rpc_chain_id", res, res == CHAIN_ID_HEX, err or "")


def probe_blocks_behind(ctx, spec):
    res, err, _ = rpc_call(ctx.host, ctx.st.rpc_url, "gen_syncing", timeout=4)
    if isinstance(res, dict) and "blocksBehind" in res:
        try:
            b = int(res["blocksBehind"])
        except (TypeError, ValueError):
            return Probe("blocks_behind", None, False, "unreadable blocksBehind")
        return Probe("blocks_behind", b, b <= spec.get("max", 5))
    return Probe("blocks_behind", None, False, err or "gen_syncing gave no blocksBehind")


WD_FMT = ("{{.State.Status}}|{{.State.Paused}}|{{if .State.Health}}{{.State.Health.Status}}"
          "{{else}}none{{end}}|{{.RestartCount}}|{{.State.StartedAt}}|{{.State.Pid}}")


def webdriver_state(ctx):
    rc, out, _ = ctx.host.run(["docker", "inspect", "-f", WD_FMT, ctx.st.webdriver], timeout=10)
    if rc != 0:
        return {"status": "missing"}
    p = (out or "").strip().split("|")
    if len(p) < 6:
        return {"status": "unknown"}
    return {"status": p[0], "paused": p[1] == "true", "health": p[2],
            "restarts": int(p[3]) if p[3].isdigit() else None, "started": p[4],
            "pid": int(p[5]) if p[5].isdigit() else 0}


def probe_webdriver(ctx, spec):
    s = webdriver_state(ctx)
    if s["status"] in ("missing", "unknown"):
        return Probe("webdriver", s["status"], False)
    label = "paused" if s["paused"] else s["status"]
    if s["status"] == "running" and not s["paused"]:
        label = s["health"] if s["health"] != "none" else "running"
    ok = label in ("healthy", "running")
    return Probe("webdriver", label, ok)


def disk_stats(ctx, path):
    rc, out, _ = ctx.host.run(["df", "-B1", "--output=size,avail,target", path], timeout=10)
    lines = [ln.split() for ln in (out or "").strip().splitlines()[1:] if ln.strip()]
    if rc != 0 or not lines or len(lines[0]) < 3:
        return None
    size, avail, target = int(lines[0][0]), int(lines[0][1]), lines[0][2]
    return {"size": size, "avail": avail, "target": target}


def probe_disk(ctx, spec):
    d = disk_stats(ctx, ctx.st.install_dir)
    if not d:
        return Probe("disk_free_pct", None, False, "df failed")
    pct = round(100.0 * d["avail"] / d["size"], 2) if d["size"] else 0.0
    return Probe("disk_free_pct", pct, pct >= spec.get("min", 10))


def probe_clock(ctx, spec):
    url = ctx.chain_rpc()
    if not url:
        return Probe("clock_offset_s", None, False, "no chain RPC URL")
    t0 = ctx.host.wall()
    st, _, hdr = ctx.host.http(url, {"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
                               timeout=5)
    date = {k.lower(): v for k, v in (hdr or {}).items()}.get("date")
    if not date:
        return Probe("clock_offset_s", None, False, "no Date header")
    try:
        remote = datetime.datetime.strptime(date, "%a, %d %b %Y %H:%M:%S GMT").replace(
            tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return Probe("clock_offset_s", None, False, "unreadable Date header")
    off = round((t0 + ctx.host.wall()) / 2 - remote, 1)
    return Probe("clock_offset_s", off, abs(off) <= spec.get("max", 5))


def docker_bridge_ip(ctx):
    rc, out, _ = ctx.host.run(["ip", "-o", "-4", "addr", "show", "docker0"], timeout=5)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", out or "")
    return m.group(1) if m else None


def probe_metrics_bridge(ctx, spec):
    """Fetch /metrics FROM the Docker bridge address, as a monitoring container would."""
    ip = docker_bridge_ip(ctx)
    if not ip:
        return Probe("metrics_via_bridge", None, False, "no docker0 address")
    port = urllib.parse.urlparse(ctx.st.ops_url).port or 9153
    st, text, _ = ctx.host.http("http://%s:%d/metrics" % (ip, port), timeout=3, source_ip=ip)
    ok = st == 200 and "genlayer_" in (text or "")
    return Probe("metrics_via_bridge", st, ok)


def probe_metrics_local(ctx, spec):
    st, text, _ = ctx.host.http(ctx.st.ops_url.rstrip("/") + "/metrics", timeout=3)
    return Probe("metrics_local", st, st == 200)


def probe_rpc_latency(ctx, spec):
    url = ctx.chain_rpc()
    t0 = ctx.host.mono()
    st, _, _ = ctx.host.http(url, {"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
                             timeout=10)
    ms = round((ctx.host.mono() - t0) * 1000)
    return Probe("chain_rpc_ms", ms if st == 200 else None, st == 200 and ms <= spec.get("max", 2000))


def probe_provider_reachable(ctx, spec):
    h = ctx.fault_data.get("provider_host")
    if not h:
        return Probe("provider_reachable", None, True, "no provider in this experiment")
    up = ctx.host.tcp_open(h, 443, timeout=3)
    return Probe("provider_reachable", up, True, "TCP 443 to the LLM provider")


PROBES = {
    "node_active": probe_node_active,
    "node_log_age_s": probe_node_log_age,
    "health_http": probe_health,
    "rpc_chain_id": probe_chain_id,
    "blocks_behind": probe_blocks_behind,
    "webdriver": probe_webdriver,
    "disk_free_pct": probe_disk,
    "clock_offset_s": probe_clock,
    "metrics_via_bridge": probe_metrics_bridge,
    "metrics_local": probe_metrics_local,
    "chain_rpc_ms": probe_rpc_latency,
    "provider_reachable": probe_provider_reachable,
}


# --------------------------------------------------------------------------- detectors
# A detector answers "has the kit (watchdog, systemd, Docker, phone alert, Prometheus,
# glv-doctor) noticed yet?". Time to detect is the first detector that fires.
def det_watchdog(ctx):
    rc, out, _ = ctx.host.run(["journalctl", "-t", "gl-watchdog", "--since", "@%d" % int(ctx.inject_wall),
                               "-o", "cat", "--no-pager", "-q"], timeout=15)
    return rc == 0 and "restarting" in (out or "")


def det_docker_restart(ctx):
    s = webdriver_state(ctx)
    b = ctx.baseline_wd or {}
    if s.get("status") != "running" or s.get("paused"):
        return False
    return s.get("restarts") != b.get("restarts") or s.get("started") != b.get("started")


def det_systemd_restart(ctx):
    rc, out, _ = ctx.host.run(["systemctl", "show", ctx.st.unit, "-p", "NRestarts", "--value"], timeout=10)
    v = (out or "").strip()
    return v.isdigit() and ctx.baseline_nrestarts is not None and int(v) > ctx.baseline_nrestarts


def det_gl_monitor(ctx):
    txt = ctx.host.read_text(ctx.st.monitor_state) or ""
    m = re.search(r"^node=(\S+)", txt, re.M)
    return bool(m) and m.group(1) != "up"


def det_prom_alert(name):
    def f(ctx):
        st, text, _ = ctx.host.http(ctx.st.prom_url.rstrip("/") + "/api/v1/alerts", timeout=3)
        if st != 200:
            return False
        try:
            alerts = json.loads(text)["data"]["alerts"]
        except (ValueError, KeyError, TypeError):
            return False
        return any(a.get("labels", {}).get("alertname") == name and a.get("state") == "firing"
                   for a in alerts)
    return f


def det_doctor(check_id):
    def f(ctx):
        now = ctx.host.mono()
        cache = ctx.doctor_cache
        if cache.get("t") is None or now - cache["t"] >= 60:
            rc, out, _ = ctx.host.run([sys.executable if os.path.isabs(sys.executable) else "python3",
                                       ctx.st.doctor, "--json", "--offline", "--no-env-scan"], timeout=90)
            try:
                cache["checks"] = {c["id"]: c["status"] for c in json.loads(out)["checks"]}
            except (ValueError, KeyError, TypeError):
                cache["checks"] = {}
            cache["t"] = now
        return cache.get("checks", {}).get(check_id) in ("fail", "warn")
    return f


def make_detector(spec):
    """'watchdog' | 'docker_restart' | 'systemd_restart' | 'gl_monitor' |
    {'prometheus_alert': NAME} | {'doctor': CHECK_ID}"""
    if isinstance(spec, str):
        fn = {"watchdog": det_watchdog, "docker_restart": det_docker_restart,
              "systemd_restart": det_systemd_restart, "gl_monitor": det_gl_monitor}.get(spec)
        if not fn:
            raise ValueError("unknown detector %r" % spec)
        return spec, fn
    if isinstance(spec, dict) and len(spec) == 1:
        (k, v), = spec.items()
        if not isinstance(v, str) or not re.match(r"^[A-Za-z0-9_.\-]{1,80}$", v):
            raise ValueError("bad detector argument %r" % v)
        if k == "prometheus_alert":
            return "prometheus_alert:" + v, det_prom_alert(v)
        if k == "doctor":
            return "doctor:" + v, det_doctor(v)
    raise ValueError("unknown detector %r" % (spec,))


def check_systemd_run(argv, state_dir):
    """systemd-run may only start glv-chaos-* units, running the dead-man script or an allowed command."""
    if "--" not in argv:
        raise SafetyError("systemd-run needs an explicit -- before the command")
    opts, inner = argv[1:argv.index("--")], argv[argv.index("--") + 1:]
    if not any(o.startswith("--unit=glv-chaos-") for o in opts):
        raise SafetyError("systemd-run units must be named glv-chaos-*")
    if inner and inner[0] == "/bin/bash":
        if len(inner) != 2 or not _under(inner[1], state_dir) or not inner[1].endswith("/rollback.sh"):
            raise SafetyError("bash may only run a dead-man rollback script")
        return True
    if inner and inner[0] == "stress-ng":
        return True
    check_argv(inner, state_dir, "")
    return True


def check_argv(argv, state_dir, install_dir):
    """The one gate every command passes through."""
    _check_argv_base(argv, state_dir, install_dir)
    if argv[0] == "systemd-run":
        check_systemd_run(argv, state_dir)
    if argv[0] == "systemctl" and len(argv) > 2 and argv[1] in ("stop", "start", "restart", "kill", "mask",
                                                                 "unmask", "enable", "disable"):
        for u in argv[2:]:
            if not (u.startswith("glv-chaos-") or u in ("genlayer-node", "genlayer-node.service")):
                raise SafetyError("systemctl %s is limited to the node and glv-chaos-* units" % argv[1])
        if argv[1] in ("kill", "mask", "unmask", "enable", "disable"):
            raise SafetyError("systemctl %s is never used by this tool" % argv[1])
    return True


# --------------------------------------------------------------------------- steps
class Step:
    """One inject or rollback action. Rollback steps can run from Python or from the
    dead-man shell script, and every one of them is safe to repeat."""

    def __init__(self, kind, desc, argv=None, ignore_rc=False, repeat=False, data=None):
        self.kind, self.desc, self.argv = kind, desc, list(argv) if argv else None
        self.ignore_rc, self.repeat, self.data = ignore_rc, repeat, data or {}

    def as_dict(self):
        return {"kind": self.kind, "desc": self.desc, "argv": self.argv, "ignore_rc": self.ignore_rc,
                "repeat": self.repeat, "data": self.data}

    @classmethod
    def from_dict(cls, d):
        return cls(d["kind"], d["desc"], d.get("argv"), d.get("ignore_rc", False), d.get("repeat", False),
                   d.get("data"))

    def display(self):
        if self.argv:
            return " ".join(shlex.quote(a) for a in self.argv)
        return "(%s) %s" % (self.kind, self.desc)


def cmd(desc, argv, **kw):
    return Step("cmd", desc, argv, **kw)


def exec_step(host, step):
    """Run one step. Returns (ok, detail)."""
    k = step.kind
    if k == "cmd":
        if step.repeat:
            n = 0
            for _ in range(20):
                rc, _, _ = host.run(step.argv)
                if rc != 0:
                    break
                n += 1
            return True, "removed %d" % n
        rc, out, err = host.run(step.argv, timeout=step.data.get("timeout", 60))
        return (rc == 0 or step.ignore_rc), ("rc=%d %s" % (rc, (err or out or "").strip()[:160])).strip()
    if k == "start_unless_masked":
        unit = step.data["unit"]
        rc, out, _ = host.run(["systemctl", "is-enabled", unit], timeout=10)
        if (out or "").strip() == "masked":
            return True, "unit is masked (failover fence?): NOT started"
        verb = step.data.get("verb", "start")
        rc, out, err = host.run(["systemctl", verb, unit], timeout=120)
        return rc == 0, "systemctl %s rc=%d" % (verb, rc)
    if k == "compose_up_if_missing":
        rc, _, _ = host.run(["docker", "inspect", "-f", "{{.Id}}", step.data["container"]], timeout=10)
        if rc == 0:
            return True, "container exists"
        rc, _, err = host.run(["docker", "compose", "-f", step.data["compose"], "up", "-d"], timeout=180)
        return rc == 0, "compose up rc=%d" % rc
    if k == "restore_clock":
        real = step.data["ref_real"] + (host.boottime() - step.data["ref_boot"])
        rc, _, _ = host.run(["date", "-u", "-s", "@%.3f" % real], timeout=10)
        ok = rc == 0
        if step.data.get("ntp") == "yes":
            rc2, _, _ = host.run(["timedatectl", "set-ntp", "true"], timeout=20)
            ok = ok and rc2 == 0
        return ok, "clock set from the boot-time reference; NTP %s" % (
            "re-enabled" if step.data.get("ntp") == "yes" else "left as it was")
    if k == "skew_clock":
        rc1, _, _ = host.run(["timedatectl", "set-ntp", "false"], timeout=20)
        rc2, _, _ = host.run(["date", "-u", "-s", "@%.3f" % (host.wall() + step.data["skew_s"])], timeout=10)
        return rc1 == 0 and rc2 == 0, "skewed by %+ds" % step.data["skew_s"]
    if k == "backup_file":
        data = host.read_bytes(step.data["src"])
        if hashlib.sha256(data).hexdigest() != step.data["sha256"]:
            return False, "file changed since the plan was made"
        host.write_text(step.data["dst"], data.decode("utf-8"), mode=0o600)
        return True, "backed up (sha256 %s…)" % step.data["sha256"][:12]
    if k == "write_file":
        host.write_text(step.data["dst"], step.data["content"], mode=step.data.get("mode", 0o644))
        return True, "written"
    if k == "restore_file":
        rc, _, _ = host.run(["cp", "-p", step.data["src"], step.data["dst"]], timeout=20)
        try:
            ok = hashlib.sha256(host.read_bytes(step.data["dst"])).hexdigest() == step.data["sha256"]
        except OSError:
            ok = False
        return rc == 0 and ok, "restored, sha256 %s" % ("matches" if ok else "DOES NOT MATCH")
    raise SafetyError("unknown step kind %s" % k)


def render_step(step):
    """The same step as shell, for the dead-man script."""
    q = shlex.quote
    k = step.kind
    if k == "cmd":
        line = " ".join(q(a) for a in step.argv)
        if step.repeat:
            return "for _ in $(seq 20); do %s >/dev/null 2>&1 || break; done" % line
        return "%s || echo 'step failed: %s'" % (line, step.desc.replace("'", ""))
    if k == "start_unless_masked":
        u = q(step.data["unit"])
        return ('if [ "$(systemctl is-enabled %s 2>/dev/null)" != masked ]; then systemctl %s %s '
                '|| echo "node %s failed"; else echo "node masked: not started"; fi'
                % (u, step.data.get("verb", "start"), u, step.data.get("verb", "start")))
    if k == "compose_up_if_missing":
        return ("docker inspect -f '{{.Id}}' %s >/dev/null 2>&1 || docker compose -f %s up -d"
                % (q(step.data["container"]), q(step.data["compose"])))
    if k == "restore_clock":
        s = ("now=$(awk -v r=%.3f -v u=%.3f '{printf \"%%.3f\", r + ($1 - u)}' /proc/uptime) "
             "&& date -u -s \"@$now\" >/dev/null" % (step.data["ref_real"], step.data["ref_boot"]))
        if step.data.get("ntp") == "yes":
            s += "\ntimedatectl set-ntp true || echo 'could not re-enable NTP'"
        return s
    if k == "restore_file":
        return ("cp -p %s %s && echo %s | sha256sum -c --quiet || echo 'restore check failed'"
                % (q(step.data["src"]), q(step.data["dst"]), q("%s  %s" % (step.data["sha256"], step.data["dst"]))))
    raise SafetyError("step kind %s cannot run from the dead-man script" % k)


def render_rollback_script(run_id, exp_name, steps, state_dir):
    q = shlex.quote
    d = os.path.join(state_dir, run_id)
    lines = [
        "#!/bin/bash",
        "# glv-chaos dead-man rollback: experiment %s, run %s" % (exp_name, run_id),
        "# Written before the fault was injected. systemd runs it at the hard limit if the harness",
        "# is gone. Every step is idempotent, so running it twice, or after the harness rolled back, is safe.",
        "set -u",
        "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "exec >>%s 2>&1" % q(os.path.join(d, "rollback.log")),
        'echo "$(date -u +%FT%TZ) rollback script start"',
    ]
    for s in steps:
        lines.append("# " + s.desc.replace("\n", " "))
        lines.append(render_step(s))
    lines += [
        "if [ \"$(cat %s 2>/dev/null)\" = %s ]; then rm -f %s; fi" % (
            q(os.path.join(state_dir, "ACTIVE")), q(run_id), q(os.path.join(state_dir, "ACTIVE"))),
        'echo "$(date -u +%FT%TZ) rollback script done"',
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- guards
class Guard:
    PASS, REFUSE, UNKNOWN, INFO = "pass", "refuse", "unknown", "info"

    def __init__(self, gid, status, detail, overridable=False):
        self.id, self.status, self.detail, self.overridable = gid, status, detail, overridable
        self.overridden = False

    def as_dict(self):
        return {"id": self.id, "status": self.status, "detail": self.detail,
                "overridable": self.overridable, "overridden": self.overridden}


# --------------------------------------------------------------------------- parameter checks
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,62}$")


def p_name(v):
    if not isinstance(v, str) or not NAME_RE.match(v):
        raise ValueError("must be a plain name (letters, digits, . _ -)")
    return v


def p_int(lo, hi):
    def f(v):
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError("must be a whole number from %d to %d" % (lo, hi))
        return v
    return f


def p_num(lo, hi):
    def f(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ValueError("must be a number from %s to %s" % (lo, hi))
        return v
    return f


def p_hostname(v):
    if not isinstance(v, str) or not re.match(r"^[A-Za-z0-9]([A-Za-z0-9\-.]{0,251})$", v) or ".." in v:
        raise ValueError("must be a DNS host name")
    return v.lower()


def p_hosts(v):
    if not isinstance(v, list) or not 1 <= len(v) <= 8:
        raise ValueError("must be a list of 1 to 8 host names")
    return [p_hostname(x) for x in v]


def p_private_cidr(v):
    m = re.match(r"^(10|172|192)\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})/(\d{1,2})$", str(v))
    if not m:
        raise ValueError("must be a private IPv4 range such as 172.16.0.0/12")
    a, b = int(m.group(1)), int(m.group(2))
    if not (a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)) or int(m.group(5)) < 8:
        raise ValueError("must be inside 10/8, 172.16/12 or 192.168/16")
    return v


def p_enum(*opts):
    def f(v):
        if v not in opts:
            raise ValueError("must be one of %s" % ", ".join(map(str, opts)))
        return v
    return f


# --------------------------------------------------------------------------- fault library
class Fault:
    type = ""
    title = ""
    one_shot = False        # the harness waits for self-healing instead of removing the fault on a schedule
    affects_node = False    # can stop the node process (matters with a failover standby watching)
    programs = []
    params = {}             # name: (checker, default)
    needs_flag = None

    def __init__(self, raw, ctx):
        self.ctx = ctx
        self.p = {}
        raw = dict(raw or {})
        for k in raw:
            if k not in self.params:
                raise ValueError("fault %s: unknown parameter %r" % (self.type, k))
        for k, (chk, default) in self.params.items():
            v = raw.get(k, default(ctx) if callable(default) else default)
            if v is None:
                raise ValueError("fault %s: parameter %r is required" % (self.type, k))
            try:
                self.p[k] = chk(v)
            except ValueError as e:
                raise ValueError("fault %s: %s %s" % (self.type, k, e))

    def preflight(self, ctx):
        out = []
        for prog in self.programs:
            if not ctx.host.which(prog):
                out.append(Guard("tool:" + prog, Guard.REFUSE, "%s is not installed%s" % (
                    prog, " (apt-get install stress-ng)" if prog == "stress-ng" else "")))
        return out

    def plan(self, ctx, live):
        raise NotImplementedError

    def verify_clean(self, ctx):
        return True, "nothing to check"

    def extra_checks(self, samples, rollback_t):
        return []


def _wd_rollback(ctx, name):
    return [cmd("start the webdriver container if it is stopped", ["docker", "start", name], ignore_rc=True),
            Step("compose_up_if_missing", "recreate the webdriver from the kit's compose file if it is gone",
                 data={"container": name, "compose": ctx.st.compose_file})]


def _wd_clean(ctx):
    s = webdriver_state(ctx)
    ok = s.get("status") == "running" and not s.get("paused")
    return ok, "webdriver %s%s" % (s.get("status"), ", paused" if s.get("paused") else "")


class WebdriverKill(Fault):
    type, title, one_shot = "webdriver-kill", "Webdriver container crashes (SIGKILL to its main process)", True
    params = {"container": (p_name, lambda c: c.st.webdriver)}

    def preflight(self, ctx):
        g = super().preflight(ctx)
        s = webdriver_state(ctx)
        if s.get("status") != "running" or s.get("paused") or not s.get("pid"):
            g.append(Guard("fault.webdriver", Guard.REFUSE, "webdriver is not running, so there is nothing to crash"))
        return g

    def plan(self, ctx, live):
        pid = str(webdriver_state(ctx).get("pid") or "<PID>") if live else "<PID of the container's main process>"
        inject = [cmd("kill the container's main process from the host, as a crash would", ["kill", "-KILL", pid])]
        return inject, _wd_rollback(ctx, self.p["container"])

    def verify_clean(self, ctx):
        return _wd_clean(ctx)


class WebdriverStop(Fault):
    type, title, one_shot = "webdriver-stop", "Webdriver container stopped", True
    params = {"container": (p_name, lambda c: c.st.webdriver)}

    def plan(self, ctx, live):
        return ([cmd("stop the webdriver container", ["docker", "stop", "-t", "10", self.p["container"]])],
                _wd_rollback(ctx, self.p["container"]))

    def verify_clean(self, ctx):
        return _wd_clean(ctx)


class WebdriverPause(Fault):
    type, title, one_shot = "webdriver-pause", "Webdriver hangs (container frozen with docker pause)", True
    params = {"container": (p_name, lambda c: c.st.webdriver)}

    def plan(self, ctx, live):
        name = self.p["container"]
        return ([cmd("freeze every process in the webdriver container", ["docker", "pause", name])],
                [cmd("unfreeze the webdriver container", ["docker", "unpause", name], ignore_rc=True)]
                + _wd_rollback(ctx, name))

    def verify_clean(self, ctx):
        return _wd_clean(ctx)


class NodeRestart(Fault):
    type, title, one_shot, affects_node = "node-restart", "Node service restart", True, True
    params = {}

    def plan(self, ctx, live):
        return ([cmd("restart the node service", ["systemctl", "restart", ctx.st.unit], data={"timeout": 120})],
                [Step("start_unless_masked", "start the node if it is stopped (never if masked by a failover fence)",
                      data={"unit": ctx.st.unit})])

    def verify_clean(self, ctx):
        rc, out, _ = ctx.host.run(["systemctl", "is-active", ctx.st.unit])
        return (out or "").strip() == "active", "node %s" % (out or "").strip()


def protected_ips(ctx):
    """Addresses a network fault must never touch: the chain RPC, ntfy (phone alerts), the SSH client."""
    hosts = {url_host(u) for u in ctx.node_cfg["rpc_urls"]} | {"ntfy.sh"}
    if ctx.st.chain_rpc:
        hosts.add(url_host(ctx.st.chain_rpc))
    ips = set()
    for h in hosts:
        if h:
            ips.update(ctx.host.resolve(h))
    ssh = ctx.host.env("SSH_CLIENT").split()
    if ssh:
        ips.add(ssh[0])
    return ips


def llm_backends(ctx):
    """Backends from genvm-module-llm.yaml, through tools/llm-chain's own loader."""
    d = os.path.join(KIT_ROOT, "tools", "llm-chain")
    if d not in sys.path:
        sys.path.insert(0, d)
    import glv_llm_chain as llm  # noqa: E402 (the kit's tool, not a third-party module)
    cfg = _llm_cfg(ctx)
    return llm, cfg, {b.name: b for b in llm.backends_of(cfg)}


def _llm_cfg(ctx):
    import yaml
    text = ctx.host.read_text(ctx.st.llm_config)
    if text is None:
        raise OSError("cannot read %s" % ctx.st.llm_config)
    cfg = yaml.safe_load(text)
    if not isinstance(cfg, dict):
        raise OSError("%s is not a YAML mapping" % ctx.st.llm_config)
    return cfg


def _iptables_for(ip):
    return "ip6tables" if ":" in ip else "iptables"


class LLMBlackhole(Fault):
    type, title = "llm-blackhole", "LLM provider unreachable (egress to its addresses rejected)"
    programs = ["iptables"]
    params = {"backend": (p_name, None), "port": (p_int(1, 65535), 443)}

    def preflight(self, ctx):
        g = super().preflight(ctx)
        try:
            llm, cfg, bks = llm_backends(ctx)
        except (SystemExit, OSError) as e:
            return g + [Guard("fault.llm_config", Guard.REFUSE, "cannot read the GenVM LLM config: %s" % e)]
        b = bks.get(self.p["backend"])
        if not b:
            return g + [Guard("fault.backend", Guard.REFUSE, "backend %r is not in %s" % (
                self.p["backend"], ctx.st.llm_config))]
        host = url_host(b.host)
        ctx.fault_data["provider_host"] = host
        ips = ctx.host.resolve(host) if host else []
        if not ips:
            return g + [Guard("fault.resolve", Guard.REFUSE, "could not resolve %s" % host)]
        if any(ip.startswith("127.") or ip == "::1" for ip in ips):
            return g + [Guard("fault.loopback", Guard.REFUSE, "provider resolves to loopback; nothing to block")]
        overlap = set(ips) & protected_ips(ctx)
        if overlap:
            g.append(Guard("fault.protected", Guard.REFUSE,
                           "%s shares %d address(es) with the chain RPC, ntfy or your SSH session (a shared CDN); "
                           "blocking it would cut those too" % (host, len(overlap))))
        ctx.fault_data["ips"] = ips
        others = sorted({url_host(x.host) for x in bks.values() if x.enabled and x.name != b.name} - {host})
        ctx.fault_data["fallback_hosts"] = others
        if not others:
            g.append(Guard("fault.fallback", Guard.INFO,
                           "no other provider host is configured: expect LLM transactions to time out "
                           "(run tools/llm-chain lint first)"))
        else:
            g.append(Guard("fault.fallback", Guard.PASS, "other provider host(s) configured: %d" % len(others)))
        return g

    def _rule(self, ip, op):
        rid = self.ctx.run_id
        return [_iptables_for(ip), op, "OUTPUT"] + (["1"] if op == "-I" else []) + [
            "-d", ip, "-p", "tcp", "--dport", str(self.p["port"]), "-m", "comment", "--comment",
            "glv-chaos:%s" % rid, "-j", "REJECT", "--reject-with", "tcp-reset"]

    def plan(self, ctx, live):
        ips = ctx.fault_data.get("ips") or ["<provider address>"]
        inject = [cmd("reject new connections to %s" % ip, self._rule(ip, "-I")) for ip in ips]
        rollback = [cmd("remove the reject rule for %s" % ip, self._rule(ip, "-D"), repeat=True) for ip in ips]
        return inject, rollback

    def verify_clean(self, ctx):
        return _no_chaos_rules(ctx)

    def extra_checks(self, samples, rollback_t):
        seen = [s["probes"].get("provider_reachable", {}).get("value") for s in samples
                if rollback_t is None or s["t_s"] < rollback_t]
        leaks = sum(1 for v in seen if v is True)
        return [("fault-effective", bool(seen) and leaks == 0,
                 "provider reachable in %d of %d samples while blocked (a leak means more addresses than DNS gave)"
                 % (leaks, len(seen)))]


def _no_chaos_rules(ctx):
    left = 0
    for prog in ("iptables", "ip6tables"):
        if not ctx.host.which(prog):
            continue
        for chain in ("OUTPUT", "INPUT"):
            rc, out, _ = ctx.host.run([prog, "-S", chain])
            left += sum(1 for ln in (out or "").splitlines() if "glv-chaos:%s" % ctx.run_id in ln)
    return left == 0, "%d glv-chaos rule(s) left" % left


class MetricsBlock(Fault):
    type, title = "metrics-block", "Metrics port blocked for Docker containers (the ufw incident)"
    programs = ["iptables"]
    params = {"port": (p_int(1, 65535), lambda c: urllib.parse.urlparse(c.st.ops_url).port or 9153),
              "source": (p_private_cidr, "172.16.0.0/12")}

    def _rule(self, op):
        return ["iptables", op, "INPUT"] + (["1"] if op == "-I" else []) + [
            "-p", "tcp", "-s", self.p["source"], "--dport", str(self.p["port"]), "-m", "comment",
            "--comment", "glv-chaos:%s" % self.ctx.run_id, "-j", "DROP"]

    def plan(self, ctx, live):
        return ([cmd("drop Docker-range traffic to the metrics port", self._rule("-I"))],
                [cmd("remove the drop rule", self._rule("-D"), repeat=True)])

    def verify_clean(self, ctx):
        return _no_chaos_rules(ctx)


class LLM429(Fault):
    type, title, affects_node = "llm-429", "LLM provider answers 429 (local stub stands in for one backend)", True
    params = {"backend": (p_name, None), "status": (p_enum(429, 503, 500, 529), 429),
              "port": (p_int(1024, 65535), 18429)}

    def preflight(self, ctx):
        g = super().preflight(ctx)
        try:
            llm, cfg, bks = llm_backends(ctx)
        except (SystemExit, OSError) as e:
            return g + [Guard("fault.llm_config", Guard.REFUSE, "cannot read the GenVM LLM config: %s" % e)]
        if any(b.literal_key for b in bks.values()):
            g.append(Guard("fault.literal_key", Guard.REFUSE,
                           "the LLM config holds a literal API key (llm-chain finding L01); this tool will not "
                           "copy a file with a key in it. Move the key to node.env first."))
        if self.p["backend"] not in bks:
            g.append(Guard("fault.backend", Guard.REFUSE, "backend %r is not in the LLM config" % self.p["backend"]))
        if ctx.host.tcp_open("127.0.0.1", self.p["port"], timeout=1):
            g.append(Guard("fault.port", Guard.REFUSE, "port %d is already in use" % self.p["port"]))
        if not g or all(x.status != Guard.REFUSE for x in g):
            raw = ctx.host.read_bytes(ctx.st.llm_config)
            cfg = _llm_cfg(ctx)
            cfg["backends"][self.p["backend"]]["host"] = "http://127.0.0.1:%d" % self.p["port"]
            ctx.fault_data["llm_sha"] = hashlib.sha256(raw).hexdigest()
            ctx.fault_data["llm_new"] = llm.dump_yaml(cfg)
            order = llm.try_order(cfg, None)
            ctx.fault_data["first_text"] = [m.id for m in order.get("text", [])[:3]]
        return g

    def plan(self, ctx, live):
        bak = os.path.join(ctx.st.state_dir, ctx.run_id, "llm-config.bak")
        unit = "glv-chaos-stub-%s" % ctx.run_id
        sha = ctx.fault_data.get("llm_sha", "<sha256>")
        inject = [
            Step("backup_file", "back up the LLM config (byte for byte, mode 600)",
                 data={"src": ctx.st.llm_config, "dst": bak, "sha256": sha}),
            cmd("start a local stub that answers %d to everything" % self.p["status"],
                ["systemd-run", "--unit=%s" % unit, "--collect", "-p", "RuntimeMaxSec=%d" % ctx.hard_limit, "--",
                 "/usr/bin/python3", os.path.join(HERE, "glv_chaos.py"), "stub", "--port", str(self.p["port"]),
                 "--status", str(self.p["status"])]),
            Step("write_file", "point backend %s at the stub (keys stay ${ENV[...]})" % self.p["backend"],
                 data={"dst": ctx.st.llm_config, "content": ctx.fault_data.get("llm_new", "")}),
            cmd("restart the node so GenVM reads the changed config", ["systemctl", "restart", ctx.st.unit],
                data={"timeout": 120}),
        ]
        rollback = [
            cmd("stop the stub", ["systemctl", "stop", unit + ".service"], ignore_rc=True),
            Step("restore_file", "restore the original LLM config and check its sha256",
                 data={"src": bak, "dst": ctx.st.llm_config, "sha256": sha}),
            Step("start_unless_masked", "restart the node on the original config (never if masked)",
                 data={"unit": ctx.st.unit, "verb": "restart"}),
        ]
        return inject, rollback

    def verify_clean(self, ctx):
        try:
            ok = hashlib.sha256(ctx.host.read_bytes(ctx.st.llm_config)).hexdigest() == ctx.fault_data.get("llm_sha")
        except OSError:
            ok = False
        return ok, "LLM config %s the original" % ("matches" if ok else "DOES NOT MATCH")


class DiskFill(Fault):
    type, title = "disk-fill", "Disk fills up (one preallocated file on the node's filesystem)"
    programs = ["fallocate"]
    params = {"target_free_pct": (p_num(DISK_FREE_FLOOR_PCT, 50), 9.0)}

    def path(self, ctx):
        return os.path.join(ctx.st.install_dir, "glv-chaos-fill-%s.bin" % ctx.run_id)

    def preflight(self, ctx):
        g = super().preflight(ctx)
        d = disk_stats(ctx, ctx.st.install_dir)
        if not d:
            return g + [Guard("fault.disk", Guard.REFUSE, "df failed")]
        want_avail = int(d["size"] * self.p["target_free_pct"] / 100.0)
        n = d["avail"] - want_avail
        if n <= 0:
            g.append(Guard("fault.disk", Guard.REFUSE, "the disk already has less than %.1f%% free" %
                           self.p["target_free_pct"]))
        elif want_avail < DISK_FREE_FLOOR_BYTES:
            g.append(Guard("fault.disk", Guard.REFUSE, "that target would leave under 2 GiB free"))
        else:
            ctx.fault_data["fill_bytes"] = n
            g.append(Guard("fault.disk", Guard.PASS, "will allocate %.1f GiB to reach %.1f%% free" % (
                n / 1024 ** 3, self.p["target_free_pct"])))
        return g

    def plan(self, ctx, live):
        n = str(ctx.fault_data.get("fill_bytes", "<bytes>"))
        return ([cmd("allocate the fill file", ["fallocate", "-l", n, self.path(ctx)])],
                [cmd("delete the fill file", ["rm", "-f", self.path(ctx)])])

    def verify_clean(self, ctx):
        return not ctx.host.exists(self.path(ctx)), "fill file removed"


class ClockSkew(Fault):
    type, title, needs_flag = "clock-skew", "System clock skewed (NTP paused, restored from boot time)", "allow_clock_skew"
    programs = ["timedatectl", "date"]
    params = {"skew_s": (p_int(-CLOCK_SKEW_CEILING_S, CLOCK_SKEW_CEILING_S), 45)}

    def preflight(self, ctx):
        g = super().preflight(ctx)
        if self.p["skew_s"] == 0:
            g.append(Guard("fault.skew", Guard.REFUSE, "skew_s must not be 0"))
        rc, out, _ = ctx.host.run(["timedatectl", "show", "-p", "NTP", "--value"])
        ctx.fault_data["ntp"] = (out or "").strip() or "unknown"
        if not ctx.args_flags.get("allow_clock_skew"):
            g.append(Guard("flag.clock_skew", Guard.REFUSE,
                           "clock experiments also need --allow-clock-skew (a wrong clock breaks TLS and logs)"))
        return g

    def plan(self, ctx, live):
        ref_real, ref_boot = ctx.host.wall(), ctx.host.boottime()
        ctx.fault_data["ref"] = (ref_real, ref_boot)
        return ([Step("skew_clock", "pause NTP and move the clock %+d s" % self.p["skew_s"],
                      data={"skew_s": self.p["skew_s"]})],
                [Step("restore_clock", "set the clock back from the boot-time reference and restore NTP",
                      data={"ref_real": ref_real, "ref_boot": ref_boot, "ntp": ctx.fault_data.get("ntp", "yes")})])

    def verify_clean(self, ctx):
        ref_real, ref_boot = ctx.fault_data["ref"]
        err = ctx.host.wall() - (ref_real + ctx.host.boottime() - ref_boot)
        return abs(err) < 2.0, "clock within %.2f s of the reference" % err


DEFAULT_ROOT_QDISCS = {"mq", "fq_codel", "pfifo_fast", "noqueue", "fq", "pfifo"}


class RPCNetem(Fault):
    type, title = "rpc-netem", "Latency and packet loss on the path to the chain RPC (tc netem)"
    programs = ["tc", "ip"]
    params = {"delay_ms": (p_int(0, NETEM_MAX_DELAY_MS), 300), "jitter_ms": (p_int(0, 1000), 50),
              "loss_pct": (p_num(0, NETEM_MAX_LOSS_PCT), 2.0),
              "hosts": (p_hosts, lambda c: sorted({url_host(u) for u in c.node_cfg["rpc_urls"] if url_host(u)}) or None)}

    def preflight(self, ctx):
        g = super().preflight(ctx)
        ips = sorted({ip for h in self.p["hosts"] for ip in ctx.host.resolve(h)})
        if not ips:
            return g + [Guard("fault.resolve", Guard.REFUSE, "could not resolve the RPC host(s)")]
        ssh = ctx.host.env("SSH_CLIENT").split()
        if ssh and ssh[0] in ips:
            g.append(Guard("fault.ssh", Guard.REFUSE, "your SSH client address is one of the targets"))
        devs = set()
        for ip in ips:
            rc, out, _ = ctx.host.run(["ip", "-o", "route", "get", ip])
            m = re.search(r"\bdev (\S+)", out or "")
            if m:
                devs.add(m.group(1))
        if len(devs) != 1:
            return g + [Guard("fault.dev", Guard.REFUSE, "targets leave through %d interfaces; need exactly 1" % len(devs))]
        dev = devs.pop()
        rc, out, _ = ctx.host.run(["tc", "qdisc", "show", "dev", dev])
        root = re.search(r"qdisc (\S+) \S+ root", out or "")
        if rc != 0 or not root or root.group(1) not in DEFAULT_ROOT_QDISCS:
            g.append(Guard("fault.qdisc", Guard.REFUSE, "interface %s already has a custom root qdisc (%s); "
                           "this tool will not replace someone else's shaping" % (dev, root.group(1) if root else "?")))
        ctx.fault_data.update({"ips": ips, "dev": dev})
        return g

    def plan(self, ctx, live):
        dev = ctx.fault_data.get("dev", "<dev>")
        ips = ctx.fault_data.get("ips") or ["<rpc address>"]
        netem = ["tc", "qdisc", "add", "dev", dev, "parent", "1:4", "handle", "40:", "netem",
                 "delay", "%dms" % self.p["delay_ms"], "%dms" % self.p["jitter_ms"], "loss", "%g%%" % self.p["loss_pct"]]
        inject = [cmd("add a 4-band prio root; the default priomap never uses band 4",
                      ["tc", "qdisc", "add", "dev", dev, "root", "handle", "1:", "prio", "bands", "4", "priomap",
                       "1", "2", "2", "2", "1", "2", "0", "0", "1", "1", "1", "1", "1", "1", "1", "1"]),
                  cmd("attach netem to band 4", netem)]
        for ip in ips:
            if ":" in ip:
                inject.append(cmd("steer traffic for %s into band 4" % ip,
                                  ["tc", "filter", "add", "dev", dev, "parent", "1:", "protocol", "ipv6", "prio", "2",
                                   "u32", "match", "ip6", "dst", ip + "/128", "flowid", "1:4"]))
            else:
                inject.append(cmd("steer traffic for %s into band 4" % ip,
                                  ["tc", "filter", "add", "dev", dev, "parent", "1:", "protocol", "ip", "prio", "1",
                                   "u32", "match", "ip", "dst", ip + "/32", "flowid", "1:4"]))
        rollback = [cmd("delete the root qdisc; the kernel puts the default back", ["tc", "qdisc", "del", "dev", dev, "root"],
                        ignore_rc=True)]
        return inject, rollback

    def verify_clean(self, ctx):
        rc, out, _ = ctx.host.run(["tc", "qdisc", "show", "dev", ctx.fault_data.get("dev", "")])
        bad = "netem" in (out or "") or re.search(r"qdisc prio 1: root", out or "")
        return not bad, "qdisc on %s: %s" % (ctx.fault_data.get("dev"), (out or "").strip().splitlines()[0:1])


class CPUStress(Fault):
    type, title = "cpu-stress", "CPU pressure (stress-ng in a time-limited transient unit)"
    programs = ["stress-ng", "systemd-run"]
    params = {"cpu_load_pct": (p_int(10, 100), 90), "workers": (p_int(0, 256), 0)}

    def unit(self, ctx):
        return "glv-chaos-stress-%s" % ctx.run_id

    def plan(self, ctx, live):
        d = int(ctx.exp["fault"]["duration_s"])
        return ([cmd("start stress-ng for %d s" % d,
                     ["systemd-run", "--unit=%s" % self.unit(ctx), "--collect", "-p", "RuntimeMaxSec=%d" % (d + 30), "--", "stress-ng", "--cpu", str(self.p["workers"]), "--cpu-load",
                      str(self.p["cpu_load_pct"]), "--timeout", "%ds" % d, "--quiet"])],
                [cmd("stop stress-ng", ["systemctl", "stop", self.unit(ctx) + ".service"], ignore_rc=True)])

    def verify_clean(self, ctx):
        rc, out, _ = ctx.host.run(["systemctl", "is-active", self.unit(ctx) + ".service"])
        return (out or "").strip() != "active", "stress unit %s" % ((out or "").strip() or "gone")


FAULTS = {f.type: f for f in (WebdriverKill, WebdriverStop, WebdriverPause, NodeRestart, LLMBlackhole,
                              LLM429, MetricsBlock, DiskFill, ClockSkew, RPCNetem, CPUStress)}


# --------------------------------------------------------------------------- experiments
EXP_KEYS = {"name", "title", "description", "risk", "fault", "steady_state", "during", "detectors",
            "expect", "observe", "limits", "abort_if", "learn"}
FAULT_KEYS = {"type", "duration_s", "params"}
EXPECT_KEYS = {"recover_within_s", "detect_within_s", "max_failed_submissions"}
OBSERVE_KEYS = {"interval_s", "stable_for_s"}
LIMIT_KEYS = {"hard_limit_s", "max_node_down_s"}
ABORT_KEYS = {"node_down_s", "blocks_behind", "disk_free_pct_below"}


def _only(d, keys, where):
    if not isinstance(d, dict):
        raise ValueError("%s must be a mapping" % where)
    extra = set(d) - keys
    if extra:
        raise ValueError("%s: unknown key(s) %s" % (where, ", ".join(sorted(extra))))
    return d


def load_experiment(path):
    import yaml
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    exp = yaml.safe_load(raw)
    _only(exp, EXP_KEYS, "experiment")
    stem = os.path.splitext(os.path.basename(path))[0]
    if exp.get("name") != stem or not NAME_RE.match(stem):
        raise ValueError("%s: name must equal the file name (%s)" % (path, stem))
    f = _only(exp.get("fault"), FAULT_KEYS, "fault")
    if f.get("type") not in FAULTS:
        raise ValueError("fault.type must be one of %s" % ", ".join(sorted(FAULTS)))
    ftype = FAULTS[f["type"]]
    f.setdefault("params", {})
    _only(f["params"], set(ftype.params), "fault.params")
    for k, v in f["params"].items():
        try:
            ftype.params[k][0](v)
        except ValueError as e:
            raise ValueError("fault.params.%s %s" % (k, e))
    dur = f.setdefault("duration_s", 0)
    if not isinstance(dur, int) or dur < 0:
        raise ValueError("fault.duration_s must be a whole number of seconds")
    if ftype.one_shot and dur:
        raise ValueError("%s is a one-shot fault: duration_s must be 0" % f["type"])
    if not ftype.one_shot and not 10 <= dur <= 1200:
        raise ValueError("%s holds the fault: duration_s must be 10 to 1200" % f["type"])
    exp["steady_state"] = exp.get("steady_state") or []
    if not exp["steady_state"]:
        raise ValueError("steady_state needs at least one probe")
    for item in exp["steady_state"]:
        _only(item, {"probe", "max", "min"}, "steady_state item")
        if item.get("probe") not in PROBES:
            raise ValueError("unknown probe %r" % item.get("probe"))
    exp["during"] = exp.get("during") or []
    for n in exp["during"]:
        if n not in PROBES:
            raise ValueError("unknown probe in during: %r" % n)
    exp["detectors"] = exp.get("detectors") or []
    for d in exp["detectors"]:
        make_detector(d)
    e = _only(exp.setdefault("expect", {}), EXPECT_KEYS, "expect")
    o = _only(exp.setdefault("observe", {}), OBSERVE_KEYS, "observe")
    lim = _only(exp.setdefault("limits", {}), LIMIT_KEYS, "limits")
    _only(exp.setdefault("abort_if", {}), ABORT_KEYS, "abort_if")
    o.setdefault("interval_s", 5)
    o.setdefault("stable_for_s", 30)
    if not 1 <= o["interval_s"] <= 60 or not 0 <= o["stable_for_s"] <= 300:
        raise ValueError("observe: interval_s 1-60, stable_for_s 0-300")
    if not isinstance(e.get("recover_within_s"), int) or e["recover_within_s"] <= 0:
        raise ValueError("expect.recover_within_s is required (seconds)")
    hl = lim.get("hard_limit_s")
    if not isinstance(hl, int) or not 30 <= hl <= GLOBAL_MAX_HARD_LIMIT_S:
        raise ValueError("limits.hard_limit_s must be 30 to %d seconds" % GLOBAL_MAX_HARD_LIMIT_S)
    need = dur + e["recover_within_s"] + o["stable_for_s"]
    if hl < need:
        raise ValueError("limits.hard_limit_s (%d) is shorter than duration + recover_within + stable_for (%d)"
                         % (hl, need))
    lim.setdefault("max_node_down_s", 0)
    exp["_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
    exp["_path"] = path
    return exp


def experiment_files(d):
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".yaml"))


# --------------------------------------------------------------------------- context
class Interrupted(Exception):
    pass


class Ctx:
    def __init__(self, host, st, exp=None, flags=None, run_id=None):
        self.host, self.st, self.exp = host, st, exp
        self.args_flags = flags or {}
        self.run_id = run_id or "dryrun"
        self.fault_data = {}
        self.node_cfg = node_config(host, st)
        self.inject_wall = 0.0
        self.baseline_wd = None
        self.baseline_nrestarts = None
        self.doctor_cache = {}
        self.hard_limit = (exp or {}).get("limits", {}).get("hard_limit_s", 60)
        self.rpc_headers = None

    def chain_rpc(self):
        return self.st.chain_rpc or next((u for u in self.node_cfg["rpc_urls"] if u.startswith("http")), None)

    def eth_call(self, data):
        if not self.chain_rpc():
            raise RuntimeError("no chain RPC URL (config.yaml not readable; pass --chain-rpc)")
        params = [{"to": self.st.staking, "data": data}, "latest"]
        res, err, _ = rpc_call(self.host, self.chain_rpc(), "eth_call", params, timeout=8,
                               headers=self.rpc_headers)
        if (not isinstance(res, str) or not res.startswith("0x")) and not self.rpc_headers:
            # one retry, with the User-Agent the genlayer CLI sends; keep it if it works
            retry = {"User-Agent": RETRY_USER_AGENT}
            res, err2, _ = rpc_call(self.host, self.chain_rpc(), "eth_call", params, timeout=8, headers=retry)
            if isinstance(res, str) and res.startswith("0x"):
                self.rpc_headers = retry
            else:
                err = "%s, retry: %s" % (err, err2)
        if not isinstance(res, str) or not res.startswith("0x"):
            raise RuntimeError(err or "eth_call returned no data")
        return res


def own_validator(ctx):
    v = (ctx.host.read_text(ctx.st.validator_file) or "").strip().lower()
    return v if re.match(r"^0x[0-9a-f]{40}$", v) else None


def epoch_info(ctx):
    """Epoch timing and selectable status: eth_call first, the genlayer CLI if the RPC refuses us."""
    try:
        info = epoch_info_rpc(ctx)
        info["source"] = "eth_call"
        return info
    except Exception as e:  # noqa: BLE001
        rpc_err = str(e)[:100]
    try:
        info = epoch_info_cli(ctx)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("eth_call: %s; genlayer CLI: %s" % (rpc_err, str(e)[:100]))
    info["source"] = "genlayer CLI (eth_call failed: %s)" % rpc_err
    return info


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def parse_cli_duration(text):
    """genlayer CLI formatDuration: 'Hh Mm', or 'Dd Hh Mm' above 24 hours. Returns seconds."""
    m = re.match(r"^\s*(?:(\d+)d\s+)?(\d+)h\s+(\d+)m\s*$", text or "")
    if not m:
        raise ValueError("unreadable duration %r" % text)
    return int(m.group(1) or 0) * 86400 + int(m.group(2)) * 3600 + int(m.group(3)) * 60


def parse_epoch_info_text(text, now):
    """Parse `genlayer staking epoch-info` (genlayer CLI 0.40.3, src/commands/staking/stakingInfo.ts):
         Current Epoch: <n> (started <dur> ago)
         Next Epoch:    in <dur> | N/A | Next epoch started
    N/A is printed when the estimate is in the past (minimum length passed, next epoch can start at any block).
    Precision is one minute, so the guard's margins absorb it."""
    t = ANSI.sub("", text or "")
    m = re.search(r"Current Epoch:\s*(\d+)\s*\(started\s+([^)]*?)\s+ago\)", t)
    n = re.search(r"Next Epoch:\s*(.+)", t)
    if not m or not n:
        raise ValueError("epoch-info output not recognised")
    epoch, start = int(m.group(1)), int(now - parse_cli_duration(m.group(2)))
    nxt = n.group(1).strip()
    info = {"epoch": epoch, "start": start, "end": 0, "min_duration_s": None, "next_epoch_earliest": None,
            "overdue": False, "selectable": None}
    if nxt.startswith("in "):
        info["next_epoch_earliest"] = int(now + parse_cli_duration(nxt[3:]))
        info["min_duration_s"] = info["next_epoch_earliest"] - start
    elif nxt.startswith("Next epoch started"):
        info["end"] = 1
    elif nxt.startswith("N/A"):
        info["overdue"] = True
    else:
        raise ValueError("Next Epoch line not recognised")
    return info


def epoch_info_cli(ctx):
    h = ctx.host
    if not h.which("genlayer"):
        raise RuntimeError("genlayer CLI not installed")
    rc, out, err = h.run(["genlayer", "staking", "epoch-info", "--network", CLI_NETWORK], timeout=90)
    if rc != 0:
        raise RuntimeError("epoch-info rc=%d %s" % (rc, (err or out or "").strip()[:80]))
    info = parse_epoch_info_text(out + "\n" + (err or ""), h.wall())
    v = own_validator(ctx)
    if v:
        rc, out, err = h.run(["genlayer", "staking", "active-validators", "--network", CLI_NETWORK], timeout=90)
        text = ANSI.sub("", (out or "") + (err or ""))
        if rc == 0 and re.search(r"count:\s*\d+", text):
            addrs = [a.lower() for a in re.findall(r"0x[0-9a-fA-F]{40}", text)]
            info["selectable"] = v in addrs
            info["selectable_count"] = len(addrs)
    return info


def epoch_info_rpc(ctx):
    """Reads the staking contract the way genlayer-js getEpochInfo() does (CLI 0.40.3)."""
    w = lambda sig: abi_words(ctx.eth_call(selector(sig)))  # noqa: E731
    epoch = w("epoch()")[0]
    min_dur = w("epochMinDuration()")[0]
    zero_dur = w("epochZeroMinDuration()")[0]
    cur = w("epochEven()" if epoch % 2 == 0 else "epochOdd()")
    start, end = cur[0], cur[1]
    dur = zero_dur if epoch == 0 else min_dur
    info = {"epoch": epoch, "start": start, "end": end, "min_duration_s": dur,
            "next_epoch_earliest": start + dur if end == 0 else None, "selectable": None}
    v = own_validator(ctx)
    if v:
        sel = abi_address_array(ctx.eth_call(selector("selectableValidators()")))
        info["selectable"] = v in [a.lower() for a in sel]
        info["selectable_count"] = len(sel)
    return info


def scrape(ctx):
    try:
        st, text, _ = ctx.host.http(ctx.st.ops_url.rstrip("/") + "/metrics", timeout=4)
    except Exception:  # noqa: BLE001 (a failed scrape is "not measured", never a crash)
        return None
    return parse_prom(text) if st == 200 else None


def submit_counts(m):
    if not m:
        return None, None
    tot = msum(m, "genlayer_node_consensus_submit_total")
    if tot is None:
        return None, None
    bad = msum(m, "genlayer_node_consensus_submit_total",
               lambda lb: str(lb.get("outcome", "")).lower() not in SUCCESS_OUTCOMES)
    return tot, bad


def failover_watcher_present():
    """Count authorized_keys lines that carry the comment the kit's setup-standby.sh writes
    (clarke-failover). Public keys only; nothing else under ~/.ssh is opened."""
    try:
        with open("/root/.ssh/authorized_keys", "r", encoding="utf-8", errors="replace") as fh:
            return any(ln.rstrip().endswith("clarke-failover") for ln in fh)
    except OSError:
        return False


def evaluate_guards(ctx, exp, fault, live, overrides, watcher_fn=failover_watcher_present):
    g = []
    h, st = ctx.host, ctx.st
    g.append(Guard("named", Guard.PASS, "experiment named explicitly: %s" % exp["name"]))
    if live:
        g.append(Guard("consent", Guard.PASS, "--i-understand given"))
        if h.euid() != 0:
            g.append(Guard("root", Guard.REFUSE, "live runs need root (sudo)"))
        if not h.which("systemd-run"):
            g.append(Guard("deadman", Guard.REFUSE, "systemd-run is missing, so no dead-man rollback can be armed"))
    else:
        g.append(Guard("consent", Guard.INFO, "dry run: no --i-understand, nothing will be changed"))
    if h.exists(os.path.join(st.state_dir, "ACTIVE")):
        g.append(Guard("lock", Guard.REFUSE, "another experiment is in progress or was not rolled back: "
                       "run `glv-chaos rollback --pending`"))
    # failover: never on a standby; careful on a watched primary
    rc, out, _ = h.run(["systemctl", "is-enabled", st.unit])
    if h.exists("/etc/clarke-failover.env") or (out or "").strip() == "masked":
        g.append(Guard("standby", Guard.REFUSE, "this looks like a failover standby (or a fenced primary): "
                       "genlayer-node is masked or /etc/clarke-failover.env exists. Never inject faults here."))
    if watcher_fn():
        limit = (st.failover_threshold_min - 1) * 60
        md = exp["limits"].get("max_node_down_s", 0)
        if fault.affects_node and (md <= 0 or md >= limit):
            g.append(Guard("failover", Guard.REFUSE, "a standby watches this node and promotes after %d failed "
                           "minute checks; set limits.max_node_down_s below %d s" % (st.failover_threshold_min, limit),
                           overridable=True))
        else:
            g.append(Guard("failover", Guard.INFO, "a standby watches this node; the run aborts if the node is "
                           "down %d s" % max(30, limit - 60)))
            ab = exp["abort_if"]
            ab["node_down_s"] = min(ab.get("node_down_s", 10 ** 9), max(30, limit - 60))
    # epoch boundary and whether the validator can be given duties
    try:
        info = epoch_info(ctx)
        ctx.fault_data["epoch"] = info
        now = h.wall()
        if info["end"]:
            g.append(Guard("epoch", Guard.REFUSE, "epoch %d has ended on chain and the next has not started: "
                           "a transition is in progress" % info["epoch"], overridable=True))
        else:
            since = now - info["start"]
            until = (info["next_epoch_earliest"] - now) if info.get("next_epoch_earliest") is not None else None
            need = st.epoch_margin_before_s + ctx.hard_limit
            if since < st.epoch_margin_after_s:
                g.append(Guard("epoch", Guard.REFUSE, "epoch %d started %d min ago (margin %d min)" % (
                    info["epoch"], since // 60, st.epoch_margin_after_s // 60), overridable=True))
            elif info.get("overdue") or until is None or until < 0:
                ago = "" if until is None or until >= 0 else " %s ago" % _dur(-until)
                g.append(Guard("epoch", Guard.REFUSE, "epoch %d passed its minimum length%s, so the next "
                               "epoch can begin at any block" % (info["epoch"], ago), overridable=True))
            elif until < need:
                g.append(Guard("epoch", Guard.REFUSE, "the next epoch can begin in %s; need %s of room" % (
                    _dur(until), _dur(need)), overridable=True))
            else:
                g.append(Guard("epoch", Guard.PASS, "epoch %d; next epoch no earlier than in %s%s" % (
                    info["epoch"], _dur(until), "" if info.get("source") == "eth_call" else " (via genlayer CLI)")))
    except Exception as e:  # noqa: BLE001
        info = {"selectable": None}
        ctx.fault_data["epoch"] = None
        g.append(Guard("epoch", Guard.UNKNOWN, "could not read the epoch from the chain: %s" % str(e)[:220],
                       overridable=True))
    sel = info.get("selectable")
    # seated in an active round?
    m1 = scrape(ctx)
    h.sleep(st.activity_sample_s)
    m2 = scrape(ctx)
    # genlayer_node_genvm_permits_current is FREE permits (the Foundation's dashboards: "Free GenVM
    # execution slots"; their alert fires at 0). The node exports no capacity metric, and on a live
    # idle Clarke node it read 13 with genvm.permits: 32, so "in use" cannot be derived from it.
    # Only 0 (pool exhausted) is a certain sign of work; otherwise use counters sampled over time.
    free = msum(m2 or {}, "genlayer_node_genvm_permits_current")
    s1, _ = submit_counts(m1)
    s2, _ = submit_counts(m2)
    e1, e2 = executions(m1), executions(m2)
    busy = []
    if free is not None and free <= 0:
        busy.append("GenVM has no free execution permits")
    if s1 is not None and s2 is not None and s2 > s1:
        busy.append("%d consensus submission(s) in the last %d s" % (s2 - s1, st.activity_sample_s))
    if e1 is not None and e2 is not None and e2 > e1:
        busy.append("%d GenVM execution(s) in the last %d s" % (e2 - e1, st.activity_sample_s))
    known = (s1 is not None and s2 is not None) or (e1 is not None and e2 is not None)
    if sel is False:
        g.append(Guard("activity", Guard.PASS, "validator is not in the selectable set this epoch, so it has "
                       "no consensus duties to miss%s" % (" (seen: %s)" % "; ".join(busy) if busy else "")))
    elif busy:
        g.append(Guard("activity", Guard.REFUSE, "the node is working on a round: " + "; ".join(busy),
                       overridable=True))
    elif known:
        g.append(Guard("activity", Guard.PASS, "no GenVM executions and no consensus submissions in %d s"
                       % st.activity_sample_s))
    else:
        g.append(Guard("activity", Guard.UNKNOWN, "the node's metrics show neither GenVM executions nor consensus "
                       "submissions, so an active round cannot be ruled out", overridable=True))
    # strike budget: one elevated-risk run per epoch
    ep = (ctx.fault_data.get("epoch") or {}).get("epoch")
    hist = h.read_text(os.path.join(st.state_dir, "history.jsonl")) or ""
    for ln in hist.splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if ep is not None and r.get("epoch") == ep and r.get("strike_risk") == "elevated":
            g.append(Guard("budget", Guard.REFUSE, "run %s in this epoch already carried an elevated strike risk"
                           % r.get("run_id"), overridable=True))
            break
    # baseline: the hypothesis must hold before we break anything
    bad = [p for p in sample_probes(ctx, exp["steady_state"]).values() if not p.ok]
    if bad:
        g.append(Guard("baseline", Guard.REFUSE, "steady state does not hold now: " + ", ".join(
            "%s=%s" % (p.name, p.value) for p in bad)))
    else:
        g.append(Guard("baseline", Guard.PASS, "steady state holds (%d probe(s))" % len(exp["steady_state"])))
    g.extend(fault.preflight(ctx))
    for x in g:
        if x.id in overrides and x.overridable and x.status in (Guard.REFUSE, Guard.UNKNOWN):
            x.overridden = True
    return g


def blocking(guards):
    return [x for x in guards if x.status in (Guard.REFUSE, Guard.UNKNOWN) and not x.overridden]


def _dur(s):
    s = int(max(0, s))
    return "%dh %02dm" % (s // 3600, (s % 3600) // 60) if s >= 3600 else "%dm %02ds" % (s // 60, s % 60)


def sample_probes(ctx, items, extra=()):
    out = {}
    for it in items:
        out[it["probe"]] = PROBES[it["probe"]](ctx, it)
    for n in extra:
        if n not in out:
            out[n] = PROBES[n](ctx, {})
    return out


# --------------------------------------------------------------------------- runner
def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Runner:
    def __init__(self, ctx, exp, fault, guards, live, report_path=None, out=sys.stdout):
        self.ctx, self.exp, self.fault, self.guards, self.live = ctx, exp, fault, guards, live
        self.h, self.st = ctx.host, ctx.st
        self.out = out
        self.report_path = report_path
        self.timeline, self.samples = [], []
        self.rolled_back = False
        self.rollback_result = []
        self.t0 = None
        self.wall0 = None
        self.rollback_t = None
        self.aborted = None
        self.inject_steps, self.rollback_steps = [], []

    def now(self):
        return 0.0 if self.t0 is None else round(self.h.mono() - self.t0, 2)

    def wall(self):
        # wall time derived from the monotonic clock, so a clock-skew fault cannot bend the report
        return iso(self.wall0 + self.now()) if self.wall0 else iso(self.h.wall())

    def event(self, kind, detail=""):
        self.timeline.append({"t_s": self.now(), "at": self.wall(), "event": kind, "detail": detail})
        print("  [%7.1fs] %-18s %s" % (self.now(), kind, detail), file=self.out)

    # rollback ---------------------------------------------------------------
    def do_rollback(self, why):
        if self.rolled_back:
            return
        self.rolled_back = True
        self.rollback_t = self.now()
        self.event("rollback", why)
        for s in self.rollback_steps:
            try:
                ok, detail = exec_step(self.h, s)
            except Exception as e:  # noqa: BLE001 (keep going: the next step may still be needed)
                ok, detail = False, "error: %s" % str(e)[:160]
            self.rollback_result.append({"step": s.desc, "ok": ok, "detail": detail})
            self.event("rollback-step", "%s: %s" % ("ok" if ok else "FAILED", s.desc))

    # main -------------------------------------------------------------------
    def run(self):
        ctx = self.ctx
        rep = self.base_report()
        inj, rb = self.fault.plan(ctx, live=False)
        rep["plan"] = {"inject": [s.display() for s in inj], "rollback": [s.display() for s in rb]}
        block = blocking(self.guards)
        if not self.live:
            rep["result"] = {"verdict": "DRY_RUN",
                             "would_refuse": [x.id for x in block],
                             "note": "nothing was changed on this server"}
            return self.finish(rep, 0)
        if block:
            rep["result"] = {"verdict": "REFUSED", "refused_by": [x.as_dict() for x in block],
                             "note": "nothing was changed on this server"}
            return self.finish(rep, 3)
        return self.live_run(rep)

    def live_run(self, rep):
        exp, ctx, h, st = self.exp, self.ctx, self.h, self.st
        rdir = os.path.join(st.state_dir, ctx.run_id)
        h.makedirs(rdir)
        h.write_text(os.path.join(st.state_dir, "ACTIVE"), ctx.run_id + "\n")
        self.inject_steps, self.rollback_steps = self.fault.plan(ctx, live=True)
        rep["plan"] = {"inject": [s.display() for s in self.inject_steps],
                       "rollback": [s.display() for s in self.rollback_steps]}
        script = os.path.join(rdir, "rollback.sh")
        h.write_text(script, render_rollback_script(ctx.run_id, exp["name"], self.rollback_steps, st.state_dir),
                     mode=0o700)
        h.write_text(os.path.join(rdir, "state.json"), json.dumps({
            "run_id": ctx.run_id, "experiment": exp["name"], "rollback": [s.as_dict() for s in self.rollback_steps],
            "deadman_unit": "glv-chaos-deadman-%s" % ctx.run_id, "fault_data": _jsonable(ctx.fault_data)}, indent=1))
        deadman_s = ctx.hard_limit + DEADMAN_GRACE_S
        rc, _, err = h.run(["systemd-run", "--unit=glv-chaos-deadman-%s" % ctx.run_id, "--on-active=%ds" % deadman_s,
                            "--timer-property=AccuracySec=1s", "--", "/bin/bash", script], timeout=20)
        rep["deadman"] = {"unit": "glv-chaos-deadman-%s" % ctx.run_id, "fires_after_s": deadman_s,
                          "script": script, "armed": rc == 0}
        if rc != 0:
            h.remove(os.path.join(st.state_dir, "ACTIVE"))
            rep["result"] = {"verdict": "REFUSED", "note": "could not arm the dead-man timer (%s); "
                             "nothing was injected" % (err or "").strip()[:120]}
            return self.finish(rep, 3)
        old = {}

        def handler(signum, frame):
            raise Interrupted("signal %d" % signum)
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            try:
                old[sig] = signal.signal(sig, handler)
            except ValueError:  # not in the main thread (tests)
                pass
        m_before = None
        try:
            m_before = scrape(ctx)
            ctx.baseline_wd = webdriver_state(ctx)
            rc, out, _ = h.run(["systemctl", "show", st.unit, "-p", "NRestarts", "--value"])
            ctx.baseline_nrestarts = int(out.strip()) if (out or "").strip().isdigit() else None
            self.t0, self.wall0 = h.mono(), h.wall()
            ctx.inject_wall = self.wall0
            self.event("deadman-armed", "systemd fires the rollback script after %d s" % deadman_s)
            for s in self.inject_steps:
                ok, detail = exec_step(h, s)
                self.event("inject", "%s: %s" % ("ok" if ok else "FAILED", s.desc))
                if not ok:
                    self.aborted = "inject step failed: %s (%s)" % (s.desc, detail)
                    raise Interrupted(self.aborted)
            self.observe()
        except Interrupted as e:
            self.aborted = self.aborted or "interrupted (%s)" % e
            self.event("abort", self.aborted)
        except SafetyError as e:
            self.aborted = "safety gate: %s" % e
            self.event("abort", self.aborted)
        except Exception as e:  # noqa: BLE001 (any bug must still end in a rollback)
            self.aborted = "harness error: %s: %s" % (type(e).__name__, str(e)[:200])
            self.event("abort", self.aborted)
        finally:
            self.do_rollback(self.aborted or "end of experiment")
            rc, _, _ = h.run(["systemctl", "stop", "glv-chaos-deadman-%s.timer" % ctx.run_id], timeout=20)
            self.event("deadman-disarmed", "rc=%d" % rc)
            try:
                clean, cdetail = self.fault.verify_clean(ctx)
            except Exception as e:  # noqa: BLE001
                clean, cdetail = False, "verify failed: %s" % e
            self.event("verify", "%s: %s" % ("clean" if clean else "NOT CLEAN", cdetail))
            if clean and all(r["ok"] for r in self.rollback_result):
                h.remove(os.path.join(st.state_dir, "ACTIVE"))
            for sig, fn in old.items():
                signal.signal(sig, fn)
        m_after = scrape(ctx)
        rep["rollback"] = {"ran": True, "steps": self.rollback_result, "clean": clean, "detail": cdetail}
        code = self.verdict(rep, m_before, m_after, clean)
        return self.finish(rep, code)

    def observe(self):
        exp, ctx = self.exp, self.ctx
        o, e, ab = exp["observe"], exp["expect"], exp["abort_if"]
        one_shot = self.fault.one_shot
        dur = exp["fault"]["duration_s"]
        dets = [make_detector(d) for d in exp["detectors"]]
        self.detected = {}
        self.harness_detect = None
        self.recovered_at = None
        self.recovered_by = None
        self.during_violations = []
        self.node_down_s = 0.0
        self.max_behind = None
        ok_since = None
        last = 0.0
        extra = [p for p in exp["during"]] + ["node_active"]
        while True:
            t = self.now()
            if t >= ctx.hard_limit:
                self.event("hard-limit", "%d s reached" % ctx.hard_limit)
                self.aborted = self.aborted or ("hard limit reached before recovery" if self.recovered_at is None
                                                else None)
                break
            probes = sample_probes(ctx, exp["steady_state"], extra)
            self.samples.append({"t_s": t, "probes": {k: v.as_dict() for k, v in probes.items()}})
            steady = all(probes[i["probe"]].ok for i in exp["steady_state"])
            if probes["node_active"].value != "active":
                self.node_down_s += t - last if self.samples[:-1] else 0
            last = t
            bb = probes.get("blocks_behind")
            if bb and isinstance(bb.value, int):
                self.max_behind = max(self.max_behind or 0, bb.value)
            if self.harness_detect is None and not steady:
                self.harness_detect = t
                self.event("fault-visible", ", ".join("%s=%s" % (k, v.value) for k, v in probes.items() if not v.ok))
            for name, fn in dets:
                if name not in self.detected:
                    try:
                        hit = fn(ctx)
                    except SafetyError:
                        raise
                    except Exception:  # noqa: BLE001
                        hit = False
                    if hit:
                        self.detected[name] = t
                        self.event("detected", name)
            in_fault = (not self.rolled_back) and (one_shot or t < dur)
            if in_fault and not one_shot:
                for n in exp["during"]:
                    if not probes[n].ok:
                        self.during_violations.append({"t_s": t, "probe": n, "value": probes[n].value})
            # abort conditions
            why = None
            if ab.get("node_down_s") is not None and self.node_down_s >= ab["node_down_s"]:
                why = "node down %d s" % self.node_down_s
            if ab.get("blocks_behind") is not None and self.max_behind is not None and self.max_behind >= ab["blocks_behind"]:
                why = "node %d blocks behind" % self.max_behind
            dp = probes.get("disk_free_pct")
            if ab.get("disk_free_pct_below") is not None and dp and dp.value is not None and dp.value < ab["disk_free_pct_below"]:
                why = "disk free %.1f%%" % dp.value
            if why and not self.rolled_back:
                self.aborted = "abort condition: " + why
                self.do_rollback(self.aborted)
            # remove a held fault on schedule
            if not one_shot and not self.rolled_back and t >= dur:
                self.do_rollback("fault held for %d s" % dur)
            # recovery
            phase_ok = one_shot or self.rolled_back
            if phase_ok and steady:
                ok_since = t if ok_since is None else ok_since
                if self.recovered_at is None and t - ok_since >= o["stable_for_s"] and \
                        (self.harness_detect is not None or one_shot or self.rolled_back):
                    self.recovered_at = ok_since
                    self.recovered_by = "rollback" if self.rolled_back else "self-heal"
                    self.event("recovered", "steady state held for %d s (by %s)" % (o["stable_for_s"], self.recovered_by))
            else:
                ok_since = None
            if one_shot and not self.rolled_back and self.recovered_at is None and t >= e["recover_within_s"]:
                self.do_rollback("no self-healing within %d s: repairing" % e["recover_within_s"])
            # done?
            if self.recovered_at is not None:
                dwin = e.get("detect_within_s")
                pending = [n for n, _ in dets if n not in self.detected]
                if not pending or dwin is None or t >= dwin:
                    break
            self.h.sleep(max(0.0, min(o["interval_s"], ctx.hard_limit - self.now())))

    def verdict(self, rep, m_before, m_after, clean):
        exp, e = self.exp, self.exp["expect"]
        tb, bb = submit_counts(m_before)
        ta, ba = submit_counts(m_after)
        failed = int(ba - bb) if bb is not None and ba is not None else None
        total = int(ta - tb) if tb is not None and ta is not None else None
        rt = getattr(self, "recovered_at", None)
        ttr = None
        if rt is not None:
            base = 0.0 if (self.fault.one_shot and self.recovered_by == "self-heal") else (self.rollback_t or 0.0)
            ttr = round(max(0.0, rt - base), 1)
        kit = {k: v for k, v in getattr(self, "detected", {}).items()}
        ttd = min(kit.values()) if kit else None
        checks = []
        if self.fault.one_shot:
            checks.append(("self-heal", self.recovered_by == "self-heal" and ttr is not None and ttr <= e["recover_within_s"],
                           "steady state %s s after the fault, restored by %s (limit %d s, by self-healing)" % (
                               None if rt is None else round(rt, 1), self.recovered_by or "nothing",
                               e["recover_within_s"])))
        else:
            checks.append(("recover", ttr is not None and ttr <= e["recover_within_s"],
                           "steady state %s s after rollback (limit %d s)" % (ttr, e["recover_within_s"])))
        if e.get("detect_within_s") is not None:
            checks.append(("detect", ttd is not None and ttd <= e["detect_within_s"],
                           "first kit detection after %s s (limit %d s) by %s" % (
                               ttd, e["detect_within_s"], min(kit, key=kit.get) if kit else "nothing")))
        checks.extend(self.fault.extra_checks(self.samples, self.rollback_t))
        if exp["during"]:
            dv = getattr(self, "during_violations", [])
            checks.append(("during", not dv, "%d sample(s) broke %s while the fault was on" % (
                len(dv), ", ".join(exp["during"]))))
        if e.get("max_failed_submissions") is not None:
            checks.append(("submissions", failed is not None and failed <= e["max_failed_submissions"],
                           "failed consensus submissions: %s" % ("not measurable (metric missing)" if failed is None else failed)))
        sel = ((self.ctx.fault_data.get("epoch") or {}) or {}).get("selectable")
        risk, reasons = strike_risk(sel, failed, getattr(self, "node_down_s", 0.0), getattr(self, "max_behind", None),
                                    bool(getattr(self, "during_violations", [])))
        rep["result"] = {
            "verdict": None, "checks": [{"id": c, "ok": ok, "detail": d} for c, ok, d in checks],
            "time_to_detect_s": ttd, "detected_by": kit,
            "harness_saw_fault_at_s": getattr(self, "harness_detect", None),
            "time_to_recover_s": ttr, "recovered_by": self.recovered_by if rt is not None else None,
            "outage_s": round(rt, 1) if rt is not None else None,
            "rollback_at_s": self.rollback_t, "node_down_s": round(getattr(self, "node_down_s", 0.0), 1),
            "max_blocks_behind": getattr(self, "max_behind", None),
            "consensus_submissions": {"total": total, "failed": failed,
                                      "method": "delta of genlayer_node_consensus_submit_total by outcome"},
            "strike_risk": {"level": risk, "reasons": reasons}, "aborted": self.aborted,
        }
        if not clean or not all(r["ok"] for r in self.rollback_result):
            v, code = "ROLLBACK_INCOMPLETE", 2
        elif self.aborted:
            v, code = "ABORTED", 2
        elif all(ok for _, ok, _ in checks):
            v, code = "PASS", 0
        else:
            v, code = "FAIL", 1
        rep["result"]["verdict"] = v
        return code

    def base_report(self):
        exp, ctx = self.exp, self.ctx
        return {
            "tool": "glv-chaos", "version": VERSION, "run_id": ctx.run_id,
            "mode": "live" if self.live else "dry-run",
            "experiment": {"name": exp["name"], "title": exp.get("title"), "file": os.path.basename(exp["_path"]),
                           "sha256": exp["_sha256"], "fault": exp["fault"]["type"],
                           "fault_title": self.fault.title, "params": self.fault.p,
                           "duration_s": exp["fault"]["duration_s"], "one_shot": self.fault.one_shot,
                           "hard_limit_s": ctx.hard_limit, "expect": exp["expect"], "risk": exp.get("risk")},
            "started_at": iso(self.h.wall()),
            "guards": [x.as_dict() for x in self.guards],
            "epoch": _public_epoch(ctx.fault_data.get("epoch")),
        }

    def finish(self, rep, code):
        rep["ended_at"] = iso(self.h.wall())
        rep["timeline"] = self.timeline
        rep["samples"] = self.samples
        rep["exit_code"] = code
        text = json.dumps(_jsonable(rep), indent=1)
        if self.live and rep.get("result", {}).get("verdict") not in ("REFUSED",):
            rdir = os.path.join(self.st.state_dir, self.ctx.run_id)
            self.h.write_text(os.path.join(rdir, "report.json"), text, mode=0o600)
            risk = rep.get("result", {}).get("strike_risk", {}).get("level")
            ep = (rep.get("epoch") or {}).get("epoch")
            hist = os.path.join(self.st.state_dir, "history.jsonl")
            prev = self.h.read_text(hist) or ""
            self.h.write_text(hist, prev + json.dumps({"run_id": self.ctx.run_id, "experiment": self.exp["name"],
                                                       "epoch": ep, "verdict": rep["result"]["verdict"],
                                                       "strike_risk": risk}) + "\n")
        if self.report_path:
            self.h.write_text(self.report_path, text, mode=0o600)
        return rep, code


def _public_epoch(info):
    if not info:
        return None
    return {k: info.get(k) for k in ("epoch", "start", "end", "min_duration_s", "next_epoch_earliest", "overdue",
                                      "selectable", "selectable_count", "source")}


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items() if k not in ("llm_new",)}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (str, int, float, bool)) or x is None:
        return x
    return str(x)


def strike_risk(selectable, failed, node_down_s, max_behind, during_broken):
    """How likely the run cost an idleness strike. Strikes come from missed activation, proposal,
    commit or reveal duties; three in one epoch ban the validator for that epoch and the next
    (docs; research/idleness-bans found every Bradbury ban on exactly the third strike)."""
    if selectable is False:
        return "none", ["validator was not in the selectable set, so it had no duties to miss"]
    reasons = []
    if failed:
        reasons.append("%d consensus submission(s) failed" % failed)
    if node_down_s >= 15:
        reasons.append("node was down about %d s" % node_down_s)
    if max_behind is not None and max_behind >= 100:
        reasons.append("node fell %d blocks behind" % max_behind)
    if during_broken:
        reasons.append("a 'during' probe failed while the fault was on")
    if reasons:
        return "elevated", reasons + ["check `genlayer staking validator-info` for strikes this epoch"]
    if selectable is None or failed is None:
        return "unknown", ["selectable status or submission metrics could not be read"]
    return "low", ["no failed submissions, no downtime, never far behind"]


# --------------------------------------------------------------------------- rollback outside a run
def rollback_pending(host, st, sweep=False, out=sys.stdout):
    """Run the recorded rollback of an unfinished run. With sweep, also remove anything that
    carries the glv-chaos name: iptables rules, transient units, fill files."""
    n = 0
    active = (host.read_text(os.path.join(st.state_dir, "ACTIVE")) or "").strip()
    if active and re.match(r"^[A-Za-z0-9T._-]+$", active):
        sp = os.path.join(st.state_dir, active, "state.json")
        try:
            state = json.loads(host.read_text(sp) or "")
        except ValueError:
            state = None
        if state:
            print("rolling back run %s (%s)" % (active, state.get("experiment")), file=out)
            for d in state["rollback"]:
                ok, detail = exec_step(host, Step.from_dict(d))
                print("  %s  %s  %s" % ("ok    " if ok else "FAILED", d["desc"], detail), file=out)
                n += 1
            host.run(["systemctl", "stop", "%s.timer" % state.get("deadman_unit", "glv-chaos-deadman-x")])
        host.remove(os.path.join(st.state_dir, "ACTIVE"))
    elif not sweep:
        print("no experiment in progress", file=out)
    if sweep:
        for prog in ("iptables", "ip6tables"):
            if not host.which(prog):
                continue
            for chain in ("INPUT", "OUTPUT"):
                rc, text, _ = host.run([prog, "-S", chain])
                for ln in (text or "").splitlines():
                    if "glv-chaos:" in ln and ln.startswith("-A "):
                        argv = [prog] + ["-D"] + shlex.split(ln)[1:]
                        rc, _, _ = host.run(argv)
                        print("  removed %s rule: %s" % (prog, ln), file=out)
                        n += 1
        rc, text, _ = host.run(["systemctl", "list-units", "--all", "--plain", "--no-legend", "glv-chaos-*"])
        for ln in (text or "").splitlines():
            u = ln.split()[0] if ln.split() else ""
            if re.match(r"^glv-chaos-[A-Za-z0-9T._-]+\.(service|timer)$", u):
                host.run(["systemctl", "stop", u])
                print("  stopped %s" % u, file=out)
                n += 1
        for f in host.listdir(st.install_dir):
            if re.match(r"^glv-chaos-fill-[A-Za-z0-9T._-]+\.bin$", f):
                host.run(["rm", "-f", os.path.join(st.install_dir, f)])
                print("  deleted %s" % f, file=out)
                n += 1
    return n


# --------------------------------------------------------------------------- markdown
def render_markdown(rep):
    e = rep["experiment"]
    r = rep.get("result", {})
    L = ["# Chaos report: %s" % e["name"], "",
         "%s. Fault: **%s** (`%s`). Mode: **%s**. Run `%s`, %s to %s." % (
             e.get("title") or e["name"], e["fault_title"], e["fault"], rep["mode"], rep["run_id"],
             rep.get("started_at"), rep.get("ended_at")), "",
         "## Verdict: %s" % r.get("verdict"), ""]
    if r.get("verdict") in ("DRY_RUN", "REFUSED"):
        L.append(r.get("note", ""))
        if r.get("would_refuse"):
            L.append("")
            L.append("A live run would be refused by: %s." % ", ".join(r["would_refuse"]))
        if r.get("refused_by"):
            L.append("")
            for g in r["refused_by"]:
                L.append("- `%s`: %s" % (g["id"], g["detail"]))
    else:
        rows = [("Time to detect (first kit signal)", _s(r.get("time_to_detect_s"))),
                ("Detected by", ", ".join("%s at %ss" % (k, v) for k, v in sorted(
                    (r.get("detected_by") or {}).items(), key=lambda kv: kv[1])) or "nothing in the kit noticed"),
                ("Harness saw the fault at", _s(r.get("harness_saw_fault_at_s"))),
                ("Time to recover", _s(r.get("time_to_recover_s"))),
                ("Recovered by", r.get("recovered_by") or "not recovered"),
                ("Fault start to steady state", _s(r.get("outage_s"))),
                ("Node down", _s(r.get("node_down_s"))),
                ("Max blocks behind", "not probed" if r.get("max_blocks_behind") is None else str(r["max_blocks_behind"])),
                ("Consensus submissions (failed / total)", "%s / %s" % (
                    _n(r.get("consensus_submissions", {}).get("failed")),
                    _n(r.get("consensus_submissions", {}).get("total")))),
                ("Idleness strike risk", "**%s**: %s" % (r.get("strike_risk", {}).get("level"),
                                                          "; ".join(r.get("strike_risk", {}).get("reasons", []))))]
        L += ["| Measure | Value |", "|---|---|"] + ["| %s | %s |" % (a, b) for a, b in rows] + [""]
        if r.get("aborted"):
            L += ["**Aborted:** %s" % r["aborted"], ""]
        L += ["### Expectations", ""]
        for c in r.get("checks", []):
            L.append("- %s `%s`: %s" % ("PASS" if c["ok"] else "FAIL", c["id"], c["detail"]))
        rb = rep.get("rollback", {})
        L += ["", "### Rollback", "",
              "Ran: %s. Server clean afterwards: **%s** (%s)." % (rb.get("ran"), rb.get("clean"), rb.get("detail")), ""]
        for s in rb.get("steps", []):
            L.append("- %s %s: %s" % ("ok" if s["ok"] else "FAILED", s["step"], s["detail"]))
    L += ["", "## Guards", "", "| Guard | Status | Detail |", "|---|---|---|"]
    for g in rep.get("guards", []):
        st = g["status"] + (" (overridden)" if g.get("overridden") else "")
        L.append("| %s | %s | %s |" % (g["id"], st, g["detail"].replace("|", "/")))
    p = rep.get("plan", {})
    L += ["", "## Commands", "", "Inject:", "", "```"] + p.get("inject", []) + ["```", "", "Rollback:", "", "```"] + \
        p.get("rollback", []) + ["```"]
    if rep.get("timeline"):
        L += ["", "## Timeline", "", "| t (s) | Event | Detail |", "|---:|---|---|"]
        for t in rep["timeline"]:
            L.append("| %s | %s | %s |" % (t["t_s"], t["event"], str(t["detail"]).replace("|", "/")))
    L += ["", "Experiment file `%s`, sha256 `%s`. glv-chaos %s." % (e["file"], e["sha256"][:16], rep["version"]), ""]
    return "\n".join(L)


def _s(v):
    return "n/a" if v is None else "%s s" % v


def _n(v):
    return "not measured" if v is None else str(v)


# --------------------------------------------------------------------------- 429 stub
class _StubHandler(http.server.BaseHTTPRequestHandler):
    status = 429
    count = 0

    def _answer(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(min(n, 1_000_000))     # read and drop: prompts are not kept
        type(self).count += 1
        body = json.dumps({"error": {"message": "glv-chaos stub: simulated %d" % self.status,
                                     "type": "rate_limit_error" if self.status == 429 else "server_error"}}).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Retry-After", "30")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET = _answer

    def log_message(self, fmt, *args):
        # method, path and status only. Headers (which carry the API key) are never logged.
        sys.stdout.write("stub %s %s -> %d (#%d)\n" % (self.command, self.path.split("?")[0][:80], self.status,
                                                       type(self).count))
        sys.stdout.flush()


def make_stub(port, status):
    handler = type("StubHandler", (_StubHandler,), {"status": status, "count": 0})
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)


# --------------------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(prog="glv-chaos", description=__doc__.split("\n\n")[0])
    p.add_argument("--version", action="version", version="glv-chaos " + VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--experiments", default=os.path.join(HERE, "experiments"))
        sp.add_argument("--state-dir", default="/var/lib/glv-chaos")
        sp.add_argument("--install-dir", default="/opt/genlayer")
        sp.add_argument("--config")
        sp.add_argument("--llm-config")
        sp.add_argument("--unit", default="genlayer-node")
        sp.add_argument("--webdriver", default="genlayer-node-webdriver")
        sp.add_argument("--alloy", default="genlayer-node-alloy")
        sp.add_argument("--ops-url", default="http://127.0.0.1:9153")
        sp.add_argument("--rpc-url", default="http://127.0.0.1:9151")
        sp.add_argument("--prom-url", default="http://127.0.0.1:9090")
        sp.add_argument("--chain-rpc", help="chain RPC for epoch reads (default: genlayerchainrpcurl in config.yaml)")
        sp.add_argument("--staking-address", default=CLARKE_STAKING)
        sp.add_argument("--validator-file", default="/root/.gl-validator")
        sp.add_argument("--monitor-state", default="/root/.gl-monitor.state")
        sp.add_argument("--epoch-margin-before", type=int, default=1800, metavar="S",
                        help="room needed before the next epoch can start, on top of the hard limit (default 1800)")
        sp.add_argument("--epoch-margin-after", type=int, default=600, metavar="S",
                        help="minimum time since the epoch started (default 600)")
        sp.add_argument("--failover-threshold", type=int, default=5, metavar="MIN")
        sp.add_argument("--activity-sample", type=int, default=10, metavar="S")

    sp = sub.add_parser("list", help="list the experiments")
    common(sp)
    sp = sub.add_parser("show", help="print one experiment and its commands (no checks)")
    common(sp)
    sp.add_argument("name")
    for name, hlp in (("run", "dry run by default; live only with --i-understand"),
                      ("plan", "the same as run without --i-understand")):
        sp = sub.add_parser(name, help=hlp)
        common(sp)
        sp.add_argument("name", help="the experiment, by its exact name")
        if name == "run":
            sp.add_argument("--i-understand", action="store_true",
                            help="actually inject the fault on this server")
        sp.add_argument("--override", default="", help="comma-separated overridable guards to skip (see README)")
        sp.add_argument("--allow-clock-skew", action="store_true")
        sp.add_argument("--report", help="also write the JSON report here")
        sp.add_argument("--markdown", help="also write the Markdown report here")
    sp = sub.add_parser("rollback", help="undo an unfinished run (panic button)")
    common(sp)
    sp.add_argument("--pending", action="store_true", help="the run recorded in STATE/ACTIVE (default)")
    sp.add_argument("--all", action="store_true", help="also sweep every glv-chaos rule, unit and fill file")
    sp = sub.add_parser("status", help="show whether a run is in progress and the last runs")
    common(sp)
    sp = sub.add_parser("render", help="JSON report to Markdown")
    sp.add_argument("report")
    sp.add_argument("-o", "--output")
    sp = sub.add_parser("stub", help="(internal) local HTTP stub that answers one status code")
    sp.add_argument("--port", type=int, required=True)
    sp.add_argument("--status", type=int, default=429, choices=[429, 500, 503, 529])
    return p


def main(argv=None, host=None, out=None, watcher_fn=failover_watcher_present):
    out = out or sys.stdout
    a = build_parser().parse_args(argv)
    if a.cmd == "render":
        with open(a.report, "r", encoding="utf-8") as fh:
            md = render_markdown(json.load(fh))
        if a.output:
            with open(a.output, "w", encoding="utf-8") as fh:
                fh.write(md)
        else:
            out.write(md)
        return 0
    if a.cmd == "stub":
        srv = make_stub(a.port, a.status)
        print("glv-chaos stub on 127.0.0.1:%d answering %d" % (a.port, a.status), flush=True)
        srv.serve_forever()
        return 0
    st = Settings(a)
    host = host or Host(st.state_dir, st.install_dir)
    if a.cmd == "list":
        for f in experiment_files(a.experiments):
            try:
                e = load_experiment(f)
                print("%-24s %-16s %-6s %s" % (e["name"], e["fault"]["type"], e.get("risk", ""), e.get("title", "")),
                      file=out)
            except Exception as ex:  # noqa: BLE001
                print("%-24s INVALID: %s" % (os.path.basename(f), ex), file=out)
        return 0
    if a.cmd == "status":
        act = (host.read_text(os.path.join(st.state_dir, "ACTIVE")) or "").strip()
        print("in progress: %s" % (act or "none"), file=out)
        for ln in (host.read_text(os.path.join(st.state_dir, "history.jsonl")) or "").splitlines()[-10:]:
            print("  " + ln, file=out)
        return 0
    if a.cmd == "rollback":
        rollback_pending(host, st, sweep=a.all, out=out)
        return 0
    path = os.path.join(a.experiments, a.name + ".yaml")
    if not NAME_RE.match(a.name) or not os.path.isfile(path):
        print("no experiment named %r. `glv-chaos list` shows them." % a.name, file=out)
        return 4
    exp = load_experiment(path)
    live = a.cmd == "run" and a.i_understand
    run_id = "%s-%s" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(host.wall())), exp["name"]) if live else "dryrun"
    flags = {"allow_clock_skew": getattr(a, "allow_clock_skew", False)}
    ctx = Ctx(host, st, exp, flags, run_id)
    fault = FAULTS[exp["fault"]["type"]](exp["fault"]["params"], ctx)
    if a.cmd == "show":
        inj, rb = fault.plan(ctx, live=False)
        print("%s: %s\n\nInject:" % (exp["name"], exp.get("title")), file=out)
        for s in inj:
            print("  " + s.display(), file=out)
        print("Rollback:", file=out)
        for s in rb:
            print("  " + s.display(), file=out)
        return 0
    overrides = {x.strip() for x in (a.override or "").split(",") if x.strip()}
    print("glv-chaos %s  experiment %s  (%s)" % (VERSION, exp["name"], "LIVE" if live else "dry run"), file=out)
    guards = evaluate_guards(ctx, exp, fault, live, overrides, watcher_fn=watcher_fn)
    for g in guards:
        print("  %-8s %-18s %s%s" % (g.status.upper(), g.id, g.detail, "  [overridden]" if g.overridden else ""),
              file=out)
    runner = Runner(ctx, exp, fault, guards, live, report_path=a.report, out=out)
    rep, code = runner.run()
    if not live:
        print("\nInject (not run):", file=out)
        for c in rep["plan"]["inject"]:
            print("  " + c, file=out)
        print("Rollback (not run):", file=out)
        for c in rep["plan"]["rollback"]:
            print("  " + c, file=out)
        bl = rep["result"].get("would_refuse")
        print("\nDRY RUN: nothing was changed. A live run %s." % (
            "would be refused by: " + ", ".join(bl) if bl else "would be allowed now"), file=out)
    else:
        print("\nVerdict: %s" % rep["result"]["verdict"], file=out)
    if a.markdown:
        host.write_text(a.markdown, render_markdown(rep), mode=0o644)
    return code


if __name__ == "__main__":
    sys.exit(main())
