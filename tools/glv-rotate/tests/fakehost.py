"""A pretend validator server for the glv-rotate tests: a temp folder laid out like
/opt/genlayer/current, fake programs on PATH, password files, and a small HTTP
server that answers /health and the JSON-RPC calls glv-rotate makes."""
import http.server
import json
import os
import stat
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))

VALIDATOR = "0xAaAa00000000000000000000000000000000a001"
OWNER = "0xbbbb00000000000000000000000000000000b002"
OLD_OP = "0xCcCC00000000000000000000000000000000c003"
NEW_OP = "0x1111111111111111111111111111111111111111"
CREATED_OP = "0x2222222222222222222222222222222222222222"

OWNER_PW = "owner-PW-must-never-appear-7f3a"
OLDOP_PW = "oldop-PW-must-never-appear-1c2d"
NEWOP_PW = "newop-PW-must-never-appear-9e8b"
NODE_PW = "node-PW-must-never-appear-4b5c"
ENV_SECRET = "sk-or-v1-ENVFILE-VALUE-MUST-NEVER-APPEAR"
ALL_SECRETS = (OWNER_PW, OLDOP_PW, NEWOP_PW, NODE_PW, ENV_SECRET)

CONFIG = """\
rollup:
  genlayerchainrpcurl: https://rpc.testnet-chain.genlayer.com/
  provider: conduit
consensus:
  chainid: '4221'
datadir: ./data/node
node:
  mode: validator
  validatorWalletAddress: '%s'
  operatorAddress: '%s'
  admin:
    port: 9155
  rpc:
    port: 9151
  ops:
    port: %d
    endpoints:
      metrics: true
      health: true
  network: clarke
"""


class World:
    def __init__(self, path):
        self.path = path

    def get(self):
        with open(self.path) as fh:
            return json.load(fh)

    def put(self, w):
        with open(self.path, "w") as fh:
            json.dump(w, fh, indent=1)

    def update(self, **kw):
        w = self.get()
        for k, v in kw.items():
            if k == "fail":
                w["fail"].update(v)
            elif k == "chain":
                w["chain"].update(v)
            else:
                w[k] = v
        self.put(w)

    def calls(self, prog=None):
        return [c for c in self.get()["calls"] if prog is None or c[0] == prog]

    def verbs(self):
        """Short names of the state-changing calls, in order."""
        out = []
        for c in self.get()["calls"]:
            if c[0] == "systemctl" and c[1] in ("stop", "start"):
                out.append(c[1])
            elif c[0] == "genlayernode":
                out.append("import")
            elif c[0] == "genlayer" and c[1] == "staking" and c[2] in (
                    "initiate-operator-transfer", "complete-operator-transfer", "set-identity"):
                out.append(c[2].split("-")[0] if c[2] != "set-identity" else "set-identity")
            elif c[0] == "genlayer" and c[1] == "account" and c[2] in ("create", "send"):
                out.append(c[2])
        return out


