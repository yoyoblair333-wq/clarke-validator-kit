#!/usr/bin/env python3
"""Clone every pinned source into work/src/<name> (sparse, at the pinned commit), install the clean
Python venv (genlayer-py from PyPI) and the clean npm project (genlayer-js from npm), build the Rust
adapter. Refuses any commit or hash mismatch. Network needed; no keys, no studionet."""
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cdfuzz.pins import SOURCES, PYPI, NPM, NPM_TARBALL_SHA256  # noqa: E402

WORK = os.path.join(ROOT, "work")
SRC = os.path.join(WORK, "src")


def sh(*a, cwd=None):
    subprocess.run(list(a), cwd=cwd, check=True)


def out(*a, cwd=None):
    return subprocess.run(list(a), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch(name, p):
    d = os.path.join(SRC, name)
    if os.path.isdir(os.path.join(d, ".git")) and out("git", "rev-parse", "HEAD", cwd=d) == p["commit"]:
        print("ok  ", name, p["commit"][:12])
        return
    shutil.rmtree(d, ignore_errors=True)
    sh("git", "clone", "-q", "--depth", "1", "--branch", p["tag"], "--filter=blob:none", "--sparse", p["repo"], d)
    sh("git", "sparse-checkout", "set", "--no-cone", *p["sparse"], cwd=d)
    head = out("git", "rev-parse", "HEAD", cwd=d)
    if head != p["commit"]:
        raise SystemExit("commit mismatch for %s: %s != %s" % (name, head, p["commit"]))
    print("got ", name, head[:12])


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    os.makedirs(SRC, exist_ok=True)
    for name, p in SOURCES.items():
        fetch(name, p)
    venv = os.path.join(WORK, "venv")
    if not os.path.exists(os.path.join(venv, "bin", "python")):
        sh(sys.executable, "-m", "venv", venv)
    sh(os.path.join(venv, "bin", "pip"), "install", "-q", "genlayer-py==%s" % PYPI["genlayer-py"], "pytest")
    site = out(os.path.join(venv, "bin", "python"), "-c", "import genlayer_py,os;print(os.path.dirname(genlayer_py.__file__))")
    for f in ("abi/calldata/encoder.py", "abi/calldata/decoder.py", "abi/calldata/consts.py", "types/calldata.py"):
        a, b = sha(os.path.join(site, f)), sha(os.path.join(SRC, "genlayer-py", "genlayer_py", f))
        if a != b:
            raise SystemExit("PyPI wheel differs from tag for %s" % f)
    print("ok   genlayer-py wheel calldata files == tag v0.19.2")
    node = os.path.join(WORK, "node")
    os.makedirs(node, exist_ok=True)
    if not os.path.exists(os.path.join(node, "package.json")):
        open(os.path.join(node, "package.json"), "w").write('{"name":"cdfuzz-node","private":true,"type":"module"}\n')
    sh("npm", "install", "--no-audit", "--no-fund", "--silent", "genlayer-js@%s" % NPM["genlayer-js"], cwd=node)
    sh("npm", "pack", "--silent", "genlayer-js@%s" % NPM["genlayer-js"], cwd=WORK)
    for fn, h in NPM_TARBALL_SHA256.items():
        if sha(os.path.join(WORK, fn)) != h:
            raise SystemExit("npm tarball hash mismatch " + fn)
    print("ok   genlayer-js tarball sha256 matches")
    sh(sys.executable, os.path.join(ROOT, "scripts", "build_rs.py"))


if __name__ == "__main__":
    main()
