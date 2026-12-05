"""Live studionet run (resumable) for H4: deploy DifficultyFinality, post SHA-256-pinned calibration sets, let the
contract score them and choose thresholds, then score and decide every held-out accepted round; compare with offline.

    /tmp/glv/bin/python -m dfin.live plan      -> data/live/plan.json (inputs + offline expected outputs)
    /tmp/glv/bin/python -m dfin.live submit    -> data/live_run.json, data/live/<tx>.json (raw receipts)
    python3 -m dfin.live compare               -> data/live_compare.json

Etiquette: every HTTP request spaced >= 2.6 s (< 25 a minute), custom User-Agent, hard cap of 30 transactions
(pre-registered cap 80), finished steps never re-sent. The throw-away key lives in ~/.config/glkit/keys.json under
role "difffinal", written only under an exclusive lock on keys.json.lock, never printed or saved here.
"""
import argparse
import hashlib
import json
import os
import time

from . import DATA, ROOT, core

RUN = os.path.join(DATA, "live_run.json")
RAW = os.path.join(DATA, "live")
PLAN = os.path.join(RAW, "plan.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "difffinal"
UA = "glkit-difficulty-aware-finality/1.0 (research; clarke-validator-kit)"
CAP = 30
CONTRACT = os.path.join(ROOT, "contracts", "difficulty_finality.py")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
    os.replace(tmp, path)


# ------------------------------------------------------------------ plan (offline, from data/results.json)
CALS = [("time_m1_a50", "S_time", "m1", 50_000), ("time_m1_a100", "S_time", "m1", 100_000),
        ("time_b1_a50", "S_time", "b1", 50_000), ("study_m1_a50", "S_study", "m1", 50_000),
        ("study_m1_a100", "S_study", "m1", 100_000)]
RESKEY = {"m1": "M1", "b1": "B1"}


def plan():
    res = json.load(open(os.path.join(DATA, "results.json")))
    p = {"calibrations": [], "decisions": [],
         "contract_sha256": hashlib.sha256(open(CONTRACT, "rb").read()).hexdigest()}
    for name, split, kind, alpha in CALS:
        cal = res["features_cal"][split]
        text = "DFIN-CAL v1\n" + "".join("%d %d %d %d %d %d %d\n" % (x["a"], x["d"], x["k"], x["j"], x["abstain"],
                                                                     x["appeal"], x["err"]) for x in cal)
        r = res[split]["%s_a%d" % (RESKEY[kind], alpha // 1000)]
        p["calibrations"].append({"name": name, "split": split, "kind": kind, "alpha_ppm": alpha, "delta_ppm": 100_000,
                                  "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest(),
                                  "expected": {"kind": kind, "alpha_ppm": alpha, "delta_ppm": 100_000, "n_cal": len(cal),
                                               "threshold": r["threshold"], "trace": r["trace"]}})
        test = res["features_test"][split]
        text = "DFIN-ITEMS v1\n" + "".join("%d %d %d %d %d %d %d\n" % (i, x["a"], x["d"], x["k"], x["j"], x["abstain"],
                                                                        x["appeal"]) for i, x in enumerate(test))
        items = [[i, x[kind], core.decide(x[kind], r["threshold"])] for i, x in enumerate(test)]
        p["decisions"].append({"name": name, "text": text, "round_ids": [x["round_id"] for x in test],
                               "expected": {"threshold": r["threshold"], "items": items,
                                            "finalized": sum(x[2] for x in items)}})
    dump(PLAN, p)
    return p


# ------------------------------------------------------------------ live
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
    return {"status": r.get("status_name") or r.get("status"), "result": r.get("result_name") or r.get("result"),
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
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        self.d["requests_made_last_run"] = self.throttle.count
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
            h = fn()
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
        print(name, pending.get("result"), str(pending.get("returned"))[:100], flush=True)
        return pending


def submit(gap=2.6):
    p = json.load(open(PLAN))
    src = open(CONTRACT).read()
    live = Live(gap)
    fees = lambda: live.c.estimate_transaction_fees()  # noqa: E731
    dep = live.send("deploy", lambda: live.c.deploy_contract(code=src, args=[], fees=fees()),
                    {"method": "deploy", "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    addr = live.d.get("contract") or dep.get("contract_address")
    if not addr:
        r = readable(dict(live.retry(lambda: live.c.get_transaction(transaction_hash=dep["tx"]))))
        addr = (r.get("data") or {}).get("contract_address") or r.get("to_address")
    live.d["contract"] = addr
    live.save()
    w = lambda fn, args: (lambda: live.c.write_contract(address=addr, function_name=fn, args=args, fees=fees()))  # noqa: E731
    for c in p["calibrations"]:
        live.send("calibrate_" + c["name"], w("calibrate", [c["name"], c["text"], c["sha256"], c["kind"], c["alpha_ppm"],
                                                         c["delta_ppm"]]), {"method": "calibrate"})
    for dcs in p["decisions"]:
        live.send("decide_" + dcs["name"], w("decide", [dcs["name"], dcs["text"]]), {"method": "decide"})
    dcs = p["decisions"][3]
    live.send("decide_repeat_" + dcs["name"], w("decide", [dcs["name"], dcs["text"]]), {"method": "decide"})
    live.d["finished_at"] = now()
    live.save()


def _strip(x):
    return {k: v for k, v in x.items() if k not in ("call", "name", "cal_sha256")}


def compare():
    p = json.load(open(PLAN))
    d = json.load(open(RUN))
    st = {s["name"]: s for s in d["steps"]}
    checks = []
    n_dec = n_dec_ok = 0

    def chk(step, expected, sha):
        nonlocal n_dec, n_dec_ok
        s = st.get(step)
        got = s.get("returned") if s else None
        ok = isinstance(got, dict) and _strip(got) == expected and got.get("cal_sha256") == sha
        if "items" in expected:
            gi = (got or {}).get("items") or []
            n_dec += len(expected["items"])
            n_dec_ok += sum(1 for a, b in zip(gi, expected["items"]) if a == b)
        checks.append({"step": step, "tx": s and s.get("tx"), "result": s and s.get("result"), "identical": ok})

    for c, dcs in zip(p["calibrations"], p["decisions"]):
        chk("calibrate_" + c["name"], c["expected"], c["sha256"])
        chk("decide_" + dcs["name"], dcs["expected"], c["sha256"])
    chk("decide_repeat_" + p["decisions"][3]["name"], p["decisions"][3]["expected"], p["calibrations"][3]["sha256"])
    out = {"contract": d.get("contract"), "transactions_sent": sum(1 for s in d["steps"] if s.get("tx")),
           "checks": checks, "identical": sum(c["identical"] for c in checks), "total": len(checks),
           "decisions_identical": n_dec_ok, "decisions_total": n_dec,
           "results": sorted({str(s.get("result")) for s in d["steps"]})}
    out["pass"] = bool(out["identical"] == out["total"] and n_dec_ok == n_dec)
    dump(os.path.join(DATA, "live_compare.json"), out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("plan")
    s = sp.add_parser("submit")
    s.add_argument("--gap", type=float, default=2.6)
    sp.add_parser("compare")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        plan()
    elif a.cmd == "submit":
        submit(max(a.gap, 2.4))
    else:
        print(json.dumps({k: v for k, v in compare().items() if k != "checks"}, indent=1))


if __name__ == "__main__":
    main()
