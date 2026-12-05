"""Live studionet run (resumable) for H10: deploy DecorrConsensus, post the SHA-256-pinned full-data ledger,
recompute estimates, 10 committee draws, 6 sizing vectors and 2 posteriors on chain; compare with offline.

    /tmp/glv/bin/python -m decor.live plan      -> data/live/plan.json (inputs + offline expected outputs)
    /tmp/glv/bin/python -m decor.live submit    -> data/live_run.json, data/live/<tx>.json (raw receipts)
    python3 -m decor.live compare               -> data/live_compare.json

Etiquette: every HTTP request spaced >= 2.6 s (< 25 a minute), custom User-Agent, hard cap of 40 transactions
(pre-registered cap 80), finished steps never re-sent. The throw-away key lives in ~/.config/glkit/keys.json
under role "decorr", written only under an exclusive lock on keys.json.lock, never printed or saved here.
"""
import argparse
import hashlib
import json
import os
import time

from . import DATA, ROOT, core, data, estimate

RUN = os.path.join(DATA, "live_run.json")
RAW = os.path.join(DATA, "live")
PLAN = os.path.join(RAW, "plan.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "decorr"
UA = "glkit-decorrelated-consensus/1.0 (research; clarke-validator-kit)"
CAP = 40
S = core.S


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
    os.replace(tmp, path)


# ------------------------------------------------------------------ plan (offline, deterministic)
def ledger_text():
    rows = data.load()
    by = data.rounds_of(rows)
    units = sorted({r["seat"] for r in rows})
    ids = set(by)
    pairs, can, _ = estimate.ledger(by, ids, estimate.canary_rounds(ids))
    idx = {a: i for i, a in enumerate(units)}
    lines = ["DECORR-LEDGER v1", "units %d" % len(units)]
    for (a, b), v in sorted(pairs.items(), key=lambda kv: (idx[kv[0][0]], idx[kv[0][1]])):
        i, j = sorted((idx[a], idx[b]))
        lines.append("P %d %d %d %d" % (i, j, v[0], v[1]))
    for a in units:
        if a in can:
            lines.append("C %d %d %d" % (idx[a], can[a][0], can[a][1]))
    return "\n".join(lines) + "\n", units


def offline_select(m, pairs, can, seed_hex, k, weights):
    e, phi, _, _ = core.estimates(list(range(m)), pairs, can)
    pi = core.inclusion_ppm(weights, k)
    com = core.pivotal_select(pi, lambda i, j: phi[(i, j) if i < j else (j, i)], bytes.fromhex(seed_hex))
    pp = [phi[(a, b)] for x, a in enumerate(com) for b in com[x + 1:]]
    mean_phi = sum(pp) // len(pp)
    return {"committee": com, "pi": pi, "mean_pair_phi": mean_phi, "mean_e": sum(e[i] for i in com) // len(com),
            "kish_neff_ppm": core.kish_neff_ppm(len(com), max(mean_phi, 0))}


def plan():
    text, units = ledger_text()
    sha = hashlib.sha256(text.encode()).hexdigest()
    m = len(units)
    pairs, can = {}, {}
    for ln in text.splitlines()[2:]:
        p = ln.split()
        if p[0] == "P":
            pairs[(int(p[1]), int(p[2]))] = (int(p[3]), int(p[4]))
        else:
            can[int(p[1])] = (int(p[2]), int(p[3]))
    e, phi, e0, p0 = core.estimates(list(range(m)), pairs, can)
    est = {"units": m, "e0": e0, "phi0": p0, "e": [e[i] for i in range(m)],
           "phi": ["%d:%d:%d" % (a, b, phi[(a, b)]) for a in range(m) for b in range(a + 1, m)]}
    weights = [1] * m
    selects = []
    for i in range(10):
        seed = hashlib.sha256(("decorr-live-seed|%d" % i).encode()).hexdigest()
        selects.append({"seed": seed, "k": 5, "weights": ",".join(map(str, weights)),
                        "expected": offline_select(m, pairs, can, seed, 5, weights)})
    res = json.load(open(os.path.join(DATA, "results.json")))
    st = int(round(res["full_pool_mean_pair_phi"]["stock"] * S))
    dc = int(round(res["full_pool_mean_pair_phi"]["decor"] * S))
    jv = res["pooled_icc_by_source"]["jvs"]
    vecs = [(e0, st), (e0, dc), (int(jv["seat_error"] * S), int(jv["icc"] * S)), (e0, 0), (100_000, 100_000),
            (50_000, 300_000)]
    sizes = []
    for ev, rv in vecs:
        k, ps = core.appeals_needed(ev, rv, 5, 10_000, 8)
        sizes.append({"args": [ev, rv, 5, 10_000, 8],
                      "expected": {"appeals_needed": k, "p_wrong_final_ppm": [core.to_ppm(p) for p in ps],
                                   "kish_neff_ppm": core.kish_neff_ppm(5, rv)}})
    posts = []
    for a, d in ((5, 0), (3, 2)):
        posts.append({"args": [e0, st, a, d],
                      "expected": {"posterior_wrong_ppm": core.to_ppm(core.posterior_wrong(e0, st, a, d)),
                                   "agree": a, "disagree": d}})
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(RAW, "ledger.txt"), "w") as f:
        f.write(text)
    p = {"ledger_sha256": sha, "units": units, "estimate_expected": est, "selects": selects, "sizes": sizes,
         "posteriors": posts,
         "contract_sha256": hashlib.sha256(open(os.path.join(ROOT, "contracts", "decorr_consensus.py"), "rb").read()).hexdigest()}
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
    src = open(os.path.join(ROOT, "contracts", "decorr_consensus.py")).read()
    text = open(os.path.join(RAW, "ledger.txt")).read()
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
    live.send("post_ledger", w("post_ledger", [text, p["ledger_sha256"]]), {"method": "post_ledger"})
    live.send("estimate", w("estimate", []), {"method": "estimate"})
    for i, s in enumerate(p["selects"]):
        live.send(f"select_{i}", w("select", [s["seed"], s["k"], s["weights"]]), {"method": "select", "i": i})
    for i, s in enumerate(p["sizes"]):
        live.send(f"size_{i}", w("size", s["args"]), {"method": "size", "i": i})
    for i, s in enumerate(p["posteriors"]):
        live.send(f"posterior_{i}", w("posterior", s["args"]), {"method": "posterior", "i": i})
    live.send("estimate_repeat", w("estimate", []), {"method": "estimate"})
    live.d["finished_at"] = now()
    live.save()


