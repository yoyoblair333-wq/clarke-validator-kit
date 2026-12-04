"""Live studionet runner (resumable). Deploys AtlasClaims and certifies every claim in data/claims.json.

    /tmp/glv/bin/python -m atlas.live submit     -> data/live_run.json  (skips finished steps)
    /tmp/glv/bin/python -m atlas.live history    -> data/history.json   (every round of every certify tx)

Etiquette: one throttle spaces every HTTP request >= 2.6 s apart (< 25 a minute), a custom User-Agent,
a hard cap on transactions (default 30, the study budget is 100). The throw-away key lives in
~/.config/glkit/keys.json under role "receipts-atlas", written only under an exclusive lock on
keys.json.lock, and is never printed.
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
RUN = os.path.join(DATA, "live_run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "receipts-atlas"
UA = "glkit-receipts-atlas/1.0 (research; clarke-validator-kit)"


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


def compact_receipt(r):
    """Keep what the study needs from a receipt (status, votes, seats, returned record), via our own decoder."""
    sys.path.insert(0, HERE)
    from atlas import decode as D
    r = readable(dict(r))
    nt = D.normalize_tx(r)
    cd = D._lit(r.get("consensus_data")) or {}
    lead = D._as_list(cd.get("leader_receipt")) if isinstance(cd, dict) else []
    ret = None
    if lead:
        res = D._lit(lead[0].get("result"))
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            ret = res["payload"].get("readable")
    ret = parse_returned(ret)
    votes = cd.get("votes") if isinstance(cd, dict) else None
    return {"status": r.get("status_name") or r.get("status"), "result": r.get("result_name") or r.get("result"),
            "rotations": r.get("rotation_count"), "contract_address": nt["contract"] or (r.get("data") or {}).get("contract_address"),
            "votes": {k.lower(): str(v) for k, v in votes.items()} if isinstance(votes, dict) else None,
            "seats": [{k: s[k] for k in ("role", "address", "configured_model", "vote", "execution_result",
                                          "processing_ms", "tokens_in", "tokens_out")}
                      for rd in nt["rounds"] for s in rd["seats"]],
            "returned": ret}


def parse_returned(v):
    """Studio gives the returned record as a JSON string; keep it as an object."""
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def fixup(paths=("live_run.json", "live_run_attempt1.json", "live_run_attempt2.json")):
    """Parse returned records saved as JSON strings by an earlier version of this runner (no network)."""
    for name in paths:
        p = os.path.join(DATA, name)
        if os.path.exists(p):
            d = json.load(open(p))
            for st in d["steps"]:
                if "returned" in st:
                    st["returned"] = parse_returned(st["returned"])
            dump(p, d)


class Live:
    def __init__(self, max_tx, gap):
        self.throttle = install_throttle(gap)
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        acct = account()
        self.c = create_client(chain=studionet, account=create_account(acct.key.hex()))
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "chain_id": 61999, "api": "https://studio.genlayer.com/api", "steps": []}
        self.max_tx = max_tx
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
                print("  retry:", str(e)[:120], flush=True)
                time.sleep(15)

    def send(self, name, fn, extra):
        s = self.done(name)
        if s:
            return s
        pending = next((s for s in self.d["steps"] if s["name"] == name and s.get("tx")), None)
        if pending is None:
            if sum(1 for s in self.d["steps"] if s.get("tx")) >= self.max_tx:
                raise SystemExit(f"transaction cap {self.max_tx} reached")
            h = self.retry(fn)
            h = h if isinstance(h, str) else h.hex()
            h = h if h.startswith("0x") else "0x" + h
            pending = {"name": name, "tx": h, "sent_at": now()}
            pending.update(extra)
            self.d["steps"].append(pending)
            self.save()
        h = pending["tx"]
        r = self.retry(lambda: self.c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                                    interval=8000, retries=150))
        pending.update(compact_receipt(r))
        pending["decided_at"] = now()
        self.save()
        ret = pending.get("returned")
        print(name, pending.get("result"), "rot", pending.get("rotations"), "->",
              {k: ret.get(k) for k in ("gate", "faithful", "claim_direction", "certified")} if isinstance(ret, dict) else ret,
              flush=True)
        return pending


def submit(max_tx=30, gap=2.6):
    claims = json.load(open(os.path.join(DATA, "claims.json")))
    src = open(os.path.join(HERE, "contracts", "atlas_claims.py")).read()
    live = Live(max_tx, gap)
    live.d.update({"contract_sha256": hashlib.sha256(src.encode()).hexdigest(),
                   "claims_sha256": hashlib.sha256(open(os.path.join(DATA, "claims.json"), "rb").read()).hexdigest(),
                   "atlas_sha256": claims["atlas_sha256"]})
    dep = live.send("deploy", lambda: live.c.deploy_contract(code=src, args=[], fees=live.c.estimate_transaction_fees()),
                    {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    addr = dep.get("contract_address")
    live.d["contract"] = addr
    live.save()
    by_id = {c["id"]: c for c in claims["claims"]}
    plan = [(c["id"], c) for c in claims["claims"]] + [(i + "-r2", by_id[i]) for i in claims.get("repeats", [])]
    for name, c in plan:
        slice_csv = open(os.path.join(HERE, c["slice_path"])).read()
        assert hashlib.sha256(slice_csv.encode()).hexdigest() == c["slice_sha256"], "slice changed since claims.json"
        args = [name, c["claim"], c["test"], json.dumps(c["params"], sort_keys=True), slice_csv, c["slice_sha256"],
                c["atlas_sha256"]]
        live.send("certify_" + name, lambda args=args: live.c.write_contract(
            address=addr, function_name="certify", args=args, fees=live.c.estimate_transaction_fees()),
            {"claim_id": c["id"], "run_id": name, "kind": "repeat" if name.endswith("-r2") else "claim",
             "method": "certify", "args_sha256": hashlib.sha256(json.dumps(args).encode()).hexdigest()})
    for name, _ in plan:
        try:
            v = readable(live.retry(lambda: live.c.read_contract(address=addr, function_name="get_claim", args=[name]), tries=3))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        live.d.setdefault("reads", {})[name] = {"at": now(), "value": v}
        live.save()
    live.d["finished_at"] = now()
    live.save()


def decode_eq(b64):
    import base64
    from genlayer_py.abi.calldata.decoder import decode
    try:
        return readable(decode(base64.b64decode(b64)[1:]))
    except Exception:
        return None


def history(gap=2.6):
    """Every round of every certify transaction: leader's own verdict (from its equivalence output), each seat's
    vote and model. Uses this study's decoder on the raw gen_getTransaction result."""
    import ast
    sys.path.insert(0, HERE)
    from atlas import decode as D
    t = install_throttle(gap)
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    c = create_client(chain=studionet)
    run = json.load(open(RUN))
    out = []
    for s in run["steps"]:
        if s.get("method") != "certify":
            continue
        r = readable(dict(c.get_transaction(transaction_hash=s["tx"])))
        nt = D.normalize_tx(r)
        ch = D._lit(r.get("consensus_history")) or {}
        rounds = []
        for i, cr in enumerate(D._lit(ch.get("consensus_results")) or []):
            lv = None
            for x in D._as_list(cr.get("leader_result")):
                if str(x.get("mode")) == "leader":
                    eq = D._lit(x.get("eq_outputs")) or {}
                    if isinstance(eq, dict) and eq:
                        d = decode_eq(eq.get("0") or eq.get(0))
                        if isinstance(d, dict):
                            lv = {k: d.get(k) for k in ("faithful", "direction")}
            seats = nt["rounds"][i]["seats"] if i < len(nt["rounds"]) else []
            rounds.append({"round": cr.get("consensus_round"), "leader_verdict": lv,
                           "seats": [{"role": x["role"], "vote": x["vote"], "model": D.short_model(x["configured_model"]),
                                      "address": x["address"]} for x in seats]})
        out.append({"name": s["name"], "claim_id": s["claim_id"], "run_id": s["run_id"], "kind": s["kind"],
                    "tx": s["tx"], "result_name": r.get("result_name"), "rotation_count": r.get("rotation_count"),
                    "rounds_count": len(rounds), "rounds": rounds})
        print(s["name"], r.get("result_name"), len(rounds), "round(s)", flush=True)
    dump(os.path.join(DATA, "history.json"), {"fetched_at": now(), "requests": t.count, "transactions": out})


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("submit")
    s.add_argument("--max-tx", type=int, default=30)
    s.add_argument("--gap", type=float, default=2.6)
    h = sp.add_parser("history")
    h.add_argument("--gap", type=float, default=2.6)
    sp.add_parser("fixup")
    a = ap.parse_args(argv)
    if a.cmd == "submit":
        submit(min(a.max_tx, 100), max(a.gap, 2.4))
        fixup()
    elif a.cmd == "fixup":
        fixup()
    else:
        history(max(a.gap, 2.4))


if __name__ == "__main__":
    main()
