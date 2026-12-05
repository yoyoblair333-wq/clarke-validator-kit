#!/usr/bin/env python3
"""Re-check every glv-doppelganger claim from a fresh shell. Standard library only
(pytest is used for the test suite if it is installed; that check SKIPs otherwise).

  cd tools/glv-doppelganger && python3 verify.py                 # about 2 minutes
  python3 verify.py --full                                        # also rerun all 60 H1/H2 runs (about 7 minutes)
  python3 verify.py --sources /path/to/genlayer-networks          # also check the pinned ABI (commit f1f0c92)

A check whose inputs are missing (no git history, no pytest, no key file, no
ABI checkout) is reported as SKIP, never as a failure. Exit 0 when nothing failed.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PREREG_SHA256 = "ce9a5606d9bdb3402ff4572f12235189f2eeecd42c4b96d73b6b0c63ba03f126"
PREREG_COMMIT = "e9db95e4"
TEXT_EXT = (".py", ".md", ".conf", ".json", ".ini", ".sha256", ".txt", ".sh")
# Wording that must not appear in any file of this folder, stored as sha256 of the
# lowercase word or phrase (words joined by one space).
FORBIDDEN = {
    "053ea4804ef1bb33d4a3d6fb024a614b6d257cebc2bc7cd915da9c9522f37ffc",
    "3ea125d0bff386e6754b3782b300016fc79a9cf8f8669c0a5c3db64467ddb681",
    "487b91042c7cf27a19e23ea8699f5f354b1a0c3af9e418138dc6150d830f970d",
    "5d72436256ada53828b51895a94bb8489e9f1ac4fe937a8024ef1594e7045ff6",
    "5eff592cc497fccb48ebfffaca38a83f9167bc1661b4477e1fc1b66b658cd5a0",
    "60965168ce762e949600281ba6d01fee136e5b6e8257b1f216f9025ed324474c",
    "7813670ff886c2f9397c151cf25b097663b3b1edda5c403ebf162982972b2c8e",
    "7d3194f79e645c42e4396dda38be04766810ec6a00d00aced3ffc2a0a1f1a9ef",
    "8316b399af66208937f9fe28d70a160fa0d26060ab53df53cb5ab55c10eb4cfe",
    "8c70b25cbbbe8e7935bbc70516181551934ae5e917b40d25c4a72bbbd865f2e4",
    "94a168d2da574b00ec6c787377278465271cf2b97e68af076fc3eee87eba8664",
    "a39a7ffad4a3013f29da97b84f264337f234c1cf9b3c40c7c30c677a8a18609a",
    "c5f9d8f01eaaecc599699fbc9ada0dd9c4da6a59258bc55d6e464373afc049d5",
    "c70eca6b0f88f44d81a41311647e50fda1ac454ec04ffd442b0eb4743a993131",
    "c857d09db23e6822e3600bc06ad8d58f92ed62bc8efd81c753f77048662cb97d",
    "d4f0bc5a29de06b510f9aa428f1eedba926012b591fef7a518e776a7c9bd1824",
    "fafff6df80ac162a1fcd273d2b841e8de2a9af1fd3e2e5092380a0b389e3d68b",
}
ALLOWED_IPS = {"127.0.0.1", "0.0.0.0", "172.16.0.0"}

results = []


def record(status, name, detail=""):
    results.append((status, name, detail))


# ---------------------------------------------------------------- keccak-256
# Independent of the tool: the Ethereum (pre-NIST padding) variant, written from the spec.
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
       0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
       0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
       0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
       0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56],
        [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _M if n else x


def _f(A):
    for rc in _RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], _ROT[x][y])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A


def keccak256(data):
    rate = 136
    msg = bytearray(data) + b"\x01"
    while len(msg) % rate:
        msg += b"\x00"
    msg[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5
            A[x][y] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        A = _f(A)
    out = b"".join(A[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
    return out


# ---------------------------------------------------------------- helpers
def files():
    out = []
    for dp, dn, fn in os.walk(HERE):
        dn[:] = sorted(d for d in dn if d not in ("__pycache__", ".pytest_cache"))
        for n in sorted(fn):
            out.append(os.path.join(dp, n))
    return out


def rel(p):
    return os.path.relpath(p, HERE)


def load_tool():
    sys.path.insert(0, HERE)
    import glv_doppelganger
    return glv_doppelganger


# ---------------------------------------------------------------- checks
def check_prereg():
    data = open(os.path.join(HERE, "PREREG.md"), "rb").read()
    got = hashlib.sha256(data).hexdigest()
    record("PASS" if got == PREREG_SHA256 else "FAIL", "PREREG.md sha256 is the pre-registered value",
           got[:16] + "...")
    readme = open(os.path.join(HERE, "README.md")).read()
    record("PASS" if PREREG_SHA256 in readme else "FAIL", "README quotes the PREREG.md sha256")
    git = shutil.which("git")
    inside = git and subprocess.run([git, "-C", HERE, "rev-parse", "--is-inside-work-tree"],
                                    capture_output=True, text=True).stdout.strip() == "true"
    if not inside:
        record("SKIP", "PREREG.md committed before the code", "no git history here")
        return
    r = subprocess.run([git, "-C", HERE, "show", PREREG_COMMIT + ":tools/glv-doppelganger/PREREG.md"],
                       capture_output=True)
    if r.returncode != 0:
        record("SKIP", "PREREG.md committed before the code", "commit %s not in this clone" % PREREG_COMMIT)
        return
    same = hashlib.sha256(r.stdout).hexdigest() == PREREG_SHA256
    tree = subprocess.run([git, "-C", HERE, "ls-tree", "-r", "--full-tree", "--name-only", PREREG_COMMIT, "--",
                           "tools/glv-doppelganger"], capture_output=True, text=True).stdout.split()
    record("PASS" if same and tree == ["tools/glv-doppelganger/PREREG.md"] else "FAIL",
           "PREREG.md committed before the code", "commit %s holds PREREG.md only" % PREREG_COMMIT)


def check_manifest():
    path = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(path):
        record("FAIL", "MANIFEST.sha256 matches", "file missing")
        return
    bad, n = [], 0
    for ln in open(path):
        if not ln.strip():
            continue
        h, name = ln.rstrip("\n").split("  ", 1)
        n += 1
        p = os.path.join(HERE, name)
        if not os.path.exists(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
            bad.append(name)
    listed = {ln.rstrip("\n").split("  ", 1)[1] for ln in open(path) if ln.strip()}
    unlisted = [rel(p) for p in files() if rel(p) not in listed and rel(p) != "MANIFEST.sha256"]
    record("PASS" if not bad and not unlisted else "FAIL", "MANIFEST.sha256 matches every file",
           "%d files%s%s" % (n, "; changed: " + ", ".join(bad[:5]) if bad else "",
                             "; not listed: " + ", ".join(unlisted[:5]) if unlisted else ""))


def check_topics(gd):
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    bad = [n for n, s in gd.SIGNATURES.items() if "0x" + keccak256(s.encode()).hex() != gd.TOPIC[n]]
    record("PASS" if not bad and len(gd.TOPIC) == 10 else "FAIL",
           "event topics are keccak-256 of their signatures", "%d of %d" % (10 - len(bad), len(gd.TOPIC)))


def check_abi(gd, sources):
    if not sources:
        record("SKIP", "signatures match the pinned Clarke ABI", "pass --sources <genlayer-networks checkout>")
        return
    abi_path = os.path.join(sources, "clarke", "abi", "ConsensusMainWithFees.sol", "ConsensusMainWithFees.json")
    book = os.path.join(sources, "clarke", "testnet_deployments.json")
    if not (os.path.exists(abi_path) and os.path.exists(book)):
        record("SKIP", "signatures match the pinned Clarke ABI", "files not found under --sources")
        return
    abi = json.load(open(abi_path))["abi"]
    sigs = {e["name"]: "%s(%s)" % (e["name"], ",".join(i["type"] for i in e["inputs"]))
            for e in abi if e.get("type") == "event"}
    bad = [n for n, s in gd.SIGNATURES.items() if sigs.get(n) != s]
    idx_ok = all(next(i for i in e["inputs"] if i["name"] == "validator")["indexed"]
                 for e in abi if e.get("type") == "event" and e["name"] in gd.VOTE_EVENTS)
    addr_ok = gd.CLARKE_CONSENSUS in open(book).read()
    git = shutil.which("git")
    head = subprocess.run([git, "-C", sources, "rev-parse", "--short=7", "HEAD"], capture_output=True,
                          text=True).stdout.strip() if git else "?"
    record("PASS" if not bad and idx_ok and addr_ok else "FAIL", "signatures match the pinned Clarke ABI",
           "10 events, validator indexed in the 4 vote events, consensus address in the book (checkout %s)" % head
           if not bad else "differ: " + ", ".join(bad))


def check_no_write_methods(gd):
    src = open(os.path.join(HERE, "glv_doppelganger.py")).read()
    sends = re.findall(r"eth_send\w*|eth_sign\w*|personal_\w+", src)
    ok = not sends and all(m.startswith("eth_get") or m in ("eth_chainId", "eth_blockNumber")
                           for m in gd.ALLOWED_METHODS)
    record("PASS" if ok else "FAIL", "the tool can only send read methods (0 transactions)",
           ", ".join(gd.ALLOWED_METHODS))


def check_tests():
    try:
        import pytest  # noqa: F401
    except ImportError:
        record("SKIP", "test suite", "pytest is not installed")
        return
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=HERE, env=env,
                       capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or ["no output"])[-1]
    record("PASS" if r.returncode == 0 else "FAIL", "test suite (controls NC1-NC6, P1-P5, W1-W3 and more)", last)


def check_h1h2(full):
    path = os.path.join(HERE, "results", "h1h2.json")
    res = json.load(open(path))
    rows = res["rows"]
    clean = [r for r in rows if r["splice"] is None]
    spl = [r for r in rows if r["splice"]]
    h1 = sum(r["answer"] == "START" for r in clean)
    h2 = sum(r["answer"] == "REFUSE" and r["latency_s"] is not None and r["latency_s"] <= r["G_s"] for r in spl)
    consistent = (res["summary"]["H1"]["start"] == h1 and res["summary"]["H2"]["refuse_within_one_duty_interval"] == h2
                  and len(clean) == 30 and len(spl) == 30)
    record("PASS" if consistent else "FAIL", "results/h1h2.json summary agrees with its rows")
    record("PASS" if h1 == 30 else "FAIL", "H1: clean histories answer START", "%d of 30" % h1)
    record("PASS" if h2 == 30 else "FAIL", "H2: spliced second signer answers REFUSE within one duty interval",
           "%d of 30" % h2)
    sys.path.insert(0, os.path.join(HERE, "bench"))
    import h1h2
    want = {(r["seed"], r["splice"]): r for r in rows}
    seeds = range(1, 31) if full else (1, 11, 21)
    jobs = [(s, None) for s in seeds] + [(s, h1h2.synth.kind_for(s)) for s in seeds]
    diff = [j for j in jobs if h1h2.one(*j) != want[(j[0], j[1])]]
    record("PASS" if not diff else "FAIL", "H1/H2 runs reproduce exactly",
           "%d of %d rerun%s" % (len(jobs) - len(diff), len(jobs), "" if full else " (--full for all 60)"))


def check_hygiene():
    hits = []
    for p in files():
        if not p.endswith(TEXT_EXT):
            continue
        words = re.findall(r"[a-z0-9\-]+", open(p, encoding="utf-8", errors="ignore").read().lower())
        for n in (1, 2, 3):
            if any(hashlib.sha256(" ".join(words[i:i + n]).encode()).hexdigest() in FORBIDDEN
                   for i in range(len(words) - n + 1)):
                hits.append(rel(p))
                break
    record("PASS" if not hits else "FAIL", "no listed wording in any file (list stored as sha256)",
           ", ".join(hits[:5]))
    ips = []
    for p in files():
        if p.endswith(TEXT_EXT):
            for ip in re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", open(p, errors="ignore").read()):
                if ip not in ALLOWED_IPS:
                    ips.append(rel(p))
    record("PASS" if not ips else "FAIL", "no IP address other than loopback and Docker's range",
           ", ".join(sorted(set(ips))[:5]))
    keys = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if not os.path.exists(keys):
        record("SKIP", "no key string from the local key file in any file", "no local key file")
        return
    vals = [v for v in json.load(open(keys)).values() if isinstance(v, str) and len(v) >= 32]
    vals = {x.lower() for v in vals for x in (v, v[2:] if v.startswith("0x") else v)}
    leaks = [rel(p) for p in files() if any(v in open(p, errors="ignore").read().lower() for v in vals)]
    record("PASS" if not leaks else "FAIL", "no key string from the local key file in any file",
           "%d key strings checked; %s" % (len(vals), ", ".join(leaks[:3]) if leaks else "0 found"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="rerun all 60 H1/H2 runs")
    ap.add_argument("--sources", help="genlayer-networks checkout (commit f1f0c92) for the ABI check")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    gd = load_tool()
    check_prereg()
    check_manifest()
    check_topics(gd)
    check_abi(gd, a.sources or os.environ.get("GENLAYER_NETWORKS"))
    check_no_write_methods(gd)
    check_hygiene()
    check_tests()
    check_h1h2(a.full)
    n = {s: sum(r[0] == s for r in results) for s in ("PASS", "FAIL", "SKIP")}
    if a.json:
        print(json.dumps({"results": [{"status": s, "check": c, "detail": d} for s, c, d in results],
                          "summary": n}, indent=2))
    else:
        for s, c, d in results:
            print("[%s] %s%s" % (s, c, ": " + d if d else ""))
        print("\n%d passed, %d failed, %d skipped" % (n["PASS"], n["FAIL"], n["SKIP"]))
    return 1 if n["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
