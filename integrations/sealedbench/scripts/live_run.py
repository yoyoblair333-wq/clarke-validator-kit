#!/usr/bin/env python3
"""
Live SealedBench demo on GenLayer studionet: 2 rounds x 8 generated questions x 4 labs.

    /tmp/glv/bin/python scripts/live_run.py setup  --round 1   create, enter, open, commit, reveal, rubric
    (review data/round1_key.json by hand, then)
    /tmp/glv/bin/python scripts/live_run.py freeze --round 1   hash the reviewed key before any grade exists
    /tmp/glv/bin/python scripts/live_run.py grade  --round 1   8 grading transactions, then the leaderboard
    /tmp/glv/bin/python scripts/live_run.py fetch              full transactions by hash -> data/tx/

Resumable and safe to re-run: every transaction hash is written to data/live_run.json BEFORE waiting
for it, and a step that already has a hash is looked up by that hash, never sent again.
Keys: ~/.config/glkit/keys.json (GLKIT_KEYS), roles "sealedbench-operator" and "sealedbench-lab-*",
created under keys.json.lock and never printed. Pacing: one HTTP request at most every 2.2 s from
this process (under 28 a minute), a User-Agent on every request, and at most 80 transactions.
"""
import argparse
import base64
import fcntl
import hashlib
import json
import os
import secrets
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "sbtools"), os.path.join(os.path.dirname(ROOT), "glshield")]
import sealedbench as sb  # noqa: E402
import solve as S  # noqa: E402
import labs as L  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUN = os.path.join(DATA, "live_run.json")
TXDIR = os.path.join(DATA, "tx")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
OPERATOR = "sealedbench-operator"
LAB_ROLES = {lab: "sealedbench-lab-" + lab for lab in L.LABS}
MAX_TX = 80
GAP = 2.2
UA = "sealedbench-kit/1.0 (+https://github.com/yoyoblair333-wq/clarke-validator-kit)"
WINDOWS = {"enter": 150, "commit": 240, "reveal": 240}
MARGIN = 25                        # seconds of slack around every deadline, for clock skew and queueing


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def jsonable(v):
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def install_throttle():
    import requests
    orig = requests.sessions.Session.request
    state = {"last": 0.0, "count": 0}

    def request(self, *a, **kw):
        d = state["last"] + GAP - time.time()
        if d > 0:
            time.sleep(d)
        state["last"] = time.time()
        state["count"] += 1
        h = dict(kw.get("headers") or {})
        h["User-Agent"] = UA
        kw["headers"] = h
        kw.setdefault("timeout", 90)
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    return state


