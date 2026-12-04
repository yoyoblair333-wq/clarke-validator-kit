"""Checks for the monitoring pack. Run: python3 -m pytest   (from tools/monitoring-pack)

promtool and blackbox_exporter are looked for in ./.tools (scripts/get-tools.sh puts
them there), then on PATH. Tests that need a missing tool are skipped and say so.
"""
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULE_FILES = ["prometheus/rules/host.rules.yml", "prometheus/rules/genlayer-node.rules.yml"]
TEST_FILES = ["prometheus/tests/host.test.yml", "prometheus/tests/genlayer-node.test.yml"]
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_metric_names  # noqa: E402


def path(rel):
    return os.path.join(ROOT, rel)


def load_yaml(rel):
    with open(path(rel)) as fh:
        return yaml.safe_load(fh)


def tool(name):
    local = path(".tools/" + name)
    found = local if os.path.exists(local) else shutil.which(name)
    if not found:
        pytest.skip("%s not found; run scripts/get-tools.sh" % name)
    return found


def all_alerts():
    out = []
    for rf in RULE_FILES:
        for g in load_yaml(rf)["groups"]:
            out += [dict(r, _file=rf) for r in g["rules"]]
    return out


def dashboard():
    with open(path("grafana/genlayer-validator.json")) as fh:
        return json.load(fh)


def dashboard_exprs():
    return [(p["title"], t["expr"]) for p in dashboard()["panels"] if p["type"] != "row"
            for t in p["targets"]]


REGISTRY = json.load(open(path("metrics.json")))["metrics"]
KEYWORDS = {"and", "or", "unless", "by", "without", "on", "ignoring", "group_left", "group_right",
            "bool", "offset", "inf", "nan"}


def metric_names(expr):
    """Metric names in a PromQL expression (good enough for this pack's queries)."""
    e = re.sub(r'"[^"]*"', '""', expr)                              # string contents
    e = re.sub(r"\$__\w+|\$\w+", "5m", e)                           # Grafana variables
    e = re.sub(r"\{[^}]*\}", "", e)                                 # label matchers
    e = re.sub(r"\[[^\]]*\]", "", e)                                # range selectors
    e = re.sub(r"\b(by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", " ", e)
    names = set()
    for m in re.finditer(r"[a-zA-Z_:][a-zA-Z0-9_:]*", e):
        word, rest = m.group(0), e[m.end():].lstrip()
        if word in KEYWORDS or rest.startswith("("):               # keyword or function call
            continue
        if re.fullmatch(r"\d+[smhdwy]|e\d+", word):
            continue
        names.add(word)
    return names


