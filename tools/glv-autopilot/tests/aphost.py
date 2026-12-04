"""A pretend validator host for glv-autopilot, built on glv-doctor's own test host
(tests/fakehost.py in tools/glv-doctor), so autopilot's checks see the same
simulated command outputs the doctor is tested against. Autopilot adds a
journal window, the names-only env greps, the LLM config files and the operator
balance, and an executor that makes approved fixes change this pretend world."""
import json
import os

import fakehost as dfake          # glv-doctor's FakeHost
import glv_autopilot as ap

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SECRET = dfake.SECRET
NOW = dfake.NOW
INSTALL = "/opt/genlayer"
LLM = INSTALL + "/current/opt/genvm/current/config/genvm-module-llm.yaml"
LLM_REL = INSTALL + "/current/opt/genvm/current/config/genvm-modules-llm-release.yaml"
OPERATOR = "0x" + "cd" * 20


def fixture(name):
    with open(os.path.join(FIX, name)) as fh:
        return fh.read()


class APHost(ap.Host, dfake.FakeHost):
    def __init__(self, scenario="healthy"):
        dfake.FakeHost.__init__(self)
        ap.Host.__init__(self, INSTALL + "/node.env")
        self.journal_text = ""
        self.balance_wei = 50 * 10 ** 18
        self.files[LLM] = fixture("genvm-modules-llm-release.yaml")      # healthy: release config active
        self.files[LLM_REL] = fixture("genvm-modules-llm-release.yaml")
        self.files[os.path.join(INSTALL, "current/configs/node/config.yaml")] = \
            dfake.CONFIG.replace("  mode: validator\n", "  mode: validator\n  operatorAddress: '%s'\n" % OPERATOR)
        self.executed = []
        self.restarts_done = 0
        if scenario == "incident":
            self.files[LLM] = fixture("genvm-module-llm.active-incident.yaml")
            self.journal_text = fixture("journal-incident.txt")

    # autopilot's two extra read-only commands land here after ap.Host's gate
    def _exec(self, argv, timeout):
        self.calls.append(list(argv))
        if argv[0] == "journalctl":
            return 0, self.journal_text
        if argv[0] == "grep" and argv[1] == "-o":
            empty = argv[3] == ap.ENV_NAMES_EMPTY
            out = []
            for ln in self.env_lines:
                name, _, val = ln.partition("=")
                if empty and val in ("", '""', "''"):
                    out.append(ln)
                elif not empty:
                    out.append(name + "=")      # what grep -o prints for the ALL pattern
            return (0 if out else 1), "".join(o + "\n" for o in out)
        raise AssertionError(argv)

    def http(self, url, body=None, timeout=6):
        if body and body.get("method") == "eth_getBalance":
            self.urls.append(url)
            assert body["params"][0] == OPERATOR
            return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": hex(self.balance_wei)}), {}
        return dfake.FakeHost.http(self, url, body, timeout)

    def stat(self, path):
        if path in self.files and path not in self.stats:
            return (0o644, len(self.files[path]))
        return dfake.FakeHost.stat(self, path)

    def sha256(self, path):
        import hashlib
        return hashlib.sha256(self.files[path].encode()).hexdigest() if path in self.files else None

    def read_text(self, path, limit=65536):
        return dfake.FakeHost.read_text(self, path, limit)

    # what an approved fix does to this pretend world
    def apply(self, argv):
        self.executed.append(list(argv))
        if argv[0] == "cp":
            src, dst = argv[2], argv[3]
            if src not in self.files:
                return 1
            self.files[dst] = self.files[src]
        elif argv[:2] == ["systemctl", "restart"] or argv[:2] == ["systemctl", "start"]:
            self.node_active = "active"
            self.restarts_done += 1
            # after a restart with a usable LLM config, the old log errors age out
            if "${ENV[OPENROUTERKEY]}" in self.files.get(LLM, ""):
                self.journal_text = ""
        elif argv[:2] == ["docker", "restart"]:
            self.containers[dfake.d.WEBDRIVER] = "running|healthy|img|172.18.0.2 "
        elif argv[:2] == ["timedatectl", "set-ntp"]:
            self.ntp = "yes" if argv[2] == "true" else "no"
        elif argv[0] == "chmod":
            self.stats[argv[2]] = (int(argv[1], 8), self.stats[argv[2]][1])
        return 0