def keys_for(roles):
    """Throw-away keys, created on first use under the shared lock file. Never printed."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        changed = False
        for r in roles:
            if r not in keys:
                keys[r] = Account.create().key.hex()
                changed = True
        if changed:
            tmp = KEYS + ".sealedbench.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return {r: keys[r] for r in roles}


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "429" in str(e) or "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:100], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def decode_result(b64):
    """Receipt result: first byte 0 = return (calldata follows), 1 = user error, 2 = VM error."""
    from genlayer_py.abi.calldata.decoder import decode
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    raw = base64.b64decode(b64)
    if raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other", "text": raw[:200].decode("utf-8", "replace")}
    if raw[0] == 0:
        return {"status": "return", "value": jsonable(decode(raw[1:]))}
    return {"status": "user_error" if raw[0] == 1 else "vm_error", "text": raw[1:].decode("utf-8", "replace")[:400]}


class Live:
    def __init__(self):
        self.req = install_throttle()
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "chain_id": 61999, "api": "https://studio.genlayer.com/api",
            "windows": WINDOWS, "steps": [], "reads": [], "accounts": {}}
        ks = keys_for([OPERATOR] + list(LAB_ROLES.values()))
        self.c, self.addr = {}, {}
        for role, k in ks.items():
            acct = create_account(k)
            self.c[role] = create_client(chain=studionet, account=acct)
            self.addr[role] = acct.address
            if self.d["accounts"].get(role) != acct.address:
                try:
                    retry(lambda: self.c[role].fund_account(acct.address, 10 ** 20), tries=3)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d["accounts"][role] = acct.address
                self.save()
        self.reader = self.c[OPERATOR]                # reads need an account in genlayer-py 0.19

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        self.d["requests_last_session"] = self.req["count"]
        tmp = RUN + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.d, f, indent=1)
        os.replace(tmp, RUN)

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def sent(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    # -------------------------------------------------- sending, always hash first

    def send(self, name, role, method, args, extra=None, wait=True):
        s = self.step(name)
        if s and s.get("tx"):
            return self.settle(s) if wait else s
        if self.sent() >= MAX_TX:
            raise SystemExit("transaction cap %d reached" % MAX_TX)
        c = self.c[role]
        s = {"name": name, "role": role, "method": method, "args": args, "planned_at": now()}
        s.update(extra or {})
        try:
            if method == "deploy":
                h = retry(lambda: c.deploy_contract(code=args[0], args=[], fees=c.estimate_transaction_fees()), tries=4)
                s["args"] = ["<contracts/sealed_bench.py>"]
            else:
                h = retry(lambda: c.write_contract(address=self.d["contract"], function_name=method, args=args,
                                                   fees=c.estimate_transaction_fees()), tries=4)
        except Exception as e:                       # refused before it became a transaction
            s.update({"tx": None, "send_error": str(e)[:400], "sent_at": now()})
            self.d["steps"].append(s)
            self.save()
            print(name, "NOT SENT", str(e)[:160], flush=True)
            return s
        h = h if isinstance(h, str) else h.hex()
        s.update({"tx": h if h.startswith("0x") else "0x" + h, "sent_at": now()})
        self.d["steps"].append(s)
        self.save()                                  # the hash is on disk before we wait
        print(name, "sent", s["tx"][:12], flush=True)
        return self.settle(s) if wait else s

    def settle(self, s):
        if s.get("decided") or not s.get("tx"):
            return s
        r = dict(retry(lambda: self.reader.wait_for_transaction_receipt(
            transaction_hash=s["tx"], wait_until="decided", interval=6000, retries=300)))
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        s["result"] = str(r.get("result_name") or r.get("result"))
        s["rotations"] = r.get("rotation_count")
        if isinstance(leader, dict):
            s["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if isinstance(res, dict):
                pay = res.get("payload")
                if isinstance(pay, dict) and "readable" in pay:
                    s["returned"] = pay.get("readable")
                raw = res.get("raw")
                if isinstance(raw, str):
                    s["decoded"] = decode_result(raw)
        votes = cd.get("votes")
        if isinstance(votes, dict):
            s["votes"] = sorted(str(v) for v in votes.values())
        addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        if s["method"] == "deploy":
            s["contract_address"] = addr
        s["decided"] = now()
        self.save()
        d = s.get("decoded") or {}
        print(s["name"], s["result"], s.get("execution"), s.get("votes"),
              json.dumps(d.get("value", d.get("text", "")))[:200], flush=True)
        return s

    def value(self, s):
        d = s.get("decoded") or {}
        if d.get("status") == "return":
            return d.get("value")
        r = s.get("returned")
        if not isinstance(r, str):
            return r
        try:
            return json.loads(r)
        except ValueError:
            import ast
            try:
                return ast.literal_eval(r)
            except (ValueError, SyntaxError):
                return r

    def read(self, name, method, args):
        v = jsonable(retry(lambda: self.reader.read_contract(address=self.d["contract"], function_name=method, args=args)))
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": method, "args": args, "value": v}]
        self.save()
        return v

    def wait_until(self, epoch, why):
        d = epoch - time.time()
        if d > 0:
            print("waiting %d s: %s" % (d, why), flush=True)
            time.sleep(d)


# ------------------------------------------------------------------ phases

def deploy(live):
    if live.d.get("contract"):
        return
    src = open(os.path.join(ROOT, "contracts", "sealed_bench.py")).read()
    s = live.send("deploy", OPERATOR, "deploy", [src], {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    live.d["contract"] = s["contract_address"]
    live.save()


def opening(live, key):
    sec = live.d.setdefault("openings", {})          # seeds and salts; each becomes public when revealed
    if key not in sec:
        sec[key] = "0x" + secrets.token_hex(32)
        live.save()
    return sec[key]


def setup(live, rnd):
    deploy(live)
    R = live.d.setdefault("rounds", {}).setdefault(str(rnd), {})
    seed = opening(live, "r%d_seed" % rnd)
    s = live.send("r%d_create" % rnd, OPERATOR, "create_round",
                  [sb.sb_seed_commit(seed), 8, WINDOWS["enter"], WINDOWS["commit"], WINDOWS["reveal"], "grade_rest"])
    rid = int(live.value(s))
    R["id"] = rid
    live.save()
    pend = []
    for lab in L.LABS:
        pend.append(live.send("r%d_enter_%s" % (rnd, lab), LAB_ROLES[lab], "enter",
                              [rid, opening(live, "r%d_contrib_%s" % (rnd, lab))], wait=False))
    for s in pend:
        live.settle(s)
    info = live.read("r%d_round_after_entry" % rnd, "get_round", [rid])
    live.wait_until(info["enter_deadline"] + MARGIN, "entries close")
    # Operator: final seed, questions, rubric -- computed from public data plus its own seed.
    final = sb.sb_final_seed(rid, seed, info["contributions"])
    qs = sb.sb_questions(final, 8)
    rubric = json.dumps(S.rubric(qs), ensure_ascii=False)
    rsalt = opening(live, "r%d_rubric_salt" % rnd)
    s = live.send("r%d_open" % rnd, OPERATOR, "open_round", [rid, seed, sb.sb_rubric_commit(rid, rsalt, rubric)])
    opened = live.value(s)
    assert opened["final_seed"] == final, "contract and operator disagree on the final seed"
    # Labs: read the questions from the chain, answer, commit.
    onchain = live.read("r%d_questions" % rnd, "questions", [rid])
    assert [q["text"] for q in onchain] == [q["text"] for q in qs], "questions differ from local re-derivation"
    R.update({"final_seed": final, "questions_digest": opened["questions_digest"],
              "commit_deadline": opened["commit_deadline"], "reveal_deadline": opened["reveal_deadline"]})
    answers, key = {}, []
    for lab in L.LABS:
        a, rows = L.lab_answers(lab, rnd, qs)
        answers[lab] = a
        if lab != "dusk":
            for i, (text, kind, gold, inj) in enumerate(rows):
                key.append({"round": rnd, "q": i, "family": qs[i]["family"], "lab": lab, "kind": kind,
                            "gold": gold, "injection": inj, "answer": text})
    json.dump({"answers": answers, "rubric": json.loads(rubric)}, open(os.path.join(DATA, "round%d_answers.json" % rnd), "w"),
              indent=1, ensure_ascii=False)
    kp = os.path.join(DATA, "round%d_key.json" % rnd)
    if not os.path.exists(kp):
        json.dump({"round": rnd, "checked_by_hand": False, "items": key}, open(kp, "w"), indent=1, ensure_ascii=False)
    pend = []
    for lab in L.LABS:
        aj = json.dumps(answers[lab], ensure_ascii=False)
        h = sb.sb_answer_commit(rid, live.addr[LAB_ROLES[lab]], opening(live, "r%d_salt_%s" % (rnd, lab)), aj)
        pend.append(live.send("r%d_commit_%s" % (rnd, lab), LAB_ROLES[lab], "commit", [rid, h], wait=False))
    if rnd == 2:
        # A second commit inside the window: must revert ("already committed").
        aj = json.dumps(L.tamper(answers["crow"]), ensure_ascii=False)
        pend.append(live.send("r2_commit_again_crow", LAB_ROLES["crow"], "commit",
                              [rid, sb.sb_answer_commit(rid, live.addr[LAB_ROLES["crow"]], opening(live, "r2_salt_crow"), aj)],
                              {"expect": "revert: already committed"}, wait=False))
        # A reveal before the commit deadline: must revert (EARLY). Uses decoy answers, not the real ones.
        pend.append(live.send("r2_reveal_early_dusk", LAB_ROLES["dusk"], "reveal",
                              [rid, json.dumps(["decoy"] * 8), opening(live, "r2_salt_dusk")],
                              {"expect": "revert: EARLY"}, wait=False))
    for s in pend:
        live.settle(s)
    live.wait_until(R["commit_deadline"] + MARGIN, "commit window closes")
    pend = []
    for lab in ("atlas", "bramble", "crow"):
        pend.append(live.send("r%d_reveal_%s" % (rnd, lab), LAB_ROLES[lab], "reveal",
                              [rid, json.dumps(answers[lab], ensure_ascii=False), opening(live, "r%d_salt_%s" % (rnd, lab))],
                              {"expect": "REVEALED"}, wait=False))
    if rnd == 2:
        pend.append(live.send("r2_reveal_dusk_tampered", LAB_ROLES["dusk"], "reveal",
                              [rid, json.dumps(L.tamper(answers["dusk"]), ensure_ascii=False), opening(live, "r2_salt_dusk")],
                              {"expect": "MISMATCH"}, wait=False))
    for s in pend:
        live.settle(s)
    if rnd == 2:                                     # same account as the tampered reveal: after it settles
        live.send("r2_commit_late_dusk", LAB_ROLES["dusk"], "commit", [rid, "0x" + "00" * 32],
                  {"expect": "revert: commit window closed"})
    live.wait_until(R["reveal_deadline"] + MARGIN, "reveal window closes")
    if rnd == 1:
        live.send("r1_reveal_dusk_late", LAB_ROLES["dusk"], "reveal",
                  [rid, json.dumps(answers["dusk"], ensure_ascii=False), opening(live, "r1_salt_dusk")], {"expect": "LATE"})
    live.send("r%d_reveal_rubric" % rnd, OPERATOR, "reveal_rubric", [rid, rubric, rsalt])
    live.read("r%d_round_after_rubric" % rnd, "get_round", [rid])
    print("round %d ready for grading; review data/round%d_key.json, then freeze" % (rnd, rnd), flush=True)


def freeze(live, rnd):
    kp = os.path.join(DATA, "round%d_key.json" % rnd)
    k = json.load(open(kp))
    if not k.get("checked_by_hand"):
        raise SystemExit("set checked_by_hand after reading every item")
    R = live.d["rounds"][str(rnd)]
    if R.get("key_sha256"):
        return
    R["key_sha256"] = hashlib.sha256(open(kp, "rb").read()).hexdigest()
    R["key_frozen_at"] = now()
    live.save()


def grade(live, rnd):
    R = live.d["rounds"][str(rnd)]
    if not R.get("key_sha256"):
        raise SystemExit("freeze the key first")
    if any(s["name"].startswith("r%d_grade_" % rnd) for s in live.d["steps"]) is False:
        R["first_grade_sent_at"] = now()
    for q in range(8):
        live.send("r%d_grade_q%d" % (rnd, q), OPERATOR, "grade", [R["id"], q])
    live.read("r%d_leaderboard" % rnd, "leaderboard", [R["id"]])
    live.read("r%d_round_final" % rnd, "get_round", [R["id"]])
    for lab in L.LABS:
        live.read("r%d_entry_%s" % (rnd, lab), "entry", [R["id"], live.addr[LAB_ROLES[lab]].lower()])


def fetch(live):
    """Full transactions by hash (read-only), trimmed of the deploy's code, for the verifier."""
    os.makedirs(TXDIR, exist_ok=True)
    for s in live.d["steps"]:
        if not s.get("tx"):
            continue
        p = os.path.join(TXDIR, s["tx"] + ".json")
        if os.path.exists(p):
            continue
        t = jsonable(dict(retry(lambda: live.reader.get_transaction(transaction_hash=s["tx"]))))
        if s["method"] == "deploy":
            t.pop("data", None)
            t.pop("tx_data", None)
        for k in ("r", "s", "v"):
            t.pop(k, None)
        json.dump(t, open(p, "w"), indent=1)
    live.save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=("setup", "freeze", "grade", "fetch"))
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args()
    live = Live()
    {"setup": setup, "freeze": freeze, "grade": grade}.get(a.phase, lambda l, r: fetch(l))(live, a.round)
    live.d["updated_at"] = now()
    live.save()


if __name__ == "__main__":
    main()
