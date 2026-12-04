#!/usr/bin/env python3
"""Independent check of every headline number in data/summary.json. Shares no code with eqsynth/.

  live     reads the raw receipts (data/live/transactions.jsonl.gz) only: decodes each call's own
           calldata (25-line GenVM calldata decoder below) to learn intent, comparator and mutation;
           takes each mutation's expected outcome from specs/*.yaml by matching the ops; reads the
           leader's returned value to see whether the mutation was applied; counts MAJORITY_AGREE.
           Checks the budget (<= 100 transactions), that no job was sent twice, and that honest
           leaders applied no mutation.
  offline  re-runs every compiled comparator (compiled/*/comparator.py, executed here) on its
           generated suite (compiled/*/suite.json) and recounts accepts per class, plus the two naive
           comparators, and compares with the pooled offline numbers.

    python verify.py        writes data/verify.json, exit 1 on any failed check
"""
import base64
import glob
import gzip
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.abspath(__file__))
SUMMARY = json.load(open(os.path.join(ROOT, "data", "summary.json"), encoding="utf-8"))
NONEQ = ("material", "adversarial", "malformed")
checks = []


def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})


def calldata(b):
    pos = [0]

    def uleb():
        out = shift = 0
        while True:
            x = b[pos[0]]
            pos[0] += 1
            out |= (x & 0x7F) << shift
            shift += 7
            if not x & 0x80:
                return out

    def take(n):
        s = b[pos[0]:pos[0] + n]
        pos[0] += n
        return s

    def val():
        code = uleb()
        t, n = code & 7, code >> 3
        if t == 0:
            return {0: None, 1: False, 2: True}.get(n) if n != 3 else "0x" + take(20).hex()
        if t == 1:
            return n
        if t == 2:
            return -n - 1
        if t == 3:
            return bytes(take(n))
        if t == 4:
            return take(n).decode("utf-8")
        if t == 5:
            return [val() for _ in range(n)]
        if t == 6:
            return {take(uleb()).decode("utf-8"): val() for _ in range(n)}
        raise ValueError("bad calldata type %d" % t)
    v = val()
    assert pos[0] == len(b), "trailing calldata"
    return v


# ------------------------------------------------------------------ live

def expectations():
    import yaml
    exp = {}
    for p in glob.glob(os.path.join(ROOT, "specs", "*.yaml")):
        s = yaml.safe_load(open(p, encoding="utf-8"))
        for m in (s.get("live") or {}).get("mutations") or []:
            exp[(s["name"], json.dumps(m["ops"], sort_keys=True))] = m["expect"]
    return exp


def live():
    L = SUMMARY.get("live")
    raw_p = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
    if not L or not os.path.exists(raw_p):
        check("live data present", False, "no live summary or receipts")
        return
    txs = {}
    for line in gzip.open(raw_p, "rt", encoding="utf-8"):
        t = json.loads(line)
        txs[t["hash"]] = t
    addr = L["contract"]["address"].lower()
    deploys = [t for t in txs.values() if t.get("type") == 1]
    calls = [t for t in txs.values() if t.get("type") == 2 and (t.get("to_address") or "").lower() == addr]
    check("every receipt is the deployment or a call to it", len(deploys) + len(calls) == len(txs))
    check("budget: distinct transactions on chain <= 100", len(txs) <= 100, "%d" % len(txs))
    check("one deployment", len(deploys) == 1, "%d" % len(deploys))
    check("transactions_sent matches receipts", L["transactions_sent"] == len(txs), "%d vs %d" % (L["transactions_sent"], len(txs)))
    exp = expectations()
    stats = {c: {"h": [0, 0], "rej": [0, 0], "acc": [0, 0]} for c in ("eqsynth", "naive")}
    seen, honest_bad, unknown = {}, [], []
    for t in calls:
        cd = calldata(base64.b64decode(t["data"]["calldata"]))
        intent, comp, ops = cd["args"]
        assert cd.get("method", cd.get("")) == "run"
        seen[(intent, comp, ops)] = seen.get((intent, comp, ops), 0) + 1
        if t.get("status") not in ("FINALIZED", "CANCELED"):
            continue
        lr = (t.get("consensus_data") or {}).get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        res = base64.b64decode((lr or {}).get("result") or "")
        out = json.loads(calldata(res[1:])) if res and res[0] == 0 else {}
        accepted = t.get("result_name") == "MAJORITY_AGREE"
        if json.loads(ops) == []:
            if out.get("mut") != "none":
                honest_bad.append(t["hash"])
            stats[comp]["h"][0] += accepted
            stats[comp]["h"][1] += 1
            continue
        e = exp.get((intent, json.dumps(json.loads(ops), sort_keys=True)))
        if e is None:
            unknown.append(t["hash"])
            continue
        if out.get("mut") != "ok":
            continue
        k = "rej" if e == "reject" else "acc"
        stats[comp][k][0] += accepted
        stats[comp][k][1] += 1
    check("every call's ops are honest or a declared spec mutation", not unknown, unknown[:3])
    check("honest leaders applied no mutation", not honest_bad, honest_bad[:3])
    dup = {k: n for k, n in seen.items() if n != (3 if json.loads(k[2]) == [] else 1)}
    check("no job sent twice (3 per honest cell, 1 per mutation cell)", not dup, [list(k[:2]) for k in dup][:3])
    for c in ("eqsynth", "naive"):
        s = L["honest"][c]["accepted"]
        check("live honest accepted, %s" % c, [s["k"], s["n"]] == stats[c]["h"], "%s vs %s" % ([s["k"], s["n"]], stats[c]["h"]))
        s = L["mutations"][c]["reject_expected_accepted"]
        check("live false accepts (reject-expected mutations accepted), %s" % c, [s["k"], s["n"]] == stats[c]["rej"],
              "%s vs %s" % ([s["k"], s["n"]], stats[c]["rej"]))
        s = L["mutations"][c]["accept_expected_accepted"]
        check("live equivalent mutations accepted, %s" % c, [s["k"], s["n"]] == stats[c]["acc"],
              "%s vs %s" % ([s["k"], s["n"]], stats[c]["acc"]))