def _handler(world):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            w = world.get()
            if self.path == "/health":
                code = w["health"] if w["service"] == "active" else 503
                self._send(code, "{}")
            else:
                self._send(404, "{}")

        def do_POST(self):
            w = world.get()
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if w.get("rpc_down"):
                self._send(502, "")
                return
            m, p = req["method"], req["params"]
            if m == "eth_getTransactionCount":
                res = hex(w["nonces"].get(p[0].lower(), 0))
            elif m == "eth_call":
                if w.get("no_pending_reader"):
                    self._send(200, json.dumps({"jsonrpc": "2.0", "id": 1,
                                                "error": {"code": -32000, "message": "revert"}}))
                    return
                pend = (w["chain"].get("pending") or "0x" + "0" * 40)[2:].lower()
                res = "0x" + "0" * 24 + pend + "%064x" % 1764800000
            else:
                res = None
            self._send(200, json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": res}))
    return H


def _script(path, prog):
    with open(path, "w") as fh:
        fh.write("#!%s\nimport sys\nsys.path.insert(0, %r)\nimport fakecli\nfakecli.main(%r)\n"
                 % (sys.executable, HERE, prog))
    os.chmod(path, 0o755)


def _secret_file(path, value, mode=0o600):
    with open(path, "w") as fh:
        fh.write(value + "\n")
    os.chmod(path, mode)
    return path


class Host:
    """Everything a test needs: paths, the world, and a helper to build argv."""

    def __init__(self, tmp, monkeypatch):
        self.tmp = str(tmp)
        self.gl = os.path.join(self.tmp, "opt", "genlayer", "current")
        self.home = os.path.join(self.tmp, "root")
        self.state = os.path.join(self.home, "glv-rotate")
        self.bin = os.path.join(self.tmp, "bin")
        self.keystore = os.path.join(self.gl, "data", "node", "keystore")
        self.config = os.path.join(self.gl, "configs", "node", "config.yaml")
        self.env = os.path.join(self.tmp, "opt", "genlayer", "node.env")
        for d in (os.path.join(self.gl, "configs", "node"), os.path.join(self.gl, "bin"),
                  self.keystore, os.path.join(self.home, ".genlayer", "keystores"), self.bin):
            os.makedirs(d, exist_ok=True)
        for prog in ("genlayer", "systemctl", "journalctl", "pgrep", "docker"):
            _script(os.path.join(self.bin, prog), prog)
        _script(os.path.join(self.gl, "bin", "genlayernode"), "genlayernode")
        with open(os.path.join(self.keystore, "UTC--2026-11-30--" + OLD_OP[2:].lower()), "w") as fh:
            fh.write("{}")
        for name, addr in (("owner", OWNER), ("operator", OLD_OP), ("operator-new", NEW_OP)):
            with open(os.path.join(self.home, ".genlayer", "keystores", name + ".json"), "w") as fh:
                json.dump({"address": addr[2:].lower()}, fh)
        with open(self.env, "w") as fh:
            fh.write("GENLAYERNODE_PASSWORD=%s\nOPENROUTERKEY=%s\n" % (NODE_PW, ENV_SECRET))
        os.chmod(self.env, 0o600)
        self.owner_pw = _secret_file(os.path.join(self.home, "owner-password.txt"), OWNER_PW)
        self.new_pw = _secret_file(os.path.join(self.home, "operator-new-password.txt"), NEWOP_PW)
        self.node_pw = _secret_file(os.path.join(self.home, "node-password.txt"), NODE_PW)

        self.world = World(os.path.join(self.tmp, "world.json"))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(self.world))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        with open(self.config, "w") as fh:
            fh.write(CONFIG % (VALIDATOR, OLD_OP, self.port))
        self.world.put({
            "calls": [], "fail": {}, "service": "active", "procs": 1, "nrestarts": 0,
            "health": 200, "config_path": self.config, "keystore_dir": self.keystore,
            "node_password": NODE_PW, "next_address": CREATED_OP, "next_epoch_min": 600,
            "accounts": {"owner": OWNER, "operator": OLD_OP, "operator-new": NEW_OP},
            "passwords": {"owner": OWNER_PW, "operator": OLDOP_PW, "operator-new": NEWOP_PW},
            "balances": {OWNER.lower(): 50.0, OLD_OP.lower(): 0, NEW_OP.lower(): 0},
            "nonces": {OLD_OP.lower(): 100, NEW_OP.lower(): 0},
            "chain": {"validator": VALIDATOR, "owner": OWNER, "operator": OLD_OP, "pending": None},
            "journal": ["INFO starting node", "INFO resolved GenVM permits"],
        })
        monkeypatch.setenv("PATH", self.bin + os.pathsep + os.environ["PATH"])
        monkeypatch.setenv("HOME", self.home)
        monkeypatch.setenv("FAKE_WORLD", self.world.path)

    def argv(self, command, *extra, passwords=True):
        a = [command, "--gl-dir", self.gl, "--env-file", self.env, "--state-dir", self.state,
             "--cli-home", self.home, "--rpc", "http://127.0.0.1:%d" % self.port,
             "--allow-non-root", "--settle", "0", "--watch", "0", "--poll", "0",
             "--stop-wait", "1"]
        if passwords:
            a += ["--owner-password-file", self.owner_pw,
                  "--new-operator-password-file", self.new_pw,
                  "--node-password-file", self.node_pw]
        return a + list(extra)

    def config_operator(self):
        import re
        with open(self.config) as fh:
            return re.search(r"operatorAddress:\s*'(0x[0-9a-fA-F]{40})'", fh.read()).group(1)

    def keystore_files(self):
        return sorted(os.listdir(self.keystore))

    def state_json(self):
        with open(os.path.join(self.state, "state.json")) as fh:
            return json.load(fh)

    def everything_written(self):
        """Text of every file glv-rotate wrote (log and state)."""
        out = ""
        for root, _, files in os.walk(self.state):
            for f in files:
                if f.endswith((".log", ".json")) and "keystore" not in root:
                    with open(os.path.join(root, f), errors="replace") as fh:
                        out += fh.read()
        return out

    def close(self):
        self.server.shutdown()


@pytest.fixture
def host(tmp_path, monkeypatch):
    h = Host(tmp_path, monkeypatch)
    yield h
    h.close()


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)
