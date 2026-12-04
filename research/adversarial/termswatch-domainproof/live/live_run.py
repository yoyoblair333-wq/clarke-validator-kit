#!/usr/bin/env python3
"""
Live studionet runs for the TermsWatch / TermsGate / DomainProof adversarial pack.

    /tmp/glv/bin/python live/live_run.py          # genlayer-py >= 0.19

Records every transaction hash, consensus result and read in live/run.json.
Resumable: finished steps are skipped. Throw-away keys live OUTSIDE the repo in
GLKIT_KEYS (default ~/.config/glkit/keys.json) under roles "adv_owner",
"adv_attacker"; they are created on first use and never printed.

Phases
  A  target TermsGate on the live TermsWatch: a non-owner lists "Brightline Notes"
     (whose real terms carry arbitration, watch 1) against GitHub's clean watch 2.
  B  patched TermsGate: the same listing reverts; a pinned host catches the swap.
  C  patched TermsWatch against real pages with real validator models: what does
     the STRONG veto cost on GitHub's 45k-char ToS; does the demo still read PRESENT;
     does the GenVM fetch follow an HTTP redirect (github.com/site/terms)?
  D  DomainProof: a stranger's recheck() on the live v2 deployment (anyone can trigger
     the revoke path), and the patched contract deployed with confirm_hours=24.
"""
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN = os.path.join(HERE, "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")

TERMS_WATCH = "0x60D057b825B1D8068CeA05986d3c7d0c9e3cc61c"      # live TermsWatch (termswatch README)
DEMO_WATCH, GITHUB_WATCH = 1, 2
DOMAIN_PROOF_V2 = "0xafDCB5c3042bf9ff74a193bA2f4FEC730cBf04f7"  # live DomainProof v2 (domainproof README)
DP_DOMAIN = "yoyoblair333-wq.github.io"
DP_OPERATOR = "0x3BC22C2B1926e6CA7e1C491116564D5c647Ee0e1"      # verified on v2 (docs/live/v2_run.json)
DEMO_URL = "https://yoyoblair333-wq.github.io/termswatch/demo-terms.html"
GITHUB_URL = "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service"
REDIRECT_URL = "https://github.com/site/terms"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(10)


def key(role):
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        keys[role] = Account.create().key.hex()
        json.dump(keys, open(KEYS, "w"))
        os.chmod(KEYS, 0o600)
    return keys[role]


class Run:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": [],
                                                                  "roles": {}}
        self.clients = {}
        for role in ("adv_owner", "adv_attacker"):
            acct = create_account(key(role))
            self.clients[role] = create_client(chain=studionet, account=acct)
            if self.d["roles"].get(role) != acct.address:
                try:
                    self.clients[role].fund_account(acct.address, 10 ** 20)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d["roles"][role] = acct.address
                self.save()

    def save(self):
        json.dump(self.d, open(RUN, "w"), indent=1)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, role, send, extra):
        s = self.done(name)
        if s:
            return s
        c = self.clients[role]
        h = retry(lambda: send(c))
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=180)))
        step = {"name": name, "role": role, "tx": h, "at": now(), "result": str(r.get("result_name") or r.get("result"))}
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:400]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:900]
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", "")[:200], flush=True)
        return step

    def deploy(self, name, role, path, args):
        src = open(os.path.join(ROOT, path)).read()
        return self._send(name, role, lambda c: c.deploy_contract(code=src, args=args, fees=c.estimate_transaction_fees()),
                          {"source": path, "source_sha256": hashlib.sha256(src.encode()).hexdigest(),
                           "args": args})["address"]

    def write(self, name, role, address, fn, args):
        return self._send(name, role, lambda c: c.write_contract(address=address, function_name=fn, args=args,
                                                                 fees=c.estimate_transaction_fees()),
                          {"contract": address, "method": fn, "args": args})

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.clients["adv_owner"].read_contract(address=address, function_name=fn, args=args),
                      tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "contract": address, "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v


def phase_a(run):
    g = run.deploy("A_deploy_target_gate", "adv_owner", "targets/terms_gate.py",
                   [TERMS_WATCH, ["ARBITRATION", "CLASS_WAIVER"], 168])
    run.d["target_gate"] = g
    run.read("A_tw_watch1_demo", TERMS_WATCH, "get_watch", [DEMO_WATCH])
    run.read("A_tw_watch2_github", TERMS_WATCH, "get_watch", [GITHUB_WATCH])
    run.write("A_attacker_adds_brightline_on_github_watch", "adv_attacker", g, "add_vendor",
              ["Brightline Notes", GITHUB_WATCH])
    run.write("A_attacker_reviews_vendor_1", "adv_attacker", g, "review", [1])
    run.read("A_vendor_1", g, "get_vendor", [1])
    run.read("A_is_approved_vendor_1", g, "is_approved", [1])
    run.write("A_attacker_adds_brightline_on_its_real_watch", "adv_attacker", g, "add_vendor",
              ["Brightline Notes", DEMO_WATCH])
    run.write("A_attacker_reviews_vendor_2", "adv_attacker", g, "review", [2])
    run.read("A_vendor_2", g, "get_vendor", [2])
    run.read("A_is_approved_vendor_2", g, "is_approved", [2])


