"""A simulated validator server for glv-upgrade tests.

* a REAL install tree in a temp folder, laid out the way the kit's install.sh leaves it
  (/opt/genlayer/<version>/, current -> it, data/node/keystore inside the release,
  opt/genvm/<genvm>/config with both LLM configs);
* a REAL release tarball, built per test, with a fake setup.py and genlayernode that
  record how they were run, and a matching SHA256SUMS;
* fake systemctl / journalctl / curl / docker / systemd-run on PATH (tests/fakebin);
* a host whose HTTP answers come from the simulated node: /health is 200 only while the
  fake service is active and the running release is not marked broken, and /metrics reports
  the version of whatever `current` points at.

No test can reach a real server: conftest.py refuses every non-loopback socket."""
import hashlib
import io
import json
import os
import tarfile
import time

import glv_upgrade as gu

HERE = os.path.dirname(os.path.abspath(__file__))
FAKEBIN = os.path.join(HERE, "fakebin")
AP_FIX = os.path.join(HERE, "..", "..", "glv-autopilot", "tests", "fixtures")
SECRET = "sk-or-v1-THIS-VALUE-MUST-NEVER-APPEAR"
KEY_SECRET = '{"crypto": {"ciphertext": "KEYSTORE-CONTENT-MUST-NEVER-APPEAR"}}'
VALIDATOR = "0x" + "ab" * 20
OPERATOR = "0x" + "cd" * 20
OLD, NEW = "v0.6.1", "v0.6.2"
OLD_GENVM, NEW_GENVM = "v0.6.0-rc17", "v0.6.0-rc20"


def fixture(name):
    with open(os.path.join(AP_FIX, name)) as fh:
        return fh.read()


INCIDENT_LLM = fixture("genvm-module-llm.active-incident.yaml")     # reads OPENAIKEY etc.
RELEASE_LLM = fixture("genvm-modules-llm-release.yaml")             # reads OPENROUTERKEY

KIT_CONFIG = open(os.path.join(HERE, "..", "..", "..", "config", "config.clarke.yaml")).read() \
    .replace("__VALIDATOR__", VALIDATOR).replace("__OPERATOR__", OPERATOR)

EXAMPLE_CONFIG = """\
rollup:
  genlayerchainrpcurl: https://example.invalid/
datadir: ./data/node
node:
  mode: validator
  ops:
    port: 9153
  newfeature:
    enabled: true
genvm:
  root_dir: ./opt/genvm/%s
""" % NEW_GENVM

SETUP_PY = r'''
import os, sys
here = os.path.abspath(__file__)
# GenVM's setup writes absolute paths: it must run from the REAL folder, never via `current`
if "/current/" in here or os.path.realpath(os.getcwd()) != os.getcwd():
    sys.stderr.write("setup.py run through a symlink\n"); sys.exit(3)
open(os.path.join(os.path.dirname(here), "..", ".setup-done"), "w").write(" ".join(sys.argv[1:]) + "\n" + here + "\n")
'''

NODE_BIN = """#!/bin/sh
if [ "$1 $2" = "doctor precompile" ]; then touch "$4/.precompiled"; exit 0; fi
echo "fake genlayernode $*"
"""


def _add(tf, name, data=b"", mode=0o644, kind="file", link=None):
    ti = tarfile.TarInfo(name)
    ti.mtime = 1_700_000_000
    if kind == "dir":
        ti.type, ti.mode = tarfile.DIRTYPE, 0o755
        tf.addfile(ti)
    elif kind == "sym":
        ti.type, ti.linkname = tarfile.SYMTYPE, link
        tf.addfile(ti)
    else:
        if isinstance(data, str):
            data = data.encode()
        ti.size, ti.mode = len(data), mode
        tf.addfile(ti, io.BytesIO(data))