# ------------------------------------------------------------------ offline

def naive_json(a, b):
    try:
        return json.loads(a) == json.loads(b)
    except Exception:
        return False


def offline():
    pooled = {k: {"eq": [0, 0], "neq": [0, 0], "eq_nf": [0, 0]} for k in ("truth", "yes", "strict", "json")}
    ident_ok = []
    for d in sorted(glob.glob(os.path.join(ROOT, "compiled", "*", "suite.json"))):
        suite = json.load(open(d, encoding="utf-8"))
        name = suite["intent"]
        mod = types.ModuleType("v_" + name)
        exec(compile(open(os.path.join(os.path.dirname(d), "comparator.py"), encoding="utf-8").read(), "c", "exec"), mod.__dict__)
        cmp_ = getattr(mod, "es_%s_compare" % name)
        idc = [c for c in suite["cases"] if c["id"] == "identity"][0]
        assert idc["leader"] == idc["mine"]
        ident_ok.append(cmp_(idc["leader"], idc["mine"], llm=lambda p: {"same_facts": False})["agree"]
                        and naive_json(idc["leader"], idc["mine"]) and idc["leader"] == idc["mine"])
        for c in suite["cases"]:
            if c["cls"] == "grey":
                continue
            res = {"truth": cmp_(c["leader"], c["mine"], llm=lambda p, e=c["expect"]: {"same_facts": e})["agree"],
                   "yes": cmp_(c["leader"], c["mine"], llm=lambda p: {"same_facts": True})["agree"],
                   "strict": c["leader"] == c["mine"], "json": naive_json(c["leader"], c["mine"])}
            for k, v in res.items():
                if c["cls"] == "equivalent":
                    pooled[k]["eq"][0] += v
                    pooled[k]["eq"][1] += 1
                    if not c["id"].startswith("fuzz:"):
                        pooled[k]["eq_nf"][0] += v
                        pooled[k]["eq_nf"][1] += 1
                elif c["cls"] in NONEQ:
                    pooled[k]["neq"][0] += v
                    pooled[k]["neq"][1] += 1
    P = SUMMARY["offline"]["pooled"]
    names = {"truth": "eqsynth_truth_judge", "yes": "eqsynth_yes_judge", "strict": "naive_strict", "json": "naive_json"}
    for k, n in names.items():
        for mine, theirs in (("eq", "equivalent_accepted"), ("neq", "nonequivalent_accepted"),
                             ("eq_nf", "equivalent_accepted_excluding_fuzz")):
            s = P[n][theirs]
            check("offline %s %s" % (n, theirs), [s["k"], s["n"]] == pooled[k][mine], "%s vs %s" % ([s["k"], s["n"]], pooled[k][mine]))
    IC = SUMMARY["offline"]["identity_control_accepted"]
    check("null control: byte-identical outputs accepted by every comparator, every intent (even with an always-no judge)",
          all(ident_ok) and len(ident_ok) == 6 and all(v == [6, 6] for v in IC.values()), "%d/%d; %s" % (sum(ident_ok), len(ident_ok), IC))
    H = SUMMARY["offline_headline"]
    check("offline headline equals pooled", H["eqsynth_nonequivalent_accepted"] == P["eqsynth_truth_judge"]["nonequivalent_accepted"]
          and H["eqsynth_code_only_nonequivalent_accepted"] == P["eqsynth_yes_judge"]["nonequivalent_accepted"])
    check("every compiled contract passed genvm-lint", all(v is True for v in SUMMARY["offline"]["lint"].values()),
          SUMMARY["offline"]["lint"])


def main():
    offline()
    live()
    ok = all(c["ok"] for c in checks)
    out = {"result": "PASS" if ok else "FAIL", "checks": len(checks), "passed": sum(c["ok"] for c in checks),
           "details": checks}
    with open(os.path.join(ROOT, "data", "verify.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
        f.write("\n")
    for c in checks:
        if not c["ok"]:
            print("FAIL", c["check"], c["detail"])
    print("verify: %s (%d/%d checks)" % (out["result"], out["passed"], out["checks"]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
