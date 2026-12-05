#!/usr/bin/env python3
"""Judge every frozen claim in prereg.json against the raw data.

    python3 tests/judge.py      # writes results/claims.json and prints a one-line summary

Inputs: data/direct_results.json, data/solidity_results.json, data/studionet.jsonl,
data/receipts/*.json, data/docs_check.json. verify.py re-implements these rules separately.
"""
import json
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def load():
    direct = json.load(open(os.path.join(DATA, "direct_results.json")))["tests"]
    sol = json.load(open(os.path.join(DATA, "solidity_results.json")))
    steps = {}
    for line in open(os.path.join(DATA, "studionet.jsonl")):
        e = json.loads(line)
        steps.setdefault(e["step"], {})[e["event"]] = e
    return direct, sol, steps


# Amendments A4 and A5: checks of these claims are judged on replacement steps (same checks, same values).
ALIASES = {
    "C20": {"d.withdraw": "w.withdraw", "d.seen_after_send": "w.seen_after_send",
            "d.balance_after_finalized": "w.balance_after_finalized"},
    "C02": {"sb.missing_key": "sb.missing_key.addr", "sb.missing_key_get": "sb.missing_key_get.addr"},
}


def effective(steps, sid):
    """Amendment A3: a step whose transaction the network canceled is judged on its retry, if one ran."""
    rec = steps.get(sid, {}).get("done", {})
    retry = steps.get(sid + ".retry", {}).get("done")
    if retry and ((rec.get("receipt") or {}).get("lifecycle") or {}).get("state") == "canceled":
        return sid + ".retry"
    return sid


def error_text(steps, sid):
    """Amendment A2: a failed read's text is the client error plus the full JSON-RPC error object(s)."""
    st = steps.get(sid, {})
    parts = []
    for ev in ("done", "reread"):
        r = st.get(ev) or {}
        parts.append(r.get("error") or "")
        if r.get("rpc_error"):
            parts.append(json.dumps(r["rpc_error"]))
    return "\n".join(parts)


def addr_of(steps, name):
    for st in steps.values():
        dep = st.get("deployed")
        if dep and dep.get("name") == name:
            return dep["address"]
    return None


def runner(steps):
    return steps["setup"]["setup"]["runner"]


def leader(steps, sid):
    rec = steps.get(sid, {}).get("done", {})
    return (rec.get("receipt") or {}).get("leader_result") or {}


