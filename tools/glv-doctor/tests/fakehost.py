"""A pretend validator host. Every command, file and URL the doctor may touch is
answered from the tables below, so the tests need no Docker, systemd or ufw."""
import json

import glv_doctor as d

SECRET = "sk-or-v1-THIS-VALUE-MUST-NEVER-APPEAR"
NOW = 1_800_000_000

CONFIG = """\
rollup:
  genlayerchainrpcurl: https://rpc.testnet-chain.genlayer.com/
  provider: conduit
consensus:
  chainid: '4221'
node:
  mode: validator
  admin:
    port: 9155
  rpc:
    port: 9151
  ops:
    port: 9153
    endpoints:
      metrics: true
      health: true
  network: clarke
"""
SS = """\
LISTEN 0 4096 0.0.0.0:22 0.0.0.0:*
LISTEN 0 4096 127.0.0.1:4444 0.0.0.0:*
LISTEN 0 4096 127.0.0.1:3999 0.0.0.0:*
LISTEN 0 4096 *:9151 *:*
LISTEN 0 4096 *:9153 *:*
LISTEN 0 4096 *:9155 *:*
"""
UFW_HEAD = """\
Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), deny (routed)
New profiles: skip

To                         Action      From
--                         ------      ----
22/tcp (OpenSSH)           ALLOW IN    Anywhere
"""
UFW_SSH_ONLY = UFW_HEAD + "22/tcp (OpenSSH (v6))      ALLOW IN    Anywhere (v6)\n"
UFW_FIXED = UFW_HEAD + "9153/tcp                   ALLOW IN    172.16.0.0/12\n"
UFW_INACTIVE = "Status: inactive\n"
METRICS = """\
# HELP genlayer_node_info Node build info
genlayer_node_info{version="v0.6.1",network="clarke"} 1
genlayer_node_blocks_behind 0
genlayer_node_synced 1
genlayer_node_uptime_seconds{component="node"} 86400
"""
MEMINFO = ("MemTotal:       16000000 kB\nMemAvailable:    9000000 kB\n"
           "SwapTotal:      16777212 kB\nSwapFree:       16000000 kB\n")
GB = 1024 ** 3


