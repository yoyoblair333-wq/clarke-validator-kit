"""SPEC 4.2: single mutations of the real pinned sources, each must add exactly one finding
of the expected check and remove none. Usage: python3 tests/negative_controls.py SOURCES_DIR"""
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glnetdiff.core import analyze, build_snapshot  # noqa: E402
from glnetdiff.sources import load_lock  # noqa: E402

P3_AM = "0x0192C6C9482251790965B7136352B26234d81d79"
CL_AM = "0xA79dA7c238905fD0F10298cD579B0733ad1B1d0E"
P3_STAKING = "0xcE16862EAf10B97A0619BeBb662991fb4a52e346"
CL_STAKING = "0x711d111510Af2Bb35c3929b709677a1E9f8ffce2"


def sub_once(path, old, new, count=1):
    t = open(path).read()
    assert t.count(old) >= 1, (path, old)
    open(path, "w").write(t.replace(old, new, count))


def m_c1(r):
    sub_once(r + "/genlayer-py/genlayer_py/chains/testnet_clarke.py", '"address": "%s"' % CL_STAKING, '"address": "%s"' % P3_STAKING)


def m_c2(r):
    sub_once(r + "/genlayer-js@feat/testnet-clarke/src/chains/testnetClarke.ts",
             '    address: "0xd072dce2439d46C1F972810C6593D744c919b48a" as Address,',
             '    abi: [{type: "function", name: "bogusFee", stateMutability: "view", inputs: [], outputs: []}],\n'
             '    address: "0xd072dce2439d46C1F972810C6593D744c919b48a" as Address,')


def m_c3(r):
    p = r + "/genlayer-py/genlayer_py/chains/testnet_clarke.py"
    sub_once(p, 'TESTNET_JSON_RPC_URL = "https://rpc.testnet-chain.genlayer.com"', 'TESTNET_JSON_RPC_URL = "https://rpc.old-chain.example"')


def m_c4(r):
    sub_once(r + "/genlayer-docs/pages/developers/networks.mdx", "| **AddressManager** | `%s` |" % CL_AM, "| **AddressManager** | `%s` |" % P3_AM)


def m_c5(r):
    p = r + "/genlayer-docs/content/validators/clarke.protocol-manifest.json"
    d = json.load(open(p))
    for e in d["entries"]:
        if e["key"] == "Staking":
            e["addr"] = P3_STAKING
    json.dump(d, open(p, "w"), indent=1)


def m_c6(r):
    sub_once(r + "/genlayer-networks/clarke/README.md", "| Staking | `%s` |" % CL_STAKING, "| Staking | `%s` |" % P3_STAKING)


def m_c7(r):
    p = r + "/genlayer-networks/index.json"
    d = json.load(open(p))
    d["deployments"][0]["consensusCommit"] = "0" * 40
    json.dump(d, open(p, "w"), indent=2)


def m_c8(r):
    p = r + "/genlayer-consensus-governance/src/abi/GovernanceClock.json"
    d = json.load(open(p))
    d.append({"type": "function", "name": "bogusClock", "stateMutability": "view", "inputs": [], "outputs": []})
    json.dump(d, open(p, "w"))


def m_c9(r):
    p = r + "/genlayer-py/genlayer_py/chains/testnet_bradbury.py"
    t = open(p).read()
    open(p, "w").write("# Clarke runs the Bradbury Phase 3 contracts (planted claim)\n" + t)


def m_c10(r):
    # flip the case of one letter: the address stays the same, the EIP-55 checksum breaks
    bad = CL_AM.replace("A79dA7", "A79DA7")
    sub_once(r + "/genlayer-docs/pages/developers/networks.mdx", "| **AddressManager** | `%s` |" % CL_AM, "| **AddressManager** | `%s` |" % bad)


def m_c11(r):
    p = r + "/genlayer-networks/clarke/testnet_deployments.json"
    d = json.load(open(p))
    d["genlayerOrbitTestnet"]["deployment_clarke"]["ZzzUnpublishedContract"] = "0x000000000000000000000000000000000000dEaD"
    json.dump(d, open(p, "w"), indent=2)


CONTROLS = [("C1", "DRIFT", m_c1), ("C2", "DRIFT", m_c2), ("C3", "DRIFT", m_c3), ("C4", "DRIFT", m_c4),
            ("C5", "DRIFT", m_c5), ("C6", "DRIFT", m_c6), ("C7", "DRIFT", m_c7), ("C8", "DRIFT", m_c8),
            ("C9", "NOTE", m_c9), ("C10", "NOTE", m_c10), ("C11", "NOTE", m_c11)]


def fkey(f):
    return json.dumps([f["code"], f["level"], f["title"], [(s["source"], s.get("value")) for s in f["sides"]]], sort_keys=True)


def findings(root):
    lock = os.path.join(os.path.dirname(HERE), "sources.lock.json")
    srcs = load_lock(lock, root)
    return analyze(build_snapshot(srcs))["findings"]


def main(src_dir):
    base = {fkey(f) for f in findings(src_dir)}
    rows = []
    for code, level, fn in CONTROLS:
        tmp = tempfile.mkdtemp(prefix="glnd-nc-")
        try:
            for name in os.listdir(src_dir):
                shutil.copytree(os.path.join(src_dir, name), os.path.join(tmp, name), ignore=shutil.ignore_patterns(".git"))
            fn(tmp)
            got = {fkey(f): f for f in findings(tmp)}
            new = [got[k] for k in got if k not in base]
            lost = [k for k in base if k not in got]
            ok = len(new) == 1 and new[0]["code"] == code and new[0]["level"] == level and not lost
            rows.append({"control": fn.__name__, "expect": "%s %s" % (code, level),
                         "new": ["%s %s: %s" % (f["code"], f["level"], f["title"]) for f in new], "lost": len(lost), "pass": ok})
        finally:
            shutil.rmtree(tmp)
    res = {"controls": rows, "passed": sum(r["pass"] for r in rows), "total": len(rows)}
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    print(json.dumps(r, indent=1))
    sys.exit(0 if r["passed"] == r["total"] else 1)
