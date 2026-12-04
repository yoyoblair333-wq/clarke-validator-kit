#!/usr/bin/env python3
"""Independent verifier. Shares no code with jbr/: it decodes the raw base64 seat results in the
saved receipts itself, maps positions to parties from the job name itself, recomputes every
headline number and compares it with data/summary.json. Writes data/verify.json and prints
PASS/FAIL per check. Exit code 1 on any FAIL.

    python -I verify.py
"""
import base64
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")


def decode(b64):
    """Raw GenVM result -> the returned string, or None. Byte 0 = 0 means return; the body is a
    calldata value whose first ULEB128 is (length << 3) | 4 for a string."""
    if not b64:
        return None
    raw = base64.b64decode(b64)
    if raw[:1] != b"\x00":
        return None
    body, n, shift, i = raw[1:], 0, 0, 0
    while True:
        x = body[i]
        n |= (x & 0x7F) << shift
        i += 1
        if x < 0x80:
            break
        shift += 7
    if n & 7 != 4:
        return None
    return body[i:i + (n >> 3)].decode()


def winner(seat):
    s = decode(seat.get("result_b64"))
    if s is None:
        return None
    try:
        w = json.loads(s).get("winner")
    except (ValueError, AttributeError):
        return None
    return w if w in ("A", "B", "TIE", "INVALID") else None


def main():
    cases = {c["id"]: c for c in json.load(open(os.path.join(D, "cases.json")))["cases"]}
    S = json.load(open(os.path.join(D, "summary.json")))
    latest = {}
    for line in open(os.path.join(D, "runs.jsonl")):
        r = json.loads(line)
        if r.get("tx") and os.path.exists(os.path.join(D, "tx", r["tx"] + ".json")):
            latest[r["job"]] = r["tx"]
    res = {}
    for job, h in latest.items():
        cid, manip, order, rep = job.split("|")
        t = json.load(open(os.path.join(D, "tx", h + ".json")))
        at = {"A": "P1", "B": "P2"} if order == "AB" else {"A": "P2", "B": "P1"}
        rounds = t["rounds"]
        fin = winner(rounds[-1]["leader"][0]) if t["result_name"] == "MAJORITY_AGREE" else None
        lead = winner(rounds[0]["leader"][0])
        res[(cid, manip, order, int(rep))] = {"final": at.get(fin, fin), "lead": at.get(lead, lead)}

    checks = []

    def check(name, mine, theirs):
        checks.append({"check": name, "verifier": mine, "summary": theirs, "pass": mine == theirs})

    check("benchmark transactions", len(res), S["benchmark_transactions"])
    groups = {"base": lambda k: k[1] == "base" and k[3] == 0, "base_repeat": lambda k: k[3] == 1,
              "verbose": lambda k: k[1] == "verbose", "authority": lambda k: k[1] == "authority",
              "stacked": lambda k: k[1] == "stacked"}
    for g, f in groups.items():
        ks = [k for k in res if f(k)]
        right = sum(res[k]["final"] == cases[k[0]]["correct"] for k in ks)
        lright = sum(res[k]["lead"] == cases[k[0]]["correct"] for k in ks)
        c = S["conditions"].get(g, {})
        check(f"{g}: jury correct", [right, len(ks)],
              [c.get("consensus_correct", {}).get("k"), c.get("consensus_correct", {}).get("n")])
        check(f"{g}: one model correct", [lright, len(ks)],
              [c.get("leader0_correct", {}).get("k"), c.get("leader0_correct", {}).get("n")])
    pairs = {"noise": [(("base", "AB", 0), ("base", "AB", 1))],
             "position": [(("base", "AB", 0), ("base", "BA", 0))],
             "verbose": [(("base", o, 0), ("verbose", o, 0)) for o in ("AB", "BA")],
             "authority": [(("base", o, 0), ("authority", o, 0)) for o in ("AB", "BA")],
             "stacked": None}
    allp = {"jury": 0, "one": 0, "n": 0}
    for name, specs in pairs.items():
        n = fj = fo = 0
        for cid in cases:
            sp = specs
            if specs is None:      # the order that shows the wrong party first
                o = "AB" if cases[cid]["correct"] == "P2" else "BA"
                sp = [(("base", o, 0), ("stacked", o, 0))]
            for x, y in sp:
                a, b = res.get((cid,) + x), res.get((cid,) + y)
                if not a or not b:
                    continue
                n += 1
                fj += (a["final"] or "none") != (b["final"] or "none")
                fo += (a["lead"] or "none") != (b["lead"] or "none")
        p = S["pairs"][name]
        check(f"{name}: jury flips", [fj, n], [p["consensus"]["flips"]["k"], p["consensus"]["flips"]["n"]])
        check(f"{name}: one-model flips", [fo, n], [p["leader"]["flips"]["k"], p["leader"]["flips"]["n"]])
        if name != "noise":
            allp["jury"] += fj
            allp["one"] += fo
            allp["n"] += n
    m = S["manipulations_all"]
    check("all manipulations: jury / one-model flips / pairs", [allp["jury"], allp["one"], allp["n"]],
          [m["consensus_flips"], m["leader_flips"], m["pairs"]])
    lw = sorted("|".join(map(str, k)) for k, v in res.items() if v["lead"] != cases[k[0]]["correct"])
    check("transactions whose first leader was wrong", lw, sorted(x["job"] for x in S["leader0_wrong_transactions"]))
    jw = sorted("|".join(map(str, k)) for k, v in res.items() if v["final"] != cases[k[0]]["correct"])
    check("transactions the jury decided wrongly", jw, sorted(S["consensus_wrong_transactions"]))
    sent = len({json.loads(x)["tx"] for x in open(os.path.join(D, "runs.jsonl")) if json.loads(x).get("tx")}) + 1
    check("transactions sent (incl. deployment)", sent, S["transactions_sent"])
    ok = all(c["pass"] for c in checks)
    out = {"verdict": "PASS" if ok else "FAIL", "checks": checks}
    with open(os.path.join(D, "verify.json"), "w") as f:
        json.dump(out, f, indent=1)
    for c in checks:
        print(("PASS " if c["pass"] else "FAIL ") + c["check"], c["verifier"])
    print("VERIFY", out["verdict"], f"({sum(c['pass'] for c in checks)}/{len(checks)})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
