#!/usr/bin/env python3
"""Independent verifier. Imports nothing from gg/ or glground.py. From the raw receipts
(data/live/transactions.jsonl.gz), the frozen item set and the committed checklists it:
  * decodes every round's leader result with its own calldata decoder;
  * re-implements the quote normalisation, the quote check and the AND/OR recombination (written
    separately: token-based, its own number-word reader) and re-scores every stored element claim;
  * recounts G1 to G4 and both controls, and compares them with data/summary.json;
  * checks the pinned hashes in data/prereg.json and that the pre-registration and the checklist commit
    predate the first transaction.
Writes data/verify.json. Exit 1 on any FAIL.

    python3 verify.py
"""
import base64
import gzip
import hashlib
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(ROOT))
D = os.path.join(ROOT, "data")
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": str(detail)[:300]})


# ------------------------------------------------------------------ calldata decoder (own)
def leb(b, i):
    v, sh = 0, 0
    while True:
        c = b[i]
        i += 1
        v += (c & 127) << sh
        sh += 7
        if c < 128:
            return v, i


def value(b, i):
    h, i = leb(b, i)
    kind, n = h % 8, h // 8
    if kind == 0:
        if n == 3:
            return b[i:i + 20].hex(), i + 20
        return [None, False, True][n], i
    if kind == 1:
        return n, i
    if kind == 2:
        return -(n + 1), i
    if kind in (3, 4):
        x = b[i:i + n]
        return (x.decode() if kind == 4 else x), i + n
    if kind == 5:
        arr = []
        for _ in range(n):
            x, i = value(b, i)
            arr.append(x)
        return arr, i
    obj = {}
    for _ in range(n):
        ln, i = leb(b, i)
        key = b[i:i + ln].decode()
        i += ln
        obj[key], i = value(b, i)
    return obj, i


def leader_payload(rnd):
    seats = [s for s in rnd.get("leader_result") or [] if s.get("mode") == "leader"]
    if not seats or not seats[-1].get("result"):
        return None
    b = base64.b64decode(seats[-1]["result"])
    if not b or b[0] != 0:
        return None
    v = value(b, 1)[0]
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ quote check (own re-implementation)
SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
TENS = {w: 10 * (k + 2) for k, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
BIG = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9}
NUMW = set(SMALL) | set(TENS) | set(BIG) | {"hundred"}
SUBST = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ",
         "‚": "'", "‛": "'", "′": "'", "`": "'", "´": "'", "„": '"', "‟": '"',
         "″": '"', "«": '"', "»": '"', "‐": "-", "‑": "-", "‒": "-", "―": "-",
         "−": "-", " ": " ", " ": " ", " ": " ", "​": "", "﻿": "", "­": ""}


def words_value(ws):
    total = cur = 0
    for w in ws:
        if w in SMALL:
            cur += SMALL.index(w)
        elif w in TENS:
            cur += TENS[w]
        elif w == "hundred":
            cur = max(cur, 1) * 100
        else:
            total += max(cur, 1) * BIG[w]
            cur = 0
    return total + cur


def canon(s):
    s = "".join(SUBST.get(ch, ch) for ch in str(s or "")).lower()
    # number words: walk word tokens, separators between number words may be spaces, hyphens or "and"
    toks = re.findall(r"[^\W_]+|[\W_]+", s)
    out, k = [], 0
    while k < len(toks):
        if toks[k] in NUMW:
            j, run, last = k, [], k
            while j < len(toks):
                t = toks[j]
                if t in NUMW:
                    run.append(t)
                    last = j
                    j += 1
                elif re.fullmatch(r"(\s+|-)", t) or (t == "and" and run):
                    j += 1
                else:
                    break
            out.append(" %d " % words_value(run))
            k = last + 1
        else:
            out.append(toks[k])
            k += 1
    s = "".join(out)
    while True:
        s2 = re.sub(r"(\d),(\d\d\d)(?!\d)", r"\1\2", s)
        if s2 == s:
            break
        s = s2
    ws = re.sub(r"[\W_]+", " ", s).split()
    dedup = []
    for w in ws:
        if dedup and w.isdigit() and dedup[-1] == w:
            continue
        dedup.append(w)
    return " ".join(dedup)


def quote_valid(q, src_c):
    if not isinstance(q, str) or not q.strip() or len(q) > 800:
        return False
    parts = [canon(p) for p in re.split(r"\s*(?:\[\s*(?:\.\s*){3}\]|\(\s*(?:\.\s*){3}\)|…|\.\s*\.\s*\.)\s*", q)]
    parts = [p for p in parts if p]
    if not parts or len(parts) > 3 or any(len(p) < 12 for p in parts):
        return False
    hay, at = " " + src_c + " ", 0
    for p in parts:
        i = hay.find(" " + p + " ", at)
        if i < 0:
            return False
        at = i + len(p) + 1
    return True


