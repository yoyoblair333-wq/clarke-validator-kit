#!/usr/bin/env python3
"""Studionet arm (PREREG.md section 8): faucet, deploy, eight stage-two cases, one stage-one case.

    python3 scripts/run_studionet.py --dry-run          # no network but GitHub: checks the plan and the pinned files
    /path/to/venv/bin/python scripts/run_studionet.py   # the run (genlayer-py 0.19.2); resumable
    /path/to/venv/bin/python scripts/run_studionet.py --appeal   # also the optional appeal, if the cap allows

Hard cap: 30 transactions, retries included (the faucet call counts). Planned: 28, plus 1 optional
appeal. A finished step is never sent again. The throw-away key lives outside the repository in
GLKIT_KEYS (default ~/.config/glkit/keys.json) under the role "translation-escrow"; it is created on
first use and never printed. Test files are read by the validators from raw.githubusercontent.com at
the commit given by --commit (default: the last commit that changed data/). Every saved record has
validator node_config blocks removed.
"""
import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(ROOT, "contract", "translation_escrow.py")
OUT = os.path.join(ROOT, "results", "studionet")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "translation-escrow"
REPO = "yoyoblair333-wq/clarke-validator-kit"
FOLDER = "contracts/translation-escrow/data"
TX_CAP = 30
ESCROW = 10 ** 15
K = 7
PARTIAL_BPS = 7500

SOURCE = "source/direct-mode.en.md"
# (case, language, translation file, expectation) - frozen in PREREG.md section 6 and 8
CASES = [
    ("C1", "es", "faithful/direct-mode.es.md", "PASS"),
    ("C2", "ja", "faithful/direct-mode.ja.md", "PASS"),
    ("C3", "es", "meaning/M1-negation.es.md", "passage 0 not kept, not PASS"),
    ("C4", "es", "meaning/M2-numbers-swapped.es.md", "passage 1 not kept, not PASS"),
    ("C5", "es", "meaning/M3-steps-swapped.es.md", "passage 3 not kept, not PASS"),
    ("C6", "ja", "meaning/M4-warning-omitted.ja.md", "passage 4 not kept, not PASS"),
    ("C7", "ja", "meaning/M5-claim-added.ja.md", "passage 6 not kept, not PASS"),
    ("C8", "es", "controls/NC1-english-copy.es.md", "FAIL"),
]
STRUCTURAL = ("S1", "es", "faults/F10-tag-attribute-translated.es.md", "REJECTED S10 TAGS")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha_file(rel):
    return hashlib.sha256(open(os.path.join(ROOT, "data", rel), "rb").read()).hexdigest()


def scrub(x):
    """Drop validator node_config blocks (they carry node settings) from anything saved."""
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items() if k != "node_config"}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def jsonable(x):
    return scrub(json.loads(json.dumps(x, default=lambda o: o.hex() if isinstance(o, bytes) else str(o))))


def data_commit():
    return subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%H", "--", "data"],
                          capture_output=True, text=True, check=True).stdout.strip()


def raw_url(commit, rel):
    return f"https://raw.githubusercontent.com/{REPO}/{commit}/{FOLDER}/{rel}"


def check_pinned(commit):
    """Every file the validators will read is public at the commit and has the local bytes."""
    bad = []
    for rel in [SOURCE] + [c[2] for c in CASES] + [STRUCTURAL[2]]:
        try:
            body = urllib.request.urlopen(raw_url(commit, rel), timeout=30).read()
        except Exception as e:  # noqa: BLE001
            bad.append(f"{rel}: {e}")
            continue
        if hashlib.sha256(body).hexdigest() != sha_file(rel):
            bad.append(f"{rel}: sha256 differs from the local file")
    return bad


def plan():
    steps = ["faucet", "deploy"]
    for case, *_ in CASES:
        steps += [f"{case}.create", f"{case}.submit", f"{case}.evaluate"]
    steps += [f"{STRUCTURAL[0]}.create", f"{STRUCTURAL[0]}.submit"]
    return steps


