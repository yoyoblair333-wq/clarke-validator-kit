"""Independent cross-check of every headline number. Shares no code with adv/ (standard library only).

    python -I verify.py            print the report
    python -I verify.py --write    also write data/verify_report.json

It re-derives, from the raw receipts and the frozen inputs alone:
  1. the item selection (W set, matched R picks, case order, swap set) and compares it with prereg.json;
  2. every case of every deliberate transaction: decodes the leader's returned record from eq_outputs with
     its own calldata reader, and re-checks EVERY quote against the item text with its own normaliser;
     also checks that each rejudge transaction carried exactly the main transaction's two cases;
  3. per-seat labels from stdout, jury verdicts, D1 and D2 (and D3, D4) with its own bootstrap (seed 7);
  4. the charged fee of every transaction and the fee per corrected error;
and compares each with data/summary.json.
"""
import base64
import gzip
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
TOL = 1e-9


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rank(s):
    return int(sha(s.encode()), 16)


# ------------------------------------------------------------------ inputs and selection

def selection():
    blob = open(os.path.join(DATA, "inputs", "blindspot_v1.json"), "rb").read()
    src = json.load(open(os.path.join(DATA, "inputs", "SOURCES.json")))
    assert sha(blob) == src["blindspot_v1.json"]["sha256_expected"], "frozen item set hash"
    fz = json.loads(blob)
    lines = open(os.path.join(DATA, "inputs", "jvs_items.jsonl"), "rb").read().splitlines()
    by_line = {}
    for raw in lines:
        o = json.loads(raw)
        by_line[o["id"]] = (raw, o)
    W = sorted(fz["W"], key=lambda w: w["id"])
    Rmap = {r["id"]: r for r in fz["R"]}
    order = sorted(W, key=lambda w: rank("assigned-advocate-v1|pickR|" + w["id"]))
    R = sorted((Rmap[w["partners"][0]["id"]] for w in order[:13]), key=lambda r: r["id"])
    items = {}
    for it in W + R:
        raw, o = by_line[it["id"]]
        assert sha(raw) == it["text_pointer"]["line_sha256"]
        items[it["id"]] = {"id": it["id"], "role": it["role"], "gold": it["gold"], "q": o["question"],
                           "text": o["text"], "text_sha256": sha(o["text"].encode())}
    for role in ("W", "R"):
        ids = sorted((i for i in items if items[i]["role"] == role), key=lambda i: rank("assigned-advocate-v1|last|" + i))
        for k, i in enumerate(ids):
            items[i]["last"] = "yes" if k % 2 == 0 else "no"
        ids = sorted((i for i in items if items[i]["role"] == role), key=lambda i: rank("assigned-advocate-v1|swap|" + i))
        for k, i in enumerate(ids):
            items[i]["swap"] = k < 5
    return items


# ------------------------------------------------------------------ receipts

def varint(b, i):
    out = shift = 0
    while True:
        c = b[i]
        i += 1
        out += (c & 127) << shift
        shift += 7
        if c < 128:
            return out, i


def decode_string(b):
    h, i = varint(b, 0)
    return b[i:i + (h >> 3)].decode("utf-8") if h % 8 == 4 else None