def _strip(x):
    return {k: v for k, v in x.items() if k not in ("call", "ledger_sha256", "seed")}


def compare():
    p = json.load(open(PLAN))
    d = json.load(open(RUN))
    st = {s["name"]: s for s in d["steps"]}
    checks = []

    def chk(name, expected):
        s = st.get(name)
        got = s.get("returned") if s else None
        ok = isinstance(got, dict) and _strip(got) == expected
        checks.append({"step": name, "tx": s and s.get("tx"), "result": s and s.get("result"), "identical": ok})

    chk("estimate", p["estimate_expected"])
    chk("estimate_repeat", p["estimate_expected"])
    for i, s in enumerate(p["selects"]):
        chk(f"select_{i}", s["expected"])
    for i, s in enumerate(p["sizes"]):
        chk(f"size_{i}", s["expected"])
    for i, s in enumerate(p["posteriors"]):
        chk(f"posterior_{i}", s["expected"])
    led = st.get("post_ledger", {}).get("returned") or {}
    out = {"contract": d.get("contract"), "transactions_sent": sum(1 for s in d["steps"] if s.get("tx")),
           "ledger_sha256_on_chain": led.get("ledger_sha256"), "ledger_sha256_expected": p["ledger_sha256"],
           "checks": checks, "identical": sum(c["identical"] for c in checks), "total": len(checks),
           "results": sorted({str(s.get("result")) for s in d["steps"]})}
    out["pass"] = bool(out["identical"] == out["total"] and led.get("ledger_sha256") == p["ledger_sha256"])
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
