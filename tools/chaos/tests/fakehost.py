"""A pretend validator host for glv-chaos tests.

It simulates the parts of a kit install the harness touches: Docker (the webdriver
container, restart policy, pause, health), systemd (the node unit, transient units, the
dead-man timer), iptables/ip6tables rule lists, tc qdiscs and filters, df and files, the
system clock and NTP, the kit's watchdog and gl-monitor cron jobs, the node's /health,
/metrics and RPC, the chain RPC's staking contract, Prometheus alerts and glv-doctor.

Time is virtual: Host.sleep() advances it and runs the world's periodic behaviour, so a
ten-minute experiment runs in milliseconds. Commands still go through the real safety
gate (Host.run calls check_argv before _exec), so every command the harness would run on
a server is checked and recorded in self.log.
"""
import email.utils
import json
import re
import shlex

import glv_chaos as gc

VALIDATOR = "0x" + "ab" * 20
SECRET = "sk-or-v1-THIS-KEY-MUST-NEVER-APPEAR-ANYWHERE"
TRUE_WALL0 = 1_800_000_000.0
CHAIN = "https://rpc.testnet-chain.genlayer.com/"

CONFIG = """\
rollup:
  genlayerchainrpcurl: https://rpc.testnet-chain.genlayer.com/
  genlayerchainwebsocketurl: wss://rpc.testnet-chain.genlayer.com/
  provider: conduit
node:
  mode: validator
  rpc:
    port: 9151
  ops:
    port: 9153
genvm:
  root_dir: ./opt/genvm/current
  permits: 32
  sync_permits: 256
"""

LLM_TWO = """\
lua_script_path: ${exeDir}/../config/genvm-llm-default.lua
backends:
  openrouter:
    enabled: true
    host: https://openrouter.ai/api
    provider: openai-compatible
    key: ${ENV[OPENROUTERKEY]}
    models:
      deepseek/deepseek-v3.2: {supports_json: true}
  heurist:
    enabled: true
    host: https://llm-gateway.heurist.xyz
    provider: openai-compatible
    key: ${ENV[HEURISTKEY]}
    models:
      meta-llama/llama-3.3-70b-instruct: {supports_json: true}
"""
LLM_ONE = "\n".join(LLM_TWO.splitlines()[:9]) + "\n"
LLM_LITERAL = LLM_TWO.replace("${ENV[HEURISTKEY]}", SECRET)

DNS = {
    "openrouter.ai": ["104.18.2.115", "2606:4700::6812:273"],
    "llm-gateway.heurist.xyz": ["3.33.1.10"],
    "rpc.testnet-chain.genlayer.com": ["34.149.10.20"],
    "ntfy.sh": ["159.203.148.75"],
}
INSTALL = "/opt/genlayer"
LLM_PATH = INSTALL + "/current/opt/genvm/current/config/genvm-module-llm.yaml"
CFG_PATH = INSTALL + "/current/configs/node/config.yaml"
GB = 1024 ** 3


def words(*vals):
    return "0x" + "".join("%064x" % v for v in vals)