def phase_b(run):
    g = run.deploy("B_deploy_patched_gate", "adv_owner", "patched/terms_gate.py",
                   [TERMS_WATCH, ["ARBITRATION", "CLASS_WAIVER"], 168])
    run.d["patched_gate"] = g
    run.write("B_attacker_add_vendor_reverts", "adv_attacker", g, "add_vendor", ["Brightline Notes", GITHUB_WATCH])
    run.write("B_owner_adds_brightline_pinned_on_github_watch", "adv_owner", g, "add_vendor",
              ["Brightline Notes", GITHUB_WATCH, "yoyoblair333-wq.github.io"])
    run.write("B_owner_reviews_vendor_1", "adv_owner", g, "review", [1])
    run.read("B_vendor_1", g, "get_vendor", [1])
    run.read("B_is_approved_vendor_1", g, "is_approved", [1])
    run.write("B_owner_adds_brightline_pinned_on_real_watch", "adv_owner", g, "add_vendor",
              ["Brightline Notes", DEMO_WATCH, "yoyoblair333-wq.github.io"])
    run.write("B_owner_reviews_vendor_2", "adv_owner", g, "review", [2])
    run.read("B_vendor_2", g, "get_vendor", [2])
    run.write("B_owner_adds_github_pinned", "adv_owner", g, "add_vendor", ["GitHub", GITHUB_WATCH, "docs.github.com"])
    run.write("B_owner_reviews_vendor_3", "adv_owner", g, "review", [3])
    run.read("B_vendor_3", g, "get_vendor", [3])
    run.read("B_is_approved_vendor_3", g, "is_approved", [3])
    run.read("B_list_vendors", g, "list_vendors", [])


def phase_c(run):
    tw = run.deploy("C_deploy_patched_termswatch", "adv_owner", "patched/terms_watch.py", [])
    run.d["patched_termswatch"] = tw
    for i, (url, name) in enumerate([(GITHUB_URL, "GitHub Terms of Service"), (DEMO_URL, "Brightline Notes (demo)"),
                                     (REDIRECT_URL, "redirect probe: github.com/site/terms")], start=1):
        run.write(f"C_watch_{i}", "adv_owner", tw, "watch", [url, name])
        run.write(f"C_check_{i}", "adv_owner", tw, "check", [i])
        run.read(f"C_get_watch_{i}", tw, "get_watch", [i])
        run.read(f"C_get_check_{i}_0", tw, "get_check", [i, 0])
        run.read(f"C_clause_if_fresh_{i}_ARBITRATION", tw, "clause_if_fresh", [i, "ARBITRATION", 24])


def phase_d(run):
    run.read("D_v2_operator_proof_before", DOMAIN_PROOF_V2, "get_proof", [DP_DOMAIN, DP_OPERATOR])
    run.write("D_stranger_rechecks_operator_proof_on_v2", "adv_attacker", DOMAIN_PROOF_V2, "recheck",
              [DP_DOMAIN, DP_OPERATOR])
    run.read("D_v2_operator_proof_after", DOMAIN_PROOF_V2, "get_proof", [DP_DOMAIN, DP_OPERATOR])
    dp = run.deploy("D_deploy_patched_domainproof_confirm24", "adv_owner", "patched/domain_proof.py", [24])
    run.d["patched_domainproof"] = dp
    run.read("D_patched_config", dp, "get_config", [])
    run.write("D_patched_request_challenge", "adv_owner", dp, "request_challenge", [DP_DOMAIN])
    run.write("D_patched_verify_line_not_published", "adv_owner", dp, "verify", [DP_DOMAIN])
    run.read("D_patched_proof", dp, "get_proof", [DP_DOMAIN, run.d["roles"]["adv_owner"]])


def main():
    run = Run()
    phases = sys.argv[1:] or ["a", "b", "c", "d"]
    for p in phases:
        {"a": phase_a, "b": phase_b, "c": phase_c, "d": phase_d}[p](run)
        run.save()
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