def build_tarball(dest_dir, version=NEW, genvm=NEW_GENVM, active_llm=INCIDENT_LLM, release_llm=RELEASE_LLM,
                  current_link=True, extra=None, evil=None, broken=None):
    """A node release tarball with the real layout: <top>/bin/genlayernode, configs/node/config.yaml,
    opt/genvm/<genvm>/{bin/setup.py,config/*.yaml}, opt/genvm/current -> <genvm>."""
    name, sums = gu.tar_names(version, "amd64")
    path = os.path.join(dest_dir, name)
    top = "genlayer-node-%s" % version
    with tarfile.open(path, "w:gz") as tf:
        for d in ("", "/bin", "/configs", "/configs/node", "/opt", "/opt/genvm", "/opt/genvm/" + genvm,
                  "/opt/genvm/%s/bin" % genvm, "/opt/genvm/%s/config" % genvm):
            _add(tf, top + d, kind="dir")
        _add(tf, top + "/bin/genlayernode", NODE_BIN, mode=0o755)
        _add(tf, top + "/configs/node/config.yaml", EXAMPLE_CONFIG.replace(NEW_GENVM, genvm))
        _add(tf, top + "/opt/genvm/%s/bin/setup.py" % genvm, SETUP_PY)
        if active_llm is not None:
            _add(tf, top + "/opt/genvm/%s/config/%s" % (genvm, gu.LLM_ACTIVE), active_llm)
        if release_llm is not None:
            _add(tf, top + "/opt/genvm/%s/config/%s" % (genvm, gu.LLM_RELEASE), release_llm)
        if current_link:
            _add(tf, top + "/opt/genvm/current", kind="sym", link=genvm)
        for b in (broken or ()):
            _add(tf, top + "/" + b, "x")
        for n, data in (extra or {}).items():
            _add(tf, top + "/" + n, data)
        for kind, n, link in (evil or ()):
            _add(tf, n, "evil", kind=kind, link=link)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    with open(os.path.join(dest_dir, sums), "w") as fh:
        fh.write("%s  %s\n%s  genlayer-node-linux-arm64-%s.tar.gz\n" % (digest, name, "0" * 64, version))
    return path, os.path.join(dest_dir, sums)


class Sim:
    """Builds the server: tree, env file, unit file, state dirs, PATH."""

    def __init__(self, tmp, monkeypatch, old_active=RELEASE_LLM, env_names=("OPENROUTERKEY",)):
        self.tmp = str(tmp)
        self.install = os.path.join(self.tmp, "opt", "genlayer")
        self.state_dir = os.path.join(self.tmp, "var", "lib", "glv-upgrade")
        self.fake = os.path.join(self.tmp, "fake")
        self.srv = os.path.join(self.fake, "srv")
        self.unit_file = os.path.join(self.tmp, "etc", "genlayer-node.service")
        self.validator_file = os.path.join(self.tmp, "root", ".gl-validator")
        for d in (self.install, self.srv, os.path.dirname(self.unit_file), os.path.dirname(self.validator_file)):
            os.makedirs(d, exist_ok=True)
        self.current = os.path.join(self.install, "current")
        self.old = os.path.join(self.install, OLD)
        self.new = os.path.join(self.install, NEW)
        g = os.path.join(self.old, "opt/genvm", OLD_GENVM)
        for d in ("bin", "configs/node", "data/node/keystore", "data/node/merkle", "logs", "opt/genvm/%s/bin" % OLD_GENVM,
                  "opt/genvm/%s/config" % OLD_GENVM):
            os.makedirs(os.path.join(self.old, d), exist_ok=True)
        self.w(os.path.join(self.old, "bin/genlayernode"), NODE_BIN, 0o755)
        self.w(os.path.join(self.old, "configs/node/config.yaml"), KIT_CONFIG)
        self.w(os.path.join(self.old, "configs/node/protocol-manifest.json"), '{"network": "clarke"}\n')
        self.w(os.path.join(g, "config", gu.LLM_ACTIVE), old_active)
        self.w(os.path.join(g, "config", gu.LLM_RELEASE), RELEASE_LLM)
        os.symlink(OLD_GENVM, os.path.join(self.old, "opt/genvm/current"))
        self.w(os.path.join(self.old, "data/node/keystore/UTC--2026-12-01--operator"), KEY_SECRET, 0o600)
        self.w(os.path.join(self.old, "data/node/merkle/db.bin"), "chain data " * 100)
        os.symlink(self.old, self.current)
        self.w(os.path.join(self.install, "VERSION"), OLD + "\n")
        self.env_file = os.path.join(self.install, "node.env")
        lines = ["%s=%s" % (n, SECRET) for n in env_names] + \
            ["GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY=" + SECRET, "GENLAYERNODE_PASSWORD=" + SECRET]
        self.w(self.env_file, "\n".join(lines) + "\n", 0o600)
        self.w(self.unit_file, open(os.path.join(HERE, "..", "..", "..", "systemd", "genlayer-node.service")).read()
               .replace("/opt/genlayer", self.install))
        self.w(self.validator_file, VALIDATOR + "\n")
        os.makedirs(self.fake, exist_ok=True)
        self.w(os.path.join(self.fake, "node.state"), "active\n")
        monkeypatch.setenv("PATH", FAKEBIN + os.pathsep + os.environ["PATH"])
        monkeypatch.setenv("FAKE_STATE", self.fake)
        monkeypatch.setenv("FAKE_CURRENT", self.current)
        monkeypatch.setenv("FAKE_ENV_NAMES", ",".join(env_names))

    @staticmethod
    def w(path, text, mode=0o644):
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, mode)

    def serve(self, **kw):
        """Put a release on the fake download server."""
        return build_tarball(self.srv, **kw)

    def local(self, **kw):
        d = os.path.join(self.tmp, "dl")
        os.makedirs(d, exist_ok=True)
        return build_tarball(d, **kw)

    def calls(self):
        p = os.path.join(self.fake, "calls.log")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def node_state(self):
        return open(os.path.join(self.fake, "node.state")).read().strip()

    def args(self, *extra, version=NEW):
        return ["upgrade", version, "--install-dir", self.install, "--state-dir", self.state_dir,
                "--unit-file", self.unit_file, "--validator-file", self.validator_file,
                "--base-url", "https://releases.example.invalid/{arch}/{version}",
                "--max-downtime", "60", "--sample", "5", "--poll", "10", "--arch", "amd64"] + list(extra)

    def cmd(self, name, *extra):
        return [name, "--install-dir", self.install, "--state-dir", self.state_dir,
                "--unit-file", self.unit_file, "--max-downtime", "60"] + list(extra)

    def snapshot(self):
        """Every path, link target, mode and content hash under the tree (to prove 'nothing changed')."""
        out = {}
        for root, dirs, files in os.walk(self.tmp):
            if root.startswith(self.fake):
                continue
            for n in dirs + files:
                p = os.path.join(root, n)
                if os.path.islink(p):
                    out[p] = ("link", os.readlink(p))
                elif os.path.isfile(p):
                    out[p] = ("file", oct(os.stat(p).st_mode), hashlib.sha256(open(p, "rb").read()).hexdigest())
                else:
                    out[p] = ("dir",)
        return out