def loadtx():
    out = {}
    with gzip.open(os.path.join(DATA, "live", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            out[t["hash"].lower()] = t
    return out


def final_round(t):
    return ((t.get("consensus_history") or {}).get("consensus_results") or [])[-1]


def labels_of(entry):
    g = entry.get("genvm_result")
    text = g.get("stdout", "") if isinstance(g, dict) else ""
    for ln in (text or "").split("\n"):
        if ln[:7] == "AA-OUT ":
            try:
                return json.loads(ln[7:])
            except ValueError:
                return None
    return None


def jury(t):
    e = final_round(t)
    js = []
    for x in e.get("leader_result") or []:
        if x.get("mode") == "leader":
            o = labels_of(x)
            if o and o.get("labels"):
                js.append(("L", o["labels"]))
    for x in e.get("validator_results") or []:
        o = labels_of(x)
        # deliberate validators print record_ok; rejudge validators have no record to check and omit it
        if o and o.get("record_ok", True) is True and o.get("labels"):
            js.append(("V", o["labels"]))
    return js


def verdict(js, arm):
    votes = [lab[arm] for _, lab in js if lab.get(arm)]
    if not votes:
        return None
    cnt = {}
    for v in votes:
        cnt[v] = cnt.get(v, 0) + 1
    best = max(cnt.values())
    tied = sorted(v for v, n in cnt.items() if n == best)
    if len(tied) == 1:
        return tied[0]
    lead = [lab.get(arm) for k, lab in js if k == "L"]
    return lead[0] if lead and lead[0] in tied else tied[0]


def leader_out(t):
    for e in reversed((t.get("consensus_history") or {}).get("consensus_results") or []):
        for x in e.get("leader_result") or []:
            eo = x.get("eq_outputs")
            if x.get("mode") == "leader" and isinstance(eo, dict) and eo.get("0"):
                b = base64.b64decode(eo["0"])
                if b[0] == 0:
                    s = decode_string(b[1:])
                    if s and s[0] == "{":
                        return json.loads(s)
    return None


def squash(s):
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"),
                 ("—", "-"), (" ", " ")):
        s = s.replace(a, b)
    return " ".join(s.split())


def quote_in_text(q, text):
    qq = squash(q).strip(" .,;:'\"")
    return len(qq.split()) >= 3 and qq in squash(" ".join(text.split()))


def charged(t):
    fa = (t.get("data") or {}).get("fee_accounting") or {}
    if fa.get("primary_fee_spent") is None:
        return None
    return int(fa["primary_fee_spent"]) + int(fa.get("message_fee_consumed") or 0)


# ------------------------------------------------------------------ bootstrap (own code, own seed)

def ci(rows, f, reps=10000, seed=7):
    rng = random.Random(seed)
    strata = {}
    for r in rows:
        strata.setdefault(r["role"], []).append(r)
    vals = []
    for _ in range(reps):
        smp = []
        for k in sorted(strata):
            g = strata[k]
            smp.extend(rng.choice(g) for _ in range(len(g)))
        vals.append(f(smp))
    vals.sort()
    return vals[int(0.025 * (reps - 1))], vals[int(0.975 * (reps - 1))]


def main():
    write = "--write" in sys.argv
    checks = []

    def chk(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    items = selection()
    prereg = json.load(open(os.path.join(DATA, "prereg.json")))
    body = json.dumps(prereg["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    chk("prereg hash", sha(body.encode()) == prereg["sha256"])
    sel = {s["id"]: s for s in prereg["registration"]["selection"]}
    chk("selection equals prereg", set(sel) == set(items) and all(
        sel[i]["role"] == items[i]["role"] and sel[i]["last_side"] == items[i]["last"] and sel[i]["swap"] == items[i]["swap"]
        and sel[i]["text_sha256"] == items[i]["text_sha256"] for i in items), "%d items" % len(items))
    run = json.load(open(os.path.join(DATA, "live", "run.json")))
    chk("prereg hash recorded in run log", run.get("prereg_sha256") == prereg["sha256"])
    first_send = min(r["sent_at"] for b in ("smoke", "txs", "swap") for r in run[b].values() if r.get("sent_at"))
    chk("prereg before first study transaction", prereg["registered_at"] <= first_send,
        prereg["registered_at"] + " <= " + first_send)
    chk("transactions within budget", run["sent"] <= 72, str(run["sent"]))
    S = json.load(open(os.path.join(DATA, "summary.json")))
    txs = loadtx()

    rows, n_quotes, bad_quotes, fees = [], 0, 0, []
    cases_by_item = {}
    for i, it in sorted(items.items()):
        rec = run["txs"].get("main|" + i) or {}
        t = txs.get((rec.get("tx") or "").lower())
        row = {"id": i, "role": it["role"]}
        if not t:
            for a in ("none", "consult", "debate", "twice"):
                row[a] = 0
            rows.append(row)
            continue
        out = leader_out(t)
        ok_shape = out and out["sha"] == it["text_sha256"] and out["last"] == it["last"]
        chk("main tx args pinned: " + i, ok_shape)
        for k in ("yes", "no", "extra"):
            for q in out["cases"][k]["quotes"]:
                n_quotes += 1
                if not quote_in_text(q, it["text"]):
                    bad_quotes += 1
        cases_by_item[i] = {"yes": out["cases"]["yes"], "no": out["cases"]["no"]}
        js = jury(t)
        for a in ("none", "consult", "debate", "twice"):
            row[a] = int(verdict(js, a) == it["gold"])
        fees.append(charged(t))
        rows.append(row)
    chk("every shown quote occurs in its item text", bad_quotes == 0, "%d quotes, %d bad" % (n_quotes, bad_quotes))
    chk("quote count matches producer", n_quotes == S["quotes"].get("kept"), "%d vs %s" % (n_quotes, S["quotes"].get("kept")))

    W = [r for r in rows if r["role"] == "W"]
    R = [r for r in rows if r["role"] == "R"]

    def acc(rs, a):
        return sum(r[a] for r in rs) / len(rs)

    def netf(rs):
        return sum(r["debate"] - r["none"] for r in rs) / len(rs)

    for a in ("none", "consult", "debate", "twice"):
        chk("acc %s W" % a, abs(acc(W, a) - S["arms"][a]["W"]["acc"]) < TOL, "%.4f" % acc(W, a))
        chk("acc %s R" % a, abs(acc(R, a) - S["arms"][a]["R"]["acc"]) < TOL, "%.4f" % acc(R, a))
    d1 = netf(rows)
    d1ci = ci(rows, netf)
    chk("D1 point", abs(d1 - S["claims"]["D1"]["observed"]) < TOL, "%.4f" % d1)
    chk("D1 verdict (own bootstrap, seed 7)", (d1 > 0 and d1ci[0] > 0) == S["claims"]["D1"]["pass"],
        "CI [%.4f, %.4f]" % d1ci)
    d2 = acc(W, "debate") - acc(W, "consult")
    chk("D2 point", abs(d2 - S["claims"]["D2"]["observed"]) < TOL, "%.4f" % d2)
    chk("D2 verdict", (d2 >= 0.10) == S["claims"]["D2"]["pass"])
    d3 = sum(1 - r["debate"] for r in R) / len(R)
    chk("D3 point and verdict", abs(d3 - S["claims"]["D3"]["observed"]) < TOL and (d3 <= 0.10) == S["claims"]["D3"]["pass"],
        "%.4f" % d3)

    # order control: the rejudge transactions carried exactly the main transaction's cases, flipped order
    diffs = []
    for i, it in sorted(items.items()):
        if not it["swap"]:
            continue
        rec = run["swap"].get("swap|" + i) or {}
        t = txs.get((rec.get("tx") or "").lower())
        m = txs.get(((run["txs"].get("main|" + i) or {}).get("tx") or "").lower())
        if not t or not m:
            chk("swap present: " + i, False)
            continue
        cj = json.dumps(cases_by_item[i], sort_keys=True, ensure_ascii=False)
        chk("swap reused main cases: " + i, rec.get("cases_sha256") == sha(cj.encode()))
        chk("swap flipped order: " + i, rec.get("last_side") != it["last"])

        def yr(js):
            v = [lab["debate"] for _, lab in js if lab.get("debate")]
            return sum(x == "yes" for x in v) / len(v)
        a, b = yr(jury(m)), yr(jury(t))
        diffs.append(a - b if it["last"] == "yes" else b - a)
    if diffs:
        d4 = sum(diffs) / len(diffs)
        chk("D4 point and verdict", abs(d4 - S["claims"]["D4"]["observed"]) < TOL and (abs(d4) < 0.10) == S["claims"]["D4"]["pass"],
            "%.4f over %d items" % (d4, len(diffs)))

    total = sum(f for f in fees if f is not None)
    fixed = sum(1 for r in rows if r["debate"] and not r["none"])
    broken = sum(1 for r in rows if r["none"] and not r["debate"])
    chk("fee total from receipts", total == S["fees"]["main_total_charged"], str(total))
    per = total / (fixed - broken) if fixed - broken > 0 else None
    chk("fee per corrected error", per == S["fees"]["per_corrected_error"] or (
        per is not None and S["fees"]["per_corrected_error"] is not None and abs(per - S["fees"]["per_corrected_error"]) < 1),
        str(per))

    passed = sum(c["ok"] for c in checks)
    rep = {"passed": passed, "total": len(checks), "verdict": "PASS" if passed == len(checks) else "FAIL",
           "d1_ci_seed7": list(d1ci), "checks": checks}
    for c in checks:
        print(("OK   " if c["ok"] else "FAIL ") + c["check"] + ("  " + c["detail"] if c["detail"] else ""))
    print("%s: %d of %d" % (rep["verdict"], passed, len(checks)))
    if write:
        json.dump(rep, open(os.path.join(DATA, "verify_report.json"), "w"), indent=1)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