class FakeHost(d.Host):
    """Healthy kit-installed validator by default. Tests change single fields."""

    def __init__(self):
        self.calls = []          # every command the doctor asked for
        self.reads = []          # every file it loaded
        self.urls = []
        self.root = True
        self.cores = 8
        self.disk_total, self.disk_free = 160 * GB, 100 * GB
        self.node_active = "active"
        self.restarts = "0"
        self.last_log_age = 20
        self.ntp = "yes"
        self.ss = SS
        self.ufw_out = UFW_FIXED         # None = ufw not installed
        self.docker_version = "27.3.1"   # None = docker not installed
        self.containers = {d.WEBDRIVER: "running|healthy|yeagerai/genlayer-genvm-webdriver:0.0.12|172.18.0.2 "}
        self.alloy_ports = "12345/tcp -> 127.0.0.1:12345\n"
        self.alloy_logs = ""
        self.files = {"/etc/os-release": 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\n',
                      "/proc/meminfo": MEMINFO, "/proc/loadavg": "0.80 0.70 0.60 1/300 999\n",
                      "/opt/genlayer/VERSION": "v0.6.1\n",
                      "/opt/genlayer/current/configs/node/config.yaml": CONFIG}
        self.stats = {"/opt/genlayer/node.env": (0o600, 300), "/root/.ntfy_topic": (0o600, 30),
                      "/etc/cron.d/gl-monitor": (0o600, 40),
                      "/etc/cron.d/gl-webdriver-watchdog": (0o600, 40),
                      "/etc/systemd/system/genlayer-node.service": (0o644, 300)}
        # What the env file "contains". Only the fake grep looks at it.
        self.env_lines = ["OPENROUTERKEY=" + SECRET, d.RPC_KEY_NAME + "=" + SECRET,
                          d.PASSWORD_NAME + "=" + SECRET]
        self.chain_id = "0x107d"
        self.blocks_behind = 0
        self.health_status = 200
        self.metrics_status, self.metrics_text = 200, METRICS
        self.upstream_ok = True
        self.upstream_date_offset = 0
        self.tags = ["latest", "v0.6.1", "v0.6.0", "sha256-abc.sig"]

    # --- commands ---
    def run(self, argv, timeout=15):
        if not any(tuple(argv[:len(a)]) == a for a in d.ALLOWED_COMMANDS):
            raise d.Refused(argv[0])
        self.calls.append(list(argv))
        a = argv
        if a[0] == "uname":
            return 0, "x86_64\n"
        if a[0] == "docker":
            if self.docker_version is None:
                return 127, ""
            if a[1] == "version":
                return (0, self.docker_version + "\n") if self.docker_version else (1, "")
            if a[1] == "inspect":
                c = self.containers.get(a[-1])
                return (0, c + "\n") if c else (1, "")
            if a[1] == "port":
                return 0, self.alloy_ports
            if a[1] == "logs":
                return 0, self.alloy_logs
        if a[0] == "systemctl":
            if a[1] == "is-active":
                return (0 if self.node_active == "active" else 3), self.node_active + "\n"
            return 0, self.restarts + "\n"
        if a[0] == "journalctl":
            return 0, "%d.123456 host genlayernode[1]: (log text is not used)\n" % (NOW - self.last_log_age)
        if a[0] == "timedatectl":
            return (0, self.ntp + "\n") if self.ntp else (127, "")
        if a[0] == "ss":
            return (0, self.ss) if self.ss is not None else (127, "")
        if a[0] == "ufw":
            if self.ufw_out is None:
                return 127, ""
            return (0, self.ufw_out) if self.root else (1, "")
        if a[0] == "grep":
            names = a[3].split("(", 2)[2].split(")")[0].split("|")
            n = sum(1 for ln in self.env_lines if ln.split("=")[0] in names and ln.split("=", 1)[1])
            return (0 if n else 1), "%d\n" % n
        raise AssertionError("fake host has no answer for %r" % (argv,))

    # --- files ---
    def read_text(self, path, limit=65536):
        if any(p in path.lower() for p in d.SECRET_PATH_PARTS):
            raise d.Refused(path)
        self.reads.append(path)
        return self.files.get(path)

    def stat(self, path):
        return self.stats.get(path)

    def readlink(self, path):
        return None

    # --- network ---
    def http(self, url, body=None, timeout=6):
        self.urls.append(url)
        if "hub.docker.com" in url:
            if self.tags is None:
                return None, "URLError", {}
            return 200, json.dumps({"results": [{"name": t} for t in self.tags]}), {}
        if url.startswith("https://"):
            if not self.upstream_ok:
                return None, "URLError", {}
            import email.utils
            hdr = {"Date": email.utils.formatdate(NOW - self.upstream_date_offset, usegmt=True)}
            return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": "0x107d"}), hdr
        if url.endswith("/health"):
            return self.health_status, "", {}
        if url.endswith("/metrics"):
            return self.metrics_status, self.metrics_text, {}
        if ":9151" in url:
            if self.chain_id is None:
                return None, "URLError", {}
            if body["method"] == "eth_chainId" and self.chain_id == "ERROR":
                return 200, json.dumps({"error": {"code": -32601, "message": "method not found"}}), {}
            if body["method"] == "eth_chainId":
                return 200, json.dumps({"result": self.chain_id}), {}
            if body["method"] == "gen_syncing":
                return 200, json.dumps({"result": {"syncedBlock": "0x1", "latestBlock": "0x1",
                                                   "blocksBehind": self.blocks_behind}}), {}
        raise AssertionError("fake host has no answer for %s" % url)

    def cpu_count(self):
        return self.cores

    def disk(self, path):
        return self.disk_total, self.disk_free

    def is_root(self):
        return self.root

    def now(self):
        return NOW

    def python_version(self):
        return (3, 12, 3)


def with_alloy(host, ip="172.18.0.3"):
    host.containers[d.ALLOY] = "running|healthy|grafana/alloy:v1.22.0|%s " % ip
    return host
