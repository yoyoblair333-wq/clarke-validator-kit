"""Live studionet runner (resumable): deploy PeerScores, post the matrix with its SHA-256, compute on chain.

    /tmp/glv/bin/python -m pps.live submit     -> data/live_run.json, data/live/<tx>.json (raw receipts)

Etiquette: one throttle spaces every HTTP request >= 2.6 s apart (< 25 a minute), a custom User-Agent, and a
hard cap of 10 transactions for the whole study (finished steps are never re-sent). The throw-away key lives in
~/.config/glkit/keys.json under role "peerpred", written only under an exclusive lock on keys.json.lock, and is
never printed or saved here.
"""
import argparse
import hashlib
import json
import os
import time

from . import DATA

RUN = os.path.join(DATA, "live_run.json")
RAW = os.path.join(DATA, "live")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "peerpred"
UA = "glkit-peer-prediction/1.0 (research; clarke-validator-kit)"
CAP = 10


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
    os.replace(tmp, path)


class Throttle:
    def __init__(self, gap):
        self.gap, self.last, self.count = gap, 0.0, 0

    def wait(self):
        d = self.last + self.gap - time.time()
        if d > 0:
            time.sleep(d)
        self.last = time.time()
        self.count += 1


def install_throttle(gap):
    import requests
    t = Throttle(gap)
    orig = requests.sessions.Session.request

    def request(self, *a, **kw):
        t.wait()
        kw.setdefault("timeout", 60)
        h = dict(kw.get("headers") or {})
        h["User-Agent"] = UA
        kw["headers"] = h
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    return t


def account(role=ROLE, keys_path=KEYS):
    """Throw-away key for `role`, created on first use under an exclusive lock (other kit tools share the file)."""
    import fcntl
    from eth_account import Account
    os.makedirs(os.path.dirname(keys_path), exist_ok=True)
    with open(keys_path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(keys_path)) if os.path.exists(keys_path) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            tmp = keys_path + "." + role + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, keys_path)
        return Account.from_key(keys[role])


def readable(x):
    return json.loads(json.dumps(x, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))


def returned_value(r):
    """The leader's returned value, as Studio gives it (payload.readable), parsed if it is JSON text."""
    cd = r.get("consensus_data") or {}
    lead = cd.get("leader_receipt") or []
    lead = lead if isinstance(lead, list) else [lead]
    for l in lead:
        res = l.get("result") if isinstance(l, dict) else None
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            v = res["payload"].get("readable")
            if isinstance(v, str):
                try:
                    return json.loads(v)
                except ValueError:
                    return v
            return v
    return None


def compact(r):
    cd = r.get("consensus_data") or {}
    votes = cd.get("votes") if isinstance(cd, dict) else None
    lc = r.get("lifecycle") or {}
    return {"status": r.get("status_name") or r.get("status") or lc.get("state"), "outcome": lc.get("outcome"),
            "result": r.get("result_name") or r.get("result"), "leader_only": r.get("leader_only"),
            "rotations": r.get("rotation_count"),
            "contract_address": r.get("to_address") if r.get("type") != 1 else None,
            "votes": {k.lower(): str(v) for k, v in votes.items()} if isinstance(votes, dict) else None,
            "returned": returned_value(r)}


class Live:
    def __init__(self, gap):
        self.throttle = install_throttle(gap)
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        acct = account()
        self.c = create_client(chain=studionet, account=create_account(acct.key.hex()))
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "chain_id": 61999, "api": "https://studio.genlayer.com/api", "steps": [],
            "budget": CAP}
        os.makedirs(RAW, exist_ok=True)
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:                       # Studio funds on request; not fatal
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        self.d["requests_made_last_session"] = self.throttle.count
        dump(RUN, self.d)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name and s.get("tx") and s.get("decided_at")), None)

    def retry(self, fn, tries=6):
        for i in range(tries):
            try:
                return fn()
            except Exception as e:
                if i == tries - 1:
                    raise
                print("  retry:", str(e)[:160], flush=True)
                time.sleep(15)

    def send(self, name, fn, extra):
        s = self.done(name)
        if s:
            return s
        pending = next((s for s in self.d["steps"] if s["name"] == name and s.get("tx")), None)
        if pending is None:
            if sum(1 for s in self.d["steps"] if s.get("tx")) >= CAP:
                raise SystemExit(f"transaction cap {CAP} reached")
            h = fn()                                    # never retried: a retry could send a second transaction
            h = h if isinstance(h, str) else h.hex()
            h = h if h.startswith("0x") else "0x" + h
            pending = {"name": name, "tx": h, "sent_at": now()}
            pending.update(extra)
            self.d["steps"].append(pending)
            self.save()
        h = pending["tx"]
        r = self.retry(lambda: self.c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                                    interval=8000, retries=150))
        r = readable(dict(r))
        dump(os.path.join(RAW, h + ".json"), r)
        pending.update(compact(r))
        pending["decided_at"] = now()
        self.save()
        ret = pending.get("returned")
        print(name, pending.get("result"), "rot", pending.get("rotations"), "->",
              {k: ret.get(k) for k in ("matrix_sha256", "rows", "pairs", "S")} if isinstance(ret, dict) else str(ret)[:120],
              flush=True)
        return pending


def submit(gap=2.6, repeat=True):
    src = open(os.path.join(os.path.dirname(DATA), "contracts", "peer_scores.py")).read()
    matrix = open(os.path.join(DATA, "matrix.csv")).read()
    msha = hashlib.sha256(matrix.encode()).hexdigest()
    live = Live(gap)
    live.d.update({"contract_sha256": hashlib.sha256(src.encode()).hexdigest(), "matrix_sha256": msha})
    dep = live.send("deploy", lambda: live.c.deploy_contract(code=src, args=[], fees=live.c.estimate_transaction_fees()),
                    {"method": "deploy", "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    addr = live.d.get("contract") or dep.get("contract_address")
    if not addr:
        r = live.retry(lambda: live.c.get_transaction(transaction_hash=dep["tx"]))
        r = readable(dict(r))
        addr = (r.get("data") or {}).get("contract_address") or r.get("to_address")
    live.d["contract"] = addr
    live.save()
    live.send("post_matrix", lambda: live.c.write_contract(address=addr, function_name="post_matrix", args=[matrix, msha],
                                                           fees=live.c.estimate_transaction_fees()),
              {"method": "post_matrix", "args_sha256": hashlib.sha256(json.dumps([matrix, msha]).encode()).hexdigest()})
    live.send("compute", lambda: live.c.write_contract(address=addr, function_name="compute", args=[],
                                                       fees=live.c.estimate_transaction_fees()), {"method": "compute"})
    if repeat:
        live.send("compute_repeat", lambda: live.c.write_contract(address=addr, function_name="compute", args=[],
                                                                  fees=live.c.estimate_transaction_fees()),
                  {"method": "compute"})
    live.d["finished_at"] = now()
    live.save()


def fixup():
    """Recompute each step's compact fields from the saved raw receipt (no network)."""
    d = json.load(open(RUN))
    for s in d["steps"]:
        p = os.path.join(RAW, s["tx"] + ".json")
        if os.path.exists(p):
            s.update(compact(json.load(open(p))))
    dump(RUN, d)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("submit")
    s.add_argument("--gap", type=float, default=2.6)
    s.add_argument("--no-repeat", action="store_true")
    sp.add_parser("fixup")
    a = ap.parse_args(argv)
    if a.cmd == "fixup":
        fixup()
    else:
        submit(max(a.gap, 2.4), not a.no_repeat)


if __name__ == "__main__":
    main()