def check(c, direct, sol, steps, alias=None):
    k = c["check"]
    alias = alias or {}
    c = dict(c)
    for key in ("step", "a", "b", "step_value"):
        if key in c:
            c[key] = effective(steps, alias.get(c[key], c[key]))
    done = lambda s: steps.get(s, {}).get("done", {})  # noqa: E731
    if k == "direct":
        t = direct.get(c["test"], {})
        got = "xfailed" if (t.get("outcome") == "skipped" and t.get("xfail")) else t.get("outcome")
        return got == c["outcome"], got
    if k == "forge":
        st = sol["forge"].get(c["test"], {}).get("status")
        return st == "Success", st
    if k == "solc_refuses":
        comp = sol["negative"]["ViewWrites.sol"]["compiled"]
        return comp is False, {"compiled": comp}
    if k == "read_eq":
        r = done(c["step"])
        return bool(r.get("ok")) and r.get("value") == c["value"], r.get("value", r.get("error", "")[:200])
    if k == "read_eq_runner":
        r = done(c["step"])
        return bool(r.get("ok")) and str(r.get("value")).lower() == runner(steps).lower(), r.get("value")
    if k == "read_err":
        r = done(c["step"])
        err = error_text(steps, c["step"])
        return (r.get("ok") is False) and all(s in err for s in c["contains"]), {
            "matched": [s for s in c["contains"] if s in err], "error": r.get("error", "")[:200]}
    if k == "read_type":
        r = done(c["step"])
        return r.get("type") == c["type"], r.get("type")
    if k in ("tx", "tx_not"):
        rec = done(c["step"])
        lr = leader(steps, c["step"])
        if k == "tx_not":
            return bool(rec) and lr.get("status") != c["status"], lr
        ok = lr.get("status") == c["status"]
        if "payload" in c:
            ok = ok and lr.get("payload") == c["payload"]
        if "payload_lacks" in c:
            ok = ok and c["payload_lacks"] not in json.dumps(lr.get("payload"))
        if "stderr_contains" in c:
            ok = ok and c["stderr_contains"] in ((rec.get("receipt") or {}).get("stderr_tail") or "")
        return ok, lr
    if k == "receipt_lacks":
        p = os.path.join(DATA, "receipts", c["step"] + ".json")
        text = open(p).read() if os.path.exists(p) else None
        if text is None:
            return False, "no receipt"
        found = [s for s in c["strings"] if s in text]
        return not found, {"found": found, "receipt_bytes": len(text)}
    if k in ("schema_has", "schema_lacks"):
        r = done(c["step"])
        methods = set(((r.get("value") or {}).get("methods") or {}).keys())
        present = c["method"] in methods
        return (present if k == "schema_has" else not present), sorted(methods)
    if k == "poll_final":
        r = done(c["step"])
        return bool(r.get("ok")) and r.get("value") == c["value"], [x.get("value") for x in r.get("reads", [])]
    if k == "field_eq":
        r = done(c["step"])
        v = (r.get("value") or {}).get(c["field"]) if isinstance(r.get("value"), dict) else None
        if "value" in c:
            want = c["value"]
        elif "addr_of" in c:
            want = addr_of(steps, c["addr_of"])
        elif c.get("runner"):
            want = runner(steps)
        else:
            want = done(c["step_value"]).get("value")
        same = (str(v).lower() == str(want).lower()) if isinstance(want, str) else v == want
        return bool(r.get("ok")) and same, {"got": v, "want": want}
    if k in ("same", "differ"):
        a, b = done(c["a"]), done(c["b"])
        eq = a.get("ok") and b.get("ok") and a.get("value") == b.get("value")
        both = bool(a.get("ok") and b.get("ok"))
        return (eq if k == "same" else both and not eq), [a.get("value"), b.get("value")]
    if k == "votes_agree":
        votes = (done(c["step"]).get("receipt") or {}).get("votes") or {}
        vals = list(votes.values())
        return vals.count("agree") >= c["min"] and "disagree" not in vals, vals
    if k == "triggered":
        t = done(c["step"]).get("triggered")
        return isinstance(t, list) and len(t) > 0, t
    if k == "stamps_agree":
        v = done(c["step"]).get("value") or {}
        try:
            iso = int(datetime.fromisoformat(v["iso"].replace("Z", "+00:00")).timestamp())
        except Exception:  # noqa: BLE001
            return False, v
        return iso == v.get("unix") == v.get("time"), {"iso_unix": iso, "unix": v.get("unix"), "time": v.get("time")}
    raise ValueError("unknown check " + k)


def main():
    prereg = json.load(open(os.path.join(ROOT, "prereg.json")))
    direct, sol, steps = load()
    docs = json.load(open(os.path.join(DATA, "docs_check.json")))["claims"]
    out = []
    for cl in prereg["claims"]:
        al = ALIASES.get(cl["id"])
        crit, sec = [], []
        for src, dst in ((cl["criteria"], crit), (cl.get("secondary", []), sec)):
            for c in src:
                ok, seen = check(c, direct, sol, steps, al)
                dst.append(dict(c, ok=ok, seen=seen))
        confirmed = all(c["ok"] for c in crit)
        stated = docs[cl["id"]]["stated"]
        same = docs[cl["id"]]["same_as_solidity"]
        out.append({"id": cl["id"], "pattern": cl["pattern"], "title": cl["title"], "confirmed": confirmed,
                    "criteria_passed": sum(c["ok"] for c in crit), "criteria": len(crit),
                    "secondary_passed": sum(c["ok"] for c in sec), "secondary": len(sec),
                    "docs_state_it": stated, "same_as_solidity": same,
                    "counts_for_H1": confirmed and not stated and not same,
                    "checks": crit, "secondary_checks": sec})
    h1 = sum(o["counts_for_H1"] for o in out)
    summary = {"claims": len(out), "confirmed": sum(o["confirmed"] for o in out), "H1_count": h1,
               "H1_supported": h1 >= 5,
               "criteria_passed": sum(o["criteria_passed"] for o in out), "criteria": sum(o["criteria"] for o in out),
               "secondary_passed": sum(o["secondary_passed"] for o in out), "secondary": sum(o["secondary"] for o in out)}
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "claims.json"), "w") as f:
        json.dump({"summary": summary, "claims": out}, f, indent=1, sort_keys=True, default=str)
        f.write("\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