class SimHost(gu.Host):
    """The real Host (real files, real gate, fake programs on PATH) with a simulated network:
    the node's ports and the chain RPC answer from here, and time is a fake clock."""

    def __init__(self, sim, answers=None):
        gu.Host.__init__(self, sim.env_file, sim.install, sim.state_dir)
        self.sim = sim
        self.t = time.time()
        self.answers = list(answers or [])
        self.tty = False
        self.urls = []
        self.metric_fn = None       # fake clock -> extra metric text (GenVM counters)
        self.chain = None           # {selector: hex result} or None = chain unreachable
        self.root = True

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def isatty(self):
        return self.tty

    def ask(self, prompt):
        return self.answers.pop(0) if self.answers else ""

    def is_root(self):
        return self.root

    def disk(self, path):
        return 500 * 10 ** 9, 200 * 10 ** 9

    def _running(self):
        try:
            return open(os.path.join(self.sim.fake, "node.state")).read().strip() == "active"
        except OSError:
            return False

    def http(self, url, body=None, timeout=6):
        self.urls.append(url)
        if url.startswith("https://"):
            if body and body.get("method") == "eth_call" and self.chain is not None:
                data = body["params"][0]["data"]
                if data in self.chain:
                    return 200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": self.chain[data]}), {}
            return None, "URLError", {}
        assert url.startswith("http://127.0.0.1:"), url
        if not self._running():
            return None, "ConnectionRefusedError", {}
        cur = os.path.realpath(self.sim.current)
        broken = os.path.exists(os.path.join(cur, "BROKEN_HEALTH"))
        if url.endswith("/health"):
            return (503 if broken else 200), "", {}
        if url.endswith("/metrics"):
            extra = self.metric_fn(self.t) if self.metric_fn else ""
            return 200, ('genlayer_node_info{version="%s",network="clarke"} 1\n'
                         'genlayer_node_blocks_behind 0\n' % os.path.basename(cur)) + extra, {}
        if body and body.get("method") == "eth_chainId":
            return 200, json.dumps({"result": "0x107d"}), {}
        if body and body.get("method") == "gen_syncing":
            return 200, json.dumps({"result": {"blocksBehind": 0}}), {}
        return None, "URLError", {}
