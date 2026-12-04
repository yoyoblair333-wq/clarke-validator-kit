#!/usr/bin/env python3
"""
Live run of the RepoFacts example contract on GenLayer studionet.

Deploys contracts/repo_facts.py, sends real transactions (the validators fetch the real
api.github.com, github.com and raw.githubusercontent.com endpoints, unauthenticated) and records every transaction hash, consensus result and
read in docs/live/run.json. Resumable: finished steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. The throw-away signing key is created on first run and kept OUTSIDE
the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). It is never printed.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = "repo_facts.py"
ROLE = "glgit"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                      # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(10)


class Run:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[ROLE] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        acct = create_account(keys[ROLE])
        self.c = create_client(chain=studionet, account=acct)
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        json.dump(self.d, open(RUN, "w"), indent=1)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, send, extra):
        s = self.done(name)
        if s:
            return s
        h = retry(send)
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=120)))
        step = {"name": name, "tx": h, "at": now(), "result": str(r.get("result_name") or r.get("result"))}
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:300]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:500]      # the method's return value
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", ""), flush=True)
        return step

    def deploy(self, name):
        src = open(os.path.join(ROOT, "contracts", CONTRACT)).read()
        return self._send(name, lambda: self.c.deploy_contract(
            code=src, args=[], fees=self.c.estimate_transaction_fees()),
            {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args):
        return self._send(name, lambda: self.c.write_contract(
            address=address, function_name=fn, args=args, fees=self.c.estimate_transaction_fees()),
            {"method": fn, "args": args})

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.c.read_contract(address=address, function_name=fn, args=args), tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v


def main():
    run = Run()
    a = run.deploy("deploy_repo_facts")
    O, R = "octocat", "Hello-World"
    SHA = "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d"
    NOSHA = "0000000000000000000000000000000000000001"
    KIT = ("yoyoblair333-wq", "clarke-validator-kit", "51e1d398760a6198ae513a724093bd62b0df3eb1")
    # commits
    run.write("record_commit_exists", a, "record_commit", [O, R, SHA])
    run.read("fact_commit", a, "fact", ["commit", f"octocat/hello-world@{SHA}"])
    run.write("record_commit_that_does_not_exist", a, "record_commit", [O, R, NOSHA])
    run.read("fact_commit_missing_not_stored", a, "fact", ["commit", f"octocat/hello-world@{NOSHA}"])
    # file bytes at a pinned commit (raw.githubusercontent.com, not the API)
    run.write("record_file_readme", a, "record_file", [O, R, SHA, "README"])
    run.read("fact_file_readme", a, "fact", ["file", f"octocat/hello-world@{SHA}:README"])
    run.write("record_file_that_does_not_exist", a, "record_file", [O, R, SHA, "NOPE"])
    run.write("record_file_glfeeds_in_this_repo", a, "record_file", [KIT[0], KIT[1], KIT[2], "integrations/glfeeds/glfeeds.py"])
    run.read("fact_file_glfeeds", a, "fact", ["file", f"{KIT[0]}/{KIT[1]}@{KIT[2]}:integrations/glfeeds/glfeeds.py"])
    # pull requests
    run.write("record_pr_6_merged", a, "record_pr", [O, R, 6])
    run.read("fact_pr_6", a, "fact", ["pr", "octocat/hello-world#6"])
    run.write("record_pr_1_closed_unmerged", a, "record_pr", [O, R, 1])
    run.read("fact_pr_1_not_stored", a, "fact", ["pr", "octocat/hello-world#1"])
    # releases
    run.write("record_release_by_tag", a, "record_release", ["genlayerlabs", "genvm", "v0.3.0-rc7"])
    run.read("fact_release", a, "fact", ["release", "genlayerlabs/genvm@v0.3.0-rc7"])
    run.write("check_latest_release", a, "check_latest_release", ["genlayerlabs", "genvm"])
    run.read("fact_latest", a, "fact", ["latest", "genlayerlabs/genvm"])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