def evaluate(node, vals):
    if isinstance(node, str):
        return vals[node]
    r = [evaluate(a, vals) for a in node["args"]]
    return all(r) if node["op"] == "AND" else any(r)


# ------------------------------------------------------------------ helpers
def wilson_lo_hi(k, n, z=1.959964):
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / den
    return round(100 * max(0, mid - h), 1), round(100 * min(1, mid + h), 1)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    pre = json.load(open(os.path.join(D, "prereg.json")))
    summ = json.load(open(os.path.join(D, "summary.json")))
    run = json.load(open(os.path.join(D, "live", "run.json")))
    ckc = json.load(open(os.path.join(D, "checklists.commit.json")))
    ck = json.load(open(os.path.join(D, "checklists.json")))

    # hashes and timing
    bad = [p for p, h in pre["pinned_sha256"].items() if sha(open(os.path.join(ROOT, p), "rb").read()) != h]
    check("pinned files unchanged since pre-registration", not bad, bad)
    fz = open(os.path.join(KIT, "research", "burden-flip", "data", "blindspot_v1.json"), "rb").read()
    fz_sha = open(os.path.join(KIT, "research", "burden-flip", "data", "blindspot_v1.sha256")).read().split()[0]
    check("frozen item set SHA-256 = its .sha256 file = pre-registered", sha(fz) == fz_sha == pre["item_set"]["sha256"], sha(fz))
    check("checklists.json SHA-256 = commit record", sha(open(os.path.join(D, "checklists.json"), "rb").read()) == ckc["sha256"])
    first = min(r.get("sent_at") or "9" for r in list(run["txs"].values()) + list(run["contracts"].values()))
    check("checklist commit < pre-registration < first transaction",
          ckc["committed_utc"] < pre["written_utc"] < first, (ckc["committed_utc"], pre["written_utc"], first))
    check("transactions sent <= 70", run["sent"] <= 70, run["sent"])

    # items
    fzj = json.loads(fz)
    lines = open(os.path.join(KIT, fzj["source_items"]["file"]), "rb").read().split(b"\n")
    items = {}
    for role in ("W", "R"):
        for x in fzj[role]:
            ln = lines[x["text_pointer"]["line"] - 1]
            assert sha(ln) == x["text_pointer"]["line_sha256"]
            it = json.loads(ln)
            items[x["id"]] = {"role": role, "gold": x["gold"], "q": it["question"], "text": it["text"]}
    check("51 items (17 W, 34 R) read through verified pointers",
          len(items) == 51 and sum(v["role"] == "W" for v in items.values()) == 17)

    def cl_of(iid):
        return ck["by_question"][ck["items"][iid]]["checklist"]

    # receipts
    raw = {}
    with gzip.open(os.path.join(D, "live", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            raw[r["job"]] = r["tx"]
    outs, mism_chain = [], 0
    for job, rec in run["txs"].items():
        tx = raw.get(job)
        if not tx:
            continue
        rounds = (tx.get("consensus_history") or {}).get("consensus_results") or []
        pays = [(i, leader_payload(r)) for i, r in enumerate(rounds)]
        pays = [(i, p) for i, p in pays if p]
        donors = rec.get("donors") or {}
        for i, p in pays:
            last = i == pays[-1][0]
            for it in p["items"]:
                src = items[it["id"]]
                cl = cl_of(donors.get(it["id"]) or it["id"])
                sc = canon(src["text"])
                claims = it.get("claims") or {}
                vals, qok = {}, {}
                for e in cl["elements"]:
                    c = claims.get(e["id"], ["not_established", ""])
                    qok[e["id"]] = c[0] == "holds" and quote_valid(c[1], sc)
                    vals[e["id"]] = qok[e["id"]]
                comb = evaluate(cl["combine"], vals)
                ans = comb == cl["yes_when"]
                chain_q = {k: v[0] for k, v in (it.get("q") or {}).items()}
                same = (chain_q == qok and comb == it["combined"] and ans == it["answer"])
                mism_chain += not same
                outs.append({"job": job, "arm": rec["arm"], "id": it["id"], "last": last,
                             "decided": tx.get("result_name") == "MAJORITY_AGREE", "answer": "yes" if ans else "no",
                             "whole": None if it["whole"] is None else ("yes" if it["whole"] else "no"),
                             "claims": claims, "qok": qok})
    check("G4: own re-implementation reproduces every on-chain quote check, combined value and answer",
          mism_chain == 0 and outs, "%d leader outputs, %d differ" % (len(outs), mism_chain))
    check("G4 count matches summary", summ["G4"]["leader_outputs"] == len(outs) and summ["G4"]["pass"] == (mism_chain == 0))

    def sc_arm(arm):
        d = {}
        for o in outs:
            if o["arm"] == arm and o["last"]:
                d[(o["job"], o["id"])] = o
        return list(d.values())
    main = {o["id"]: o for o in sc_arm("main")}
    W = [o for o in main.values() if items[o["id"]]["role"] == "W"]
    R_ = [o for o in main.values() if items[o["id"]]["role"] == "R"]
    good = lambda o: o["answer"] == items[o["id"]]["gold"]  # noqa: E731
    wf, rb = sum(map(good, W)), sum(not good(o) for o in R_)
    check("G1 W correct recount", summ["G1"]["W_correct"]["k"] == wf and summ["G1"]["W_correct"]["n"] == len(W), (wf, len(W)))
    check("G1 R broken recount", summ["G1"]["R_broken"]["k"] == rb and summ["G1"]["R_broken"]["n"] == len(R_), (rb, len(R_)))
    # own bootstrap (different RNG stream) - interval should agree to within 0.03
    rng = random.Random(4242)
    dw = [int(good(o)) for o in W]
    dr = [int(good(o)) - 1 for o in R_]
    n = len(dw) + len(dr)
    bs = sorted((sum(rng.choice(dw) for _ in dw) + sum(rng.choice(dr) for _ in dr)) / n for _ in range(10000))
    lo, hi = bs[250], bs[9749]
    s_lo, s_hi = summ["G1"]["net_gain_vs_reference"]["ci95"]
    check("G1 net gain: own bootstrap (seed 4242) interval within 0.03 of summary",
          abs(lo - s_lo) <= 0.03 and abs(hi - s_hi) <= 0.03 and (lo > 0) == (s_lo > 0), (round(lo, 4), round(hi, 4)))
    wo = sum(1 for o in main.values() if o["whole"] == items[o["id"]]["gold"])
    check("whole-question correct recount", summ["secondary_vs_whole"]["all"]["whole_correct"]["k"] == wo, wo)
    claimed = [(o, k) for o in main.values() for k, v in o["claims"].items() if v[0] == "holds"]
    ver = sum(1 for o, k in claimed if o["qok"][k])
    check("G2 claimed holds / verified recount",
          summ["G2"]["claimed_holds"] == len(claimed) and summ["G2"]["verified"]["k"] == ver, (len(claimed), ver))
    wm = sum(1 for o in W if o["whole"] is not None and o["whole"] != o["answer"])
    rm = sum(1 for o in R_ if o["whole"] is not None and o["whole"] != o["answer"])
    check("G3 mismatch recount", summ["G3"]["W_flagged"]["k"] == wm and summ["G3"]["R_flagged"]["k"] == rm, (wm, rm))
    sh = {o["id"]: o for o in sc_arm("shuffled")}
    acc_s = sum(map(good, sh.values()))
    acc_m = sum(good(main[i]) for i in sh if i in main)
    check("shuffled control recount", summ["controls"]["shuffled"]["shuffled_accuracy"]["k"] == acc_s and
          summ["controls"]["shuffled"]["main_accuracy_same_items"]["k"] == acc_m, (acc_s, acc_m, len(sh)))
    rep = sc_arm("repeat")
    diff = sum(1 for o in rep if o["id"] in main and o["answer"] != main[o["id"]]["answer"])
    check("noise floor recount", summ["controls"]["noise_floor"]["differ_from_main"]["k"] == diff and
          summ["controls"]["noise_floor"]["repeat_answers"] == len(rep), (diff, len(rep)))
    own = wilson_lo_hi(wf, len(W)) or (None, None)
    check("Wilson interval for G1 W correct (own formula, within 0.1 pp)",
          all(abs(a - b) <= 0.11 for a, b in zip(own, summ["G1"]["W_correct"]["wilson95"])), own)

    # normalisation spot checks against hand-written expectations
    src = canon("Either party may terminate by giving thirty (30) days’ written notice. Fee: $1,250,000.")
    check("normalisation: spelled-out digits, '(30)' duplicate, curly quotes, thousands separators",
          quote_valid("giving 30 days' written notice", src) and quote_valid("written notice. Fee: $1250000", src)
          and not quote_valid("giving 60 days written notice", src))

    fails = [c for c in CHECKS if c["result"] == "FAIL"]
    rep_ = {"checks": CHECKS, "pass": len(CHECKS) - len(fails), "total": len(CHECKS)}
    with open(os.path.join(D, "verify.json"), "w") as f:
        json.dump(rep_, f, indent=1)
        f.write("\n")
    for c in CHECKS:
        print("%-4s %s %s" % (c["result"], c["check"], "" if c["result"] == "PASS" else c["detail"]))
    print("verify: %d of %d PASS" % (rep_["pass"], rep_["total"]))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
