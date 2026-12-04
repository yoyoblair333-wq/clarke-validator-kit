#!/usr/bin/env python3
"""Regenerate docs/demo-*.txt: the README's transcripts, produced by running glv-upgrade
against the simulated server from tests/simtree.py (no network, no real node).

  python3 docs/make_demo.py

Temp paths are rewritten to the real install paths; run ids and hashes are as produced."""
import io
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "tests")]
import glv_upgrade as gu  # noqa: E402
import simtree  # noqa: E402


class Env:
    def setenv(self, k, v):
        os.environ[k] = v


def clean(text, tmp):
    text = text.replace(os.path.join(tmp, "opt", "genlayer"), "/opt/genlayer")
    text = text.replace(os.path.join(tmp, "var", "lib", "glv-upgrade"), "/var/lib/glv-upgrade")
    text = text.replace(os.path.join(tmp, "etc"), "/etc/systemd/system")
    text = text.replace(os.path.join(tmp, "dl"), "/root")
    text = text.replace(sys.executable, "/usr/bin/python3")
    text = re.sub(r"/\S*/tools/glv-upgrade/glv_upgrade\.py", "/root/clarke-validator-kit/tools/glv-upgrade/glv_upgrade.py", text)
    return text


def go(argv, sim, host):
    out = io.StringIO()
    rc = gu.main(argv, host=host, out=out)
    return rc, out.getvalue()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        sim = simtree.Sim(tmp, Env())
        tgz, _ = sim.local(broken=["BROKEN_HEALTH"])
        h = simtree.SimHost(sim)
        rc1, dry = go(sim.args("--dry-run", "--offline", "--tarball", tgz), sim, h)
        rc2, live = go(sim.args("--tarball", tgz, "--yes", "--no-window", "--llm-fix", "release"), sim, h)
        with open(os.path.join(HERE, "demo-dry-run.txt"), "w") as fh:
            fh.write("$ sudo glv-upgrade upgrade v0.6.2 --dry-run --tarball /root/%s\n" % os.path.basename(tgz))
            fh.write(clean(dry, tmp) + "(exit %d)\n" % rc1)
        with open(os.path.join(HERE, "demo-auto-rollback.txt"), "w") as fh:
            fh.write("$ sudo glv-upgrade upgrade v0.6.2 --tarball /root/%s --yes --no-window --llm-fix release --max-downtime 60\n" % os.path.basename(tgz))
            fh.write(clean(live, tmp) + "(exit %d)\n" % rc2)
        print("dry run exit %d, live run exit %d" % (rc1, rc2))


if __name__ == "__main__":
    main()