class FakeHost(gc.Host):
    def __init__(self, state_dir="/var/lib/glv-chaos", llm=LLM_TWO, **beh):
        super().__init__(state_dir, INSTALL)
        self.t = 0.0                      # virtual monotonic seconds
        self.clock_offset = 0.0           # system clock minus true time
        self.ntp = "yes"
        self.ntp_fixes_clock = False      # set-ntp true alone does not fix the clock (worst case)
        self.root = True
        self.ssh_client = ""
        self.files = {CFG_PATH: CONFIG.encode(), LLM_PATH: llm.encode(),
                      "/root/.gl-validator": (VALIDATOR + "\n").encode(),
                      INSTALL + "/node.env": ("OPENROUTERKEY=%s\n" % SECRET).encode(),
                      "/root/.gl-monitor.state": b"node=up\nstake=42000\n"}
        self.dirs = {state_dir, INSTALL}
        self.programs = {"docker", "systemctl", "systemd-run", "journalctl", "iptables", "ip6tables", "tc", "ip",
                         "df", "fallocate", "rm", "cp", "kill", "timedatectl", "date", "stress-ng"}
        # behaviour switches
        b = dict(restart_policy=True, watchdog=True, watchdog_restarts_paused=True, stopped_health="unhealthy",
                 pause_unhealthy_after=90, node_start_s=20, behind_after_restart=40, prometheus=True,
                 round_active=False, permits_free=32, selectable=True, epoch=3, epoch_start_ago=5 * 3600,
                 epoch_min=86400, epoch_end=0, chain_up=True, systemd_run_ok=True, fail_rollback_cmd=None,
                 raise_on_probe_at=None, gl_monitor=True, chain_403_agents=(), cli=False, cli_text=None)
        b.update(beh)
        self.b = b
        self.wd = {"exists": True, "status": "running", "paused": False, "health": "healthy", "restarts": 0,
                   "started": "2026-12-01T00:00:00Z", "pid": 4242, "paused_since": None, "crashed_at": None}
        self.node = {"state": "active", "enabled": "enabled", "nrestarts": 0, "up_at": 0.0, "last_log": 0.0,
                     "behind": 0, "submits_ok": 100, "submits_bad": 0, "execs": 500}
        self.transient = {}               # unit -> dict
        self.ipt = {"iptables": {"INPUT": [], "OUTPUT": []}, "ip6tables": {"INPUT": [], "OUTPUT": []}}
        self.tc = {"eth0": {"root": "fq_codel", "children": [], "filters": []}}
        self.disk = {"size": 160 * GB, "used": 60 * GB}
        self.journal = []                 # (true time, tag, message)
        self.alert_since = {}
        self.next_watchdog = 300.0
        self.next_monitor = 300.0
        self.deadman_fired = []
        self.stub_status = None
        self.llm_bad_calls = 0
        self.chain_agents_seen = []
        if self.b["cli"]:
            self.programs.add("genlayer")

    # ------------------------------------------------------------------ time
    def true_wall(self):
        return TRUE_WALL0 + self.t

    def wall(self):
        return self.true_wall() + self.clock_offset

    def mono(self):
        return self.t

    def boottime(self):
        return 1000.0 + self.t

    def sleep(self, s):
        end = self.t + max(0.0, s)
        while self.t < end:
            self.t = min(end, self.t + 1.0)
            self.tick()

    def euid(self):
        return 0 if self.root else 1000

    def env(self, name):
        return self.ssh_client if name == "SSH_CLIENT" else ""

    def which(self, prog):
        return prog in self.programs

    # ------------------------------------------------------------------ world
    def tick(self):
        t = self.t
        w = self.wd
        if w["exists"] and w["status"] == "exited" and w["crashed_at"] is not None and self.b["restart_policy"] \
                and t - w["crashed_at"] >= 1:
            self._wd_start(restart=True)
        if w["paused"] and w["paused_since"] is not None and t - w["paused_since"] >= self.b["pause_unhealthy_after"]:
            w["health"] = "unhealthy"
        if self.b["watchdog"] and t >= self.next_watchdog:
            self.next_watchdog += 300
            s = self._health_status()
            if s in ("unhealthy", ""):
                self.journal.append((self.true_wall(), "gl-watchdog",
                                     "webdriver status=%s, restarting" % (s or "missing")))
                if w["exists"] and (not w["paused"] or self.b["watchdog_restarts_paused"]):
                    w["paused"] = False
                    self._wd_start(restart=True)
        n = self.node
        if n["state"] == "activating" and t >= n["up_at"]:
            n["state"] = "active"
        if n["state"] == "active":
            n["last_log"] = self.true_wall()
            if int(t) % 10 == 0 and n["behind"] > 0:
                n["behind"] = max(0, n["behind"] - 10)
            if self.b["round_active"] and int(t) % 30 == 0:
                self._llm_round()
        if self.b["gl_monitor"] and t >= self.next_monitor:
            self.next_monitor += 300
            self.files["/root/.gl-monitor.state"] = ("node=%s\n" % ("up" if n["state"] == "active" else "down")).encode()
        for u, d in list(self.transient.items()):
            if d.get("on_active") is not None and d["active"] and t - d["armed"] >= d["on_active"]:
                d["active"] = False
                self._fire_deadman(d)
            if d.get("runtime_max") is not None and d["active"] and t - d["armed"] >= d["runtime_max"]:
                d["active"] = False
        for name, cond in self._alert_conditions().items():
            if cond:
                self.alert_since.setdefault(name, t)
            else:
                self.alert_since.pop(name, None)

    def _llm_round(self):
        n = self.node
        n["execs"] += 1
        blocked = self._provider_blocked("openrouter.ai") or self.stub_status
        llm = self.files.get(LLM_PATH, b"").decode()
        has_fallback = "heurist" in llm
        if blocked and not has_fallback:
            n["submits_bad"] += 1
            self.llm_bad_calls += 1
        else:
            n["submits_ok"] += 1

    def _fire_deadman(self, d):
        """What systemd would do: run the script. The script's steps are the recorded rollback steps;
        tests of the real bash script live in test_shell.py."""
        self.deadman_fired.append(d["unit"])
        state = json.loads(self.files[d["script"].rsplit("/", 1)[0] + "/state.json"].decode())
        for s in state["rollback"]:
            gc.exec_step(self, gc.Step.from_dict(s))
        active = self.state_dir + "/ACTIVE"
        if self.files.get(active, b"").decode().strip() == state["run_id"]:
            del self.files[active]

    def _alert_conditions(self):
        w = self.wd
        free_pct = 100.0 * self._avail() / self.disk["size"]
        return {
            "WebdriverContainerMissing": not w["exists"] or w["status"] != "running",
            "HostDiskSpaceCritical": free_pct < 10,
            "HostClockNotSynchronised": self.ntp != "yes",
        }

    FOR = {"WebdriverContainerMissing": 300, "HostDiskSpaceCritical": 300, "HostClockNotSynchronised": 600}

    def _avail(self):
        return self.disk["size"] - self.disk["used"] - sum(
            v for k, v in self.files.items() if isinstance(v, int))

    def _health_status(self):
        w = self.wd
        if not w["exists"]:
            return ""
        if w["status"] != "running":
            return self.b["stopped_health"]
        return w["health"]

    def _wd_start(self, restart=False):
        w = self.wd
        w.update(status="running", paused=False, health="healthy", crashed_at=None, paused_since=None,
                 pid=w["pid"] + 1, started="2026-12-01T00:%02d:%02dZ" % ((int(self.t) // 60) % 60, int(self.t) % 60))
        if restart:
            w["restarts"] += 1

    def _provider_blocked(self, host):
        ips = DNS.get(host, [])
        rules = self.ipt["iptables"]["OUTPUT"] + self.ipt["ip6tables"]["OUTPUT"]
        return bool(ips) and all(any((" -d %s " % ip) in (" %s " % r) and "REJECT" in r for r in rules) for ip in ips)

    def _netem_delay(self, url):
        host = gc.url_host(url)
        ips = DNS.get(host, [])
        q = self.tc["eth0"]
        if q["root"] != "prio" or not q["children"]:
            return 0.0
        if not any(any(ip + "/" in f for f in q["filters"]) for ip in ips):
            return 0.0
        m = re.search(r"delay (\d+)ms", " ".join(q["children"]))
        return int(m.group(1)) / 1000.0 if m else 0.0

    # ------------------------------------------------------------------ files
    def exists(self, path):
        return path in self.files or path in self.dirs

    def read_text(self, path):
        gc.check_path_read(path)
        v = self.files.get(path)
        return v.decode() if isinstance(v, bytes) else None

    def read_bytes(self, path):
        gc.check_path_read(path)
        v = self.files.get(path)
        if not isinstance(v, bytes):
            raise OSError("no such file")
        return v

    def write_text(self, path, text, mode=0o600):
        gc.check_path_read(path)
        self.files[path] = text.encode()

    def remove(self, path):
        self.files.pop(path, None)

    def makedirs(self, path):
        self.dirs.add(path)

    def listdir(self, path):
        pre = path.rstrip("/") + "/"
        return sorted({k[len(pre):].split("/")[0] for k in self.files if k.startswith(pre)})

    # ------------------------------------------------------------------ network
    def resolve(self, hostname):
        return list(DNS.get(hostname, []))

    def tcp_open(self, hostname, port, timeout=3):
        if hostname in ("127.0.0.1", "localhost"):
            return False
        return not self._provider_blocked(hostname)

    def http(self, url, body=None, timeout=4, method=None, headers=None, source_ip=None):
        if self.b["raise_on_probe_at"] is not None and self.t >= self.b["raise_on_probe_at"]:
            raise RuntimeError("simulated harness bug")
        n_up = self.node["state"] == "active"
        if url.startswith("http://127.0.0.1:9153") or (source_ip and ":9153" in url):
            if not n_up:
                return None, "connection refused", {}
            if source_ip and any("-s 172.16.0.0/12" in r and "--dport 9153" in r and "DROP" in r
                                 for r in self.ipt["iptables"]["INPUT"]):
                return None, "timed out", {}
            if url.endswith("/health"):
                return 200, "ok", {}
            return 200, self.metrics(), {}
        if url.startswith("http://127.0.0.1:9151"):
            if not n_up:
                return None, "connection refused", {}
            m = body.get("method")
            res = {"eth_chainId": "0x107d", "gen_syncing": {"blocksBehind": self.node["behind"]}}.get(m)
            return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": res}), {}
        if url.startswith("http://127.0.0.1:9090"):
            if not self.b["prometheus"]:
                return None, "connection refused", {}
            al = [{"labels": {"alertname": k}, "state": "firing" if self.t - v >= self.FOR.get(k, 0) else "pending"}
                  for k, v in self.alert_since.items()]
            return 200, json.dumps({"status": "success", "data": {"alerts": al}}), {}
        if url == CHAIN or url.rstrip("/") == CHAIN.rstrip("/"):
            if not self.b["chain_up"]:
                return None, "unreachable", {}
            ua = (headers or {}).get("User-Agent", gc.USER_AGENT)
            self.chain_agents_seen.append(ua)
            if "*" in self.b["chain_403_agents"] or ua in self.b["chain_403_agents"]:
                return 403, "error code: 1010", {}
            self.t += self._netem_delay(url)
            hdr = {"Date": email.utils.formatdate(self.true_wall(), usegmt=True)}
            if body.get("method") == "eth_chainId":
                return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": "0x107d"}), hdr
            if body.get("method") == "eth_call":
                return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": self.eth_call(body["params"][0])}), hdr
        return None, "no route", {}

    def eth_call(self, call):
        assert call["to"].lower() == gc.CLARKE_STAKING.lower()
        sel = call["data"][:10]
        b = self.b
        start = int(self.true_wall() - b["epoch_start_ago"])
        table = {gc.selector("epoch()"): words(b["epoch"]),
                 gc.selector("epochMinDuration()"): words(b["epoch_min"]),
                 gc.selector("epochZeroMinDuration()"): words(1209600),
                 gc.selector("epochEven()" if b["epoch"] % 2 == 0 else "epochOdd()"):
                     words(start, b["epoch_end"], 0, 0, 0, 0, 0, 0, 0, 0, 0),
                 gc.selector("epochOdd()" if b["epoch"] % 2 == 0 else "epochEven()"):
                     words(start - 86400, start, 0, 0, 0, 0, 0, 0, 0, 0, 0)}
        vals = [int("cd" * 20, 16)] + ([int(VALIDATOR, 16)] if b["selectable"] else []) + [int("ef" * 20, 16)]
        table[gc.selector("selectableValidators()")] = words(32, len(vals), *vals)
        return table[sel]

    def metrics(self):
        n = self.node
        free = self.b["permits_free"]
        return ("# HELP genlayer_node_blocks_behind x\n"
                "genlayer_node_blocks_behind %d\n"
                "genlayer_node_genvm_permits_current %d\n"
                "genlayer_node_genvm_executions_total %d\n"
                'genlayer_node_consensus_submit_total{outcome="success",kind="commit"} %d\n'
                'genlayer_node_consensus_submit_total{outcome="timeout",kind="commit"} %d\n'
                % (n["behind"], free, n["execs"], n["submits_ok"], n["submits_bad"]))

    # ------------------------------------------------------------------ commands
    def _exec(self, argv, timeout, input_text):
        if self.b["fail_rollback_cmd"] and argv[:len(self.b["fail_rollback_cmd"])] == self.b["fail_rollback_cmd"]:
            return 1, "", "simulated failure"
        p = argv[0]
        fn = getattr(self, "_c_" + p.replace("-", "_").replace("/", "_").replace(".", "_"), None)
        if p.endswith("python3") or p == gc.sys.executable:
            fn = self._c_python
        if not fn:
            return 127, "", "not simulated: %s" % p
        return fn(argv[1:])

    def _c_systemctl(self, a):
        verb = a[0]
        if verb == "is-active":
            u = a[1]
            if u in ("genlayer-node", "genlayer-node.service"):
                return (0 if self.node["state"] == "active" else 3), self.node["state"] + "\n", ""
            d = self.transient.get(u.rsplit(".", 1)[0])
            return (0, "active\n", "") if d and d["active"] else (3, "inactive\n", "")
        if verb == "is-enabled":
            return 0, self.node["enabled"] + "\n", ""
        if verb == "show":
            return 0, "%d\n" % self.node["nrestarts"], ""
        if verb in ("restart", "start"):
            u = a[1]
            if self.node["enabled"] == "masked":
                return 1, "", "Unit genlayer-node.service is masked."
            if verb == "start" and self.node["state"] == "active":
                return 0, "", ""
            self.node.update(state="activating", up_at=self.t + self.b["node_start_s"],
                             behind=self.b["behind_after_restart"])
            return 0, "", ""
        if verb == "stop":
            base = a[1].rsplit(".", 1)[0]
            d = self.transient.get(base)
            if d:
                d["active"] = False
                if d.get("stub"):
                    self.stub_status = None
                return 0, "", ""
            if a[1].startswith("genlayer-node"):
                self.node["state"] = "inactive"
                return 0, "", ""
            return 5, "", "Unit %s not loaded." % a[1]
        if verb == "list-units":
            out = "".join("%s.%s loaded %s\n" % (u, "timer" if d.get("on_active") else "service",
                                                  "active" if d["active"] else "inactive")
                          for u, d in self.transient.items() if d["active"])
            return 0, out, ""
        return 1, "", "unsupported systemctl %s" % verb

    def _c_systemd_run(self, a):
        if not self.b["systemd_run_ok"]:
            return 1, "", "Failed to start transient timer unit"
        opts, inner = a[:a.index("--")], a[a.index("--") + 1:]
        unit = next(o.split("=", 1)[1] for o in opts if o.startswith("--unit="))
        d = {"unit": unit, "armed": self.t, "active": True, "argv": inner, "on_active": None, "runtime_max": None}
        for i, o in enumerate(opts):
            if o.startswith("--on-active="):
                d["on_active"] = int(o.split("=", 1)[1].rstrip("s"))
                d["script"] = inner[1]
            if o == "-p" and opts[i + 1].startswith("RuntimeMaxSec="):
                d["runtime_max"] = int(opts[i + 1].split("=", 1)[1])
        if inner and inner[-2:-1] == ["--status"]:
            d["stub"] = True
            self.stub_status = int(inner[-1])
        self.transient[unit] = d
        return 0, "Running as unit: %s\n" % unit, ""

    def _c_docker(self, a):
        w = self.wd
        if a[0] == "inspect":
            if not w["exists"]:
                return 1, "", "Error: No such object"
            fmt = a[2]
            if fmt == "{{.Id}}":
                return 0, "abc123\n", ""
            health = self._health_status() or "none"
            return 0, "%s|%s|%s|%d|%s|%d\n" % (w["status"], "true" if w["paused"] else "false", health,
                                               w["restarts"], w["started"], w["pid"] if w["status"] == "running" else 0), ""
        if a[0] == "stop":
            if not w["exists"]:
                return 1, "", "No such container"
            w.update(status="exited", paused=False, crashed_at=None)
            return 0, "", ""
        if a[0] == "start":
            if not w["exists"]:
                return 1, "", "No such container"
            if w["paused"]:
                return 1, "", "cannot start a paused container, try unpause instead"
            if w["status"] != "running":
                self._wd_start()
            return 0, "", ""
        if a[0] == "pause":
            if w["status"] != "running" or w["paused"]:
                return 1, "", "not running"
            w.update(paused=True, paused_since=self.t)
            return 0, "", ""
        if a[0] == "unpause":
            if not w["paused"]:
                return 1, "", "Container is not paused"
            w.update(paused=False, paused_since=None, health="healthy")
            return 0, "", ""
        if a[0] == "compose":
            w["exists"] = True
            if w["status"] != "running":
                self._wd_start()
            return 0, "", ""
        return 1, "", "unsupported docker %s" % a[0]

    def _c_kill(self, a):
        pid = int(a[-1])
        if self.wd["status"] == "running" and pid == self.wd["pid"]:
            self.wd.update(status="exited", crashed_at=self.t, health="unhealthy")
            return 0, "", ""
        return 1, "", "No such process"

    def _c_journalctl(self, a):
        if "-u" in a:
            return 0, "%.6f fakehost genlayernode[100]: INFO tick\n" % (self.node["last_log"] + self.clock_offset), ""
        if "-t" in a:
            since = float(a[a.index("--since") + 1].lstrip("@"))
            lines = [m for (tw, tag, m) in self.journal if tag == a[a.index("-t") + 1] and tw + self.clock_offset >= since]
            return 0, "".join(x + "\n" for x in lines), ""
        return 1, "", ""

    def _ipt(self, prog, a):
        tbl = self.ipt[prog]
        op, chain = a[0], a[1]
        if op == "-S":
            return 0, "-P %s ACCEPT\n" % chain + "".join("-A %s %s\n" % (chain, r) for r in tbl[chain]), ""
        if op == "-I":
            rule = " ".join(shlex.quote(x) for x in a[3:])
            tbl[chain].insert(0, rule)
            return 0, "", ""
        if op == "-D":
            rule = " ".join(shlex.quote(x) for x in a[2:])
            if rule in tbl[chain]:
                tbl[chain].remove(rule)
                return 0, "", ""
            return 1, "", "Bad rule (does a matching rule exist in that chain?)."
        return 2, "", "unsupported"

    def _c_iptables(self, a):
        return self._ipt("iptables", a)

    def _c_ip6tables(self, a):
        return self._ipt("ip6tables", a)

    def _c_tc(self, a):
        q = self.tc.setdefault(a[3] if a[0] == "qdisc" and a[1] == "show" else a[a.index("dev") + 1],
                               {"root": "fq_codel", "children": [], "filters": []})
        if a[:2] == ["qdisc", "show"]:
            if q["root"] == "prio":
                return 0, "qdisc prio 1: root refcnt 2 bands 4\n" + "".join(
                    "qdisc netem 40: parent 1:4 limit 1000 %s\n" % c for c in q["children"]), ""
            return 0, "qdisc %s 0: root refcnt 2\n" % q["root"], ""
        if a[:2] == ["qdisc", "add"]:
            if "root" in a:
                if q["root"] == "prio":
                    return 2, "", "Exclusivity flag on, cannot modify."
                q["orig"], q["root"] = q["root"], "prio"
            else:
                if q["root"] != "prio":
                    return 2, "", "parent not found"
                q["children"].append(" ".join(a[a.index("netem") + 1:]))
            return 0, "", ""
        if a[:2] == ["qdisc", "del"]:
            if q["root"] != "prio":
                return 2, "", "Cannot delete qdisc with handle of zero."
            q.update(root=q.pop("orig", "fq_codel"), children=[], filters=[])
            return 0, "", ""
        if a[:2] == ["filter", "add"]:
            if q["root"] != "prio":
                return 2, "", "parent not found"
            q["filters"].append(" ".join(a))
            return 0, "", ""
        return 2, "", "unsupported tc"

    def _c_ip(self, a):
        if a[:3] == ["-o", "route", "get"]:
            return 0, "%s via 10.0.0.1 dev eth0 src 10.0.0.5 uid 0\n" % a[3], ""
        if a[:4] == ["-o", "-4", "addr", "show"]:
            return 0, "4: docker0    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0\n", ""
        return 1, "", ""

    def _c_df(self, a):
        return 0, "1B-blocks Avail Mounted on\n%d %d /\n" % (self.disk["size"], self._avail()), ""

    def _c_fallocate(self, a):
        n, path = int(a[1]), a[2]
        if n > self._avail():
            return 1, "", "No space left on device"
        self.files[path] = n
        return 0, "", ""

    def _c_rm(self, a):
        for p in a[1:]:
            self.files.pop(p, None)
        return 0, "", ""

    def _c_cp(self, a):
        src, dst = a[-2], a[-1]
        if src not in self.files:
            return 1, "", "No such file"
        self.files[dst] = self.files[src]
        return 0, "", ""

    def _c_timedatectl(self, a):
        if a[0] == "show":
            return 0, self.ntp + "\n", ""
        if a[:1] == ["set-ntp"]:
            self.ntp = "yes" if a[1] == "true" else "no"
            if self.ntp == "yes" and self.ntp_fixes_clock:
                self.clock_offset = 0.0
            return 0, "", ""
        return 1, "", ""

    def _c_date(self, a):
        x = float(a[-1].lstrip("@"))
        self.clock_offset = x - self.true_wall()
        return 0, "", ""

    def _c_python(self, a):
        if a[0].endswith("glv_doctor.py"):
            checks = [
                {"id": "webdriver.health", "status": "pass" if self._health_status() == "healthy" and not self.wd["paused"]
                 else "fail"},
                {"id": "host.disk", "status": "fail" if 100.0 * self._avail() / self.disk["size"] < 10 else "pass"},
                {"id": "host.clock", "status": "pass" if self.ntp == "yes" else "warn"},
                {"id": "mon.metrics_path", "status": "pass"},     # the doctor reads ufw, not raw iptables
            ]
            return 0, json.dumps({"tool": "glv-doctor", "checks": checks}), ""
        return 1, "", ""

    def _c_genlayer(self, a):
        """genlayer CLI 0.40.3 output formats (src/commands/staking/stakingInfo.ts)."""
        if a[1] == "epoch-info":
            if self.b["cli_text"] is not None:
                return 0, self.b["cli_text"], ""
            b = self.b

            def fmt(sec):
                h, m = int(sec // 3600), int(sec % 3600 // 60)
                return "%dd %dh %dm" % (h // 24, h % 24, m) if h > 24 else "%dh %dm" % (h, m)
            until = b["epoch_min"] - b["epoch_start_ago"]
            nxt = "in " + fmt(until) if until > 0 else ("Next epoch started" if b["epoch_end"] else "N/A")
            return 0, ("\n  Current Epoch: %d (started %s ago)\n  Next Epoch:    %s\n  Active Validators: 2\n"
                       "  Weight:        0\n" % (b["epoch"], fmt(b["epoch_start_ago"]), nxt)), "- Epoch info\n"
        if a[1] == "active-validators":
            vals = ["0x" + "cd" * 20] + ([VALIDATOR] if self.b["selectable"] else [])
            return 0, "{\n  count: %d,\n  validators: [ %s ]\n}\n" % (
                len(vals), ", ".join("'%s'" % v for v in vals)), "- Active validators retrieved\n"
        return 1, "", "unknown command"

    def command_lines(self):
        return [" ".join(argv) for argv, _ in self.log]