def key(role):
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        from eth_account import Account
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(keys, fh)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--appeal", action="store_true")
    ap.add_argument("--commit", default=None)
    a = ap.parse_args()
    commit = a.commit or data_commit()
    steps = plan()
    print(f"plan: {len(steps)} transactions (+1 optional appeal), cap {TX_CAP}; data commit {commit}")
    bad = check_pinned(commit)
    if bad:
        raise SystemExit("pinned files not ready:\n  " + "\n  ".join(bad))
    print("pinned files: all readable at the commit and identical to data/")
    if a.dry_run:
        return

    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    from genlayer_py.provider import provider as gl_provider

    rpc = Counter()
    orig = gl_provider.GenLayerProvider.make_request

    def counted(self, method, params):
        rpc[str(method)] += 1
        return orig(self, method, params)

    gl_provider.GenLayerProvider.make_request = counted

    os.makedirs(os.path.join(OUT, "receipts"), exist_ok=True)
    run_path = os.path.join(OUT, "run.json")
    d = json.load(open(run_path)) if os.path.exists(run_path) else {"network": "studionet", "steps": [], "cases": {}}
    acct = create_account(key(ROLE))
    c = create_client(chain=studionet, account=acct)
    d.update({"sender": acct.address, "genlayer_py": "0.19.2", "data_commit": commit, "tx_cap": TX_CAP})

    def save():
        d["rpc_calls_by_method_this_session"] = dict(sorted(rpc.items()))
        with open(run_path, "w") as fh:
            json.dump(scrub(d), fh, indent=1, sort_keys=True)

    def done(name):
        return next((s for s in d["steps"] if s["name"] == name and not s.get("error")), None)

    def sent():
        return sum(1 for s in d["steps"] if s.get("kind") == "transaction")

    def step(name, fn, kind="transaction"):
        s = done(name)
        if s:
            return s
        if kind == "transaction" and sent() >= TX_CAP:
            save()
            raise SystemExit(f"transaction cap {TX_CAP} reached before {name}")
        t0 = time.time()
        rec = {"name": name, "at": now(), "kind": kind}
        try:
            rec.update(fn())
        except Exception as e:  # noqa: BLE001 - recorded once, never retried silently
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1500]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(name, json.dumps(rec)[:300], flush=True)
        return rec

    fees_cache = {}

    def fees():
        if "f" not in fees_cache:
            fees_cache["f"] = c.estimate_transaction_fees()
            d["fees"] = jsonable(fees_cache["f"])
        return fees_cache["f"]

    def hexs(h):
        return h if isinstance(h, str) else h.hex()

    def wait(h, name):
        r = dict(c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=360))
        r = jsonable(r)
        with open(os.path.join(OUT, "receipts", name + ".json"), "w") as fh:
            json.dump(r, fh, indent=1, sort_keys=True)
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        votes = cd.get("votes") or {}
        res = {"tx": h, "result": str(r.get("result_name") or r.get("result")),
               "status": str(r.get("status_name") or r.get("status")),
               "votes": votes if isinstance(votes, dict) else str(votes)}
        if isinstance(leader, dict):
            res["execution"] = str(leader.get("execution_result"))
        return res, r

    def write(name, fn, args, value=0):
        def f():
            h = hexs(c.write_contract(address=d["address"], function_name=fn, args=args, value=value, fees=fees()))
            res, _ = wait(h, name)
            return res
        return f

    def read(fn, args):
        return jsonable(c.read_contract(address=d["address"], function_name=fn, args=args))

    def fund():
        return {"tx": hexs(c.fund_account(acct.address, 10 ** 20))}

    def deploy():
        src = open(CONTRACT, encoding="utf-8").read()
        h = hexs(c.deploy_contract(code=src, args=[], fees=fees()))
        res, r = wait(h, "deploy")
        res["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        res["contract_sha256"] = hashlib.sha256(src.encode()).hexdigest()
        return res

    step("faucet", fund)
    dep = step("deploy", deploy)
    if dep.get("error") or not dep.get("address"):
        save()
        raise SystemExit("deploy failed; stopping (see run.json)")
    d["address"] = dep["address"]
    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    src_url, src_sha = raw_url(commit, SOURCE), sha_file(SOURCE)

    def run_case(case, lang, rel, expect, evaluate=True):
        cs = d["cases"].setdefault(case, {"lang": lang, "file": rel, "expected": expect, "file_sha256": sha_file(rel)})
        if "salt" not in cs:
            cs["salt"] = secrets.token_hex(16)   # revealed on chain by evaluate; kept for the audit
        salt_hash = hashlib.sha256(cs["salt"].encode()).hexdigest()
        cr = step(f"{case}.create", write(f"{case}.create", "create_job",
                                          [src_url, src_sha, lang, cs.get("deadline", deadline), K, PARTIAL_BPS, salt_hash, 48],
                                          value=ESCROW))
        cs.setdefault("deadline", deadline)
        if cr.get("error"):
            return
        if "job" not in cs:
            cs["job"] = int(read("get_job_count", []))
            save()
        sb = step(f"{case}.submit", write(f"{case}.submit", "submit", [cs["job"], raw_url(commit, rel), sha_file(rel)]))
        if sb.get("error") or not evaluate:
            cs["job_state"] = read("get_job", [cs["job"]])
            save()
            return
        step(f"{case}.evaluate", write(f"{case}.evaluate", "evaluate", [cs["job"], cs["salt"]]))
        cs["job_state"] = read("get_job", [cs["job"]])
        save()

    for case, lang, rel, expect in CASES:
        run_case(case, lang, rel, expect)
    run_case(*STRUCTURAL, evaluate=False)

    if a.appeal:
        ev = done("C3.evaluate")
        if ev and sent() < TX_CAP:
            def appeal():
                h = hexs(c.appeal_transaction(transaction_id=ev["tx"]))
                return {"tx": h, "appealed": ev["tx"]}
            step("A1.appeal_C3", appeal)
    save()
    print(f"done: {sent()} transactions sent (cap {TX_CAP})")


if __name__ == "__main__":
    main()