# ------------------------------------------------------------------ promtool
@pytest.mark.parametrize("rf", RULE_FILES)
def test_promtool_accepts_rule_file(rf):
    p = subprocess.run([tool("promtool"), "check", "rules", path(rf)], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


def test_promtool_accepts_example_prometheus_config():
    p = subprocess.run([tool("promtool"), "check", "config", "prometheus/prometheus.yml"],
                       capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.mark.parametrize("tf", TEST_FILES)
def test_promtool_unit_tests_pass(tf):
    p = subprocess.run([tool("promtool"), "test", "rules", path(tf)], capture_output=True, text=True)
    assert p.returncode == 0 and "SUCCESS" in p.stdout, p.stdout + p.stderr


def test_every_dashboard_query_parses_as_promql(tmp_path):
    rules = []
    for i, (_, expr) in enumerate(dashboard_exprs()):
        expr = expr.replace("$__rate_interval", "5m").replace("$host", "validator-1")
        rules.append({"record": "dash:q%d" % i, "expr": expr})
    f = tmp_path / "dash.rules.yml"
    f.write_text(yaml.safe_dump({"groups": [{"name": "dashboard", "rules": rules}]}))
    p = subprocess.run([tool("promtool"), "check", "rules", str(f)], capture_output=True, text=True)
    assert p.returncode == 0 and "%d rules found" % len(rules) in p.stdout, p.stdout + p.stderr


# ----------------------------------------------------------------- rule hygiene
def test_alert_count_and_unique_names():
    names = [a["alert"] for a in all_alerts()]
    assert len(names) == len(set(names)) == 30


def test_every_alert_has_severity_and_plain_annotations():
    for a in all_alerts():
        assert a["labels"]["severity"] in ("critical", "warning", "info"), a["alert"]
        for key in ("summary", "description", "runbook"):
            assert a["annotations"].get(key), (a["alert"], key)
        assert a["annotations"]["runbook"] == "RUNBOOK.md#" + a["alert"].lower()


def test_runbook_has_exactly_one_section_per_alert():
    text = open(path("RUNBOOK.md")).read()
    sections = re.findall(r"^### (\w+)$", text, re.M)
    assert sorted(sections) == sorted(a["alert"] for a in all_alerts())
    for name in sections:
        body = text.split("### %s\n" % name, 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
        assert "**What it means.**" in body and "**What to do.**" in body, name
        assert len(body.split()) >= 40, name


def test_every_alert_has_a_firing_unit_test_and_a_healthy_case():
    for tf in TEST_FILES:
        doc = load_yaml(tf)
        assert "nothing fires" in doc["tests"][0]["name"]
    fired = set()
    for tf in TEST_FILES:
        for t in load_yaml(tf)["tests"]:
            for c in t["promql_expr_test"]:
                m = re.search(r'alertname="(\w+)"', c["expr"])
                if m and c["exp_samples"]:
                    fired.add(m.group(1))
    assert fired == {a["alert"] for a in all_alerts()}


def test_rules_only_use_registered_metric_names():
    for a in all_alerts():
        unknown = metric_names(a["expr"]) - set(REGISTRY)
        assert not unknown, (a["alert"], unknown)


def test_host_rules_file_needs_no_genlayer_node_metric():
    for a in all_alerts():
        if a["_file"].endswith("host.rules.yml"):
            assert not [n for n in metric_names(a["expr"]) if n.startswith("genlayer_")], a["alert"]


def test_dashboard_only_uses_registered_metric_names():
    for title, expr in dashboard_exprs():
        unknown = metric_names(expr) - set(REGISTRY)
        assert not unknown, (title, unknown)


def test_registry_has_no_unused_names_and_known_sources():
    used = set()
    for a in all_alerts():
        used |= metric_names(a["expr"])
    for _, expr in dashboard_exprs():
        used |= metric_names(expr)
    assert used == set(REGISTRY)
    sources = json.load(open(path("metrics.json")))["sources"]
    assert set(REGISTRY.values()) <= set(sources)


def test_metric_name_extractor():
    e = 'sum by (host) (rate(a_total{x="up",y=~"$host"}[$__rate_interval])) / on(host) b_bytes > 0.5 and c == 1'
    assert metric_names(e) == {"a_total", "b_bytes", "c"}


def test_jobs_named_in_rules_exist_in_scrape_config_with_host_label():
    cfg = load_yaml("prometheus/prometheus.yml")
    jobs = {j["job_name"]: j for j in cfg["scrape_configs"]}
    wanted = set()
    for a in all_alerts():
        for m in re.finditer(r'job=~?"([^"]+)"', a["expr"]):
            wanted |= set(m.group(1).split("|"))
    for _, expr in dashboard_exprs():
        wanted |= {m.group(1) for m in re.finditer(r'job="([^"]+)"', expr)}
    assert wanted <= set(jobs), wanted - set(jobs)
    for name, j in jobs.items():
        for sc in j["static_configs"]:
            assert sc["labels"]["host"] == "validator-1", name


# -------------------------------------------------------------------- dashboard
def test_dashboard_structure():
    d = dashboard()
    assert d["uid"] == "glv-validator" and d["schemaVersion"] >= 36 and d["title"]
    assert [v["name"] for v in d["templating"]["list"]] == ["datasource", "host"]
    ids = [p["id"] for p in d["panels"]]
    assert len(ids) == len(set(ids))
    panels = [p for p in d["panels"] if p["type"] != "row"]
    assert len(panels) == 28 and len(d["panels"]) - len(panels) == 7
    for p in panels:
        assert p["type"] in ("stat", "timeseries") and p["title"]
        assert p["datasource"] == {"type": "prometheus", "uid": "${datasource}"}
        assert p["targets"] and all(t["expr"].strip() and "$host" in t["expr"] for t in p["targets"])
        assert len({t["refId"] for t in p["targets"]}) == len(p["targets"])
        assert "unit" in p["fieldConfig"]["defaults"]


def test_dashboard_panels_fit_the_grid_without_overlap():
    taken = set()
    for p in dashboard()["panels"]:
        g = p["gridPos"]
        assert g["x"] >= 0 and g["w"] > 0 and g["x"] + g["w"] <= 24, p["title"]
        for x in range(g["x"], g["x"] + g["w"]):
            for y in range(g["y"], g["y"] + g["h"]):
                assert (x, y) not in taken, p["title"]
                taken.add((x, y))


def test_panels_on_unconfirmed_node_metrics_say_so():
    for p in dashboard()["panels"]:
        if p["type"] == "row":
            continue
        names = set().union(*(metric_names(t["expr"]) for t in p["targets"]))
        if any(n.startswith("genlayer_") for n in names):
            assert "not yet confirmed on a live node" in p["description"], p["title"]


# ---------------------------------------------------------- compose and Grafana files
def test_compose_stack_listens_on_localhost_only():
    c = load_yaml("docker-compose.yml")
    assert set(c["services"]) == {"prometheus", "node-exporter", "blackbox", "cadvisor", "grafana"}
    for name, s in c["services"].items():
        assert s["network_mode"] == "host" and "ports" not in s, name
        assert ":" in s["image"] and not s["image"].endswith(":latest"), name
    text = open(path("docker-compose.yml")).read()
    for needle in ("--web.listen-address=127.0.0.1:9090", "--web.listen-address=127.0.0.1:9100",
                   "--web.listen-address=127.0.0.1:9115", "--listen_ip=127.0.0.1",
                   "GF_SERVER_HTTP_ADDR: 127.0.0.1"):
        assert needle in text, needle
    assert "0.0.0.0" not in text


def test_compose_ports_match_scrape_config():
    cfg = open(path("prometheus/prometheus.yml")).read()
    for port in ("9100", "9115", "8081", "9153", "9151"):
        assert "127.0.0.1:" + port in cfg
    assert "--port=8081" in open(path("docker-compose.yml")).read()


def test_grafana_provisioning_files_parse():
    ds = load_yaml("grafana/provisioning/datasources/prometheus.yml")
    assert ds["datasources"][0]["url"] == "http://127.0.0.1:9090"
    db = load_yaml("grafana/provisioning/dashboards/dashboards.yml")
    assert db["providers"][0]["options"]["path"] == "/var/lib/grafana/dashboards"


def test_no_secrets_or_real_addresses_in_the_pack():
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".tools", "__pycache__", "artifacts")]
        for f in files:
            text = open(os.path.join(dirpath, f), errors="replace").read()
            assert not re.search(r"0x[0-9a-fA-F]{40}\b", text), f
            assert not re.search(r"(sk-[A-Za-z0-9]{20,}|password\s*[:=]\s*\S{6,})", text, re.I), f


# ------------------------------------------------------- blackbox probes, for real
class _Node(http.server.BaseHTTPRequestHandler):
    behind, chain, health = 0, "0x107d", 200

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(type(self).health if self.path == "/health" else 404)
        self.end_headers()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        cls = type(self)
        if req["method"] == "eth_chainId":
            res = cls.chain
        else:
            res = {"syncedBlock": "0x1", "latestBlock": "0x1", "blocksBehind": cls.behind}
        body = json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": res}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def probe():
    exe = tool("blackbox_exporter")
    node = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Node)
    threading.Thread(target=node.serve_forever, daemon=True).start()
    bport = _free_port()
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    proc = subprocess.Popen([exe, "--config.file", path("blackbox/blackbox.yml"),
                             "--web.listen-address", "127.0.0.1:%d" % bport],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def run(module, target_path=""):
        target = "http://127.0.0.1:%d%s" % (node.server_address[1], target_path)
        url = "http://127.0.0.1:%d/probe?module=%s&target=%s" % (bport, module, urllib.parse.quote(target, safe=""))
        for _ in range(50):
            try:
                text = opener.open(url, timeout=10).read().decode()
                return int(re.search(r"^probe_success (\d)", text, re.M).group(1))
            except OSError:
                time.sleep(0.1)
        raise AssertionError("blackbox_exporter did not start")

    yield run
    proc.terminate()
    node.shutdown()


def test_blackbox_config_check():
    p = subprocess.run([tool("blackbox_exporter"), "--config.file", path("blackbox/blackbox.yml"),
                        "--config.check"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("behind,expected", [(0, 1), (4, 1), (99, 1), (100, 0), (150, 0), (25000, 0)])
def test_sync_probe_passes_only_under_100_blocks_behind(probe, behind, expected):
    _Node.behind, _Node.chain, _Node.health = behind, "0x107d", 200
    assert probe("genlayer_rpc_sync") == expected


@pytest.mark.parametrize("chain,expected", [("0x107d", 1), ("0x1", 0), ("0x107d0", 0)])
def test_rpc_probe_checks_the_chain_id(probe, chain, expected):
    _Node.behind, _Node.chain, _Node.health = 0, chain, 200
    assert probe("genlayer_rpc_chainid") == expected


@pytest.mark.parametrize("code,expected", [(200, 1), (503, 0), (500, 0)])
def test_health_probe_follows_the_status_code(probe, code, expected):
    _Node.behind, _Node.chain, _Node.health = 0, "0x107d", code
    assert probe("genlayer_health", "/health") == expected


# ------------------------------------------------------------ check_metric_names
def test_name_checker_all_found(capsys):
    assert check_metric_names.main([path("tests/fixtures/metrics-all.txt")]) == 0
    out = capsys.readouterr().out
    assert "MISSING" not in out and "16 of 16" in out


def test_name_checker_lists_missing_names_and_affected_alerts(capsys):
    assert check_metric_names.main([path("tests/fixtures/metrics-older-node.txt")]) == 1
    out = capsys.readouterr().out
    assert "MISSING  genlayer_node_health_state  (alerts: GenLayerNodeHealthDegraded, GenLayerNodeHopelesslyBehind)" in out
    assert "MISSING  genlayer_rollup_rpc_errors_total  (alerts: GenLayerRollupRPCErrors)" in out
    assert "FOUND    genlayer_node_blocks_behind" in out


def test_name_checker_rejects_empty_input(tmp_path, capsys):
    f = tmp_path / "empty.txt"
    f.write_text("<html>not metrics</html>\n")
    assert check_metric_names.main([str(f)]) == 2


def test_name_checker_covers_every_genlayer_metric_in_registry():
    text = open(path("tests/fixtures/metrics-all.txt")).read()
    present = check_metric_names.names_in_exposition(text)
    assert {n for n in REGISTRY if n.startswith("genlayer_")} <= present
