#!/usr/bin/env python3
"""Independent re-derivation of every headline figure from the raw receipts.

    python verify.py            check, print the report
    python verify.py --write    also write data/crosscheck.json

Shares no code with nf/: its own record parser, its own pairing, its own bootstrap (different
resampling code and seed), its own reading of the pre-registration. Standard library only.
Compares every figure with data/summary.json. Exit code 0 only if every check passes.
"""
import csv
import gzip
import hashlib
import json
import math
import os
import random
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
GROUP = {"K1": "copy", "K2": "copy", "T1": "short", "T2": "short", "L1": "long", "L2": "long"}
CHECKS = []


def check(name, ok, got=None, want=None):
    CHECKS.append({"check": name, "pass": bool(ok), "verify": got, "summary": want})


def close(a, b, tol=1e-6):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tol


# --------------------------------------------------------------------------------- raw inputs

def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def load_raw():
    recs = {}
    with gzip.open(os.path.join(D, "live", "transactions.jsonl.gz"), "rt", encoding="utf-8") as f:
        for ln in f:
            t = json.loads(ln)
            recs[t["hash"].lower()] = t
    return recs


UNESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", '"': '"', "\\": "\\", "/": "/"}


def read_line(stdout):
    """(text, digest, full) from an NF-OUT line, or None. A line cut by the stdout cap -> digest None."""
    m = re.search(r"^NF-OUT (.*)$", stdout or "", re.M)
    if not m:
        return None
    raw = m.group(1)
    try:
        o = json.loads(raw)
    except ValueError:
        k = raw.index('"text": "') + 9
        buf = []
        while k < len(raw) and raw[k] != '"':
            if raw[k] == "\\":
                if k + 1 >= len(raw):
                    break
                if raw[k + 1] == "u":
                    if k + 6 > len(raw):
                        break
                    buf.append(chr(int(raw[k + 2:k + 6], 16)))
                    k += 6
                    continue
                buf.append(UNESC.get(raw[k + 1], raw[k + 1]))
                k += 2
                continue
            buf.append(raw[k])
            k += 1
        return "".join(buf), None, False
    if "sha256" in o:
        return o["text"], o["sha256"], len(o["text"]) == o["len"]
    return o["text"], hashlib.sha256(o["text"].encode("utf-8")).hexdigest(), True


def model_label(m):
    return m.replace("policy:prd-", "", 1) if m and m.startswith("policy:prd-") else m


def collect():
    run = json.load(open(os.path.join(D, "live", "run.json"), encoding="utf-8"))
    raw = load_raw()
    job = {}
    for bucket, arm in (("precheck", "pre"), ("txs", "main")):
        for key, r in run.get(bucket, {}).items():
            if r.get("tx"):
                job[r["tx"].lower()] = (key, arm, r["pid"])
    seats = []
    for h, t in raw.items():
        if h not in job:
            continue
        key, arm, pid = job[h]
        cfg = {}
        cd = t.get("consensus_data") or {}
        every = list(cd.get("leader_receipt") or []) + list(cd.get("validators") or [])
        hist = (t.get("consensus_history") or {}).get("consensus_results") or []
        for e in hist:
            every += list(e.get("leader_result") or []) + list(e.get("validator_results") or [])
        for x in every:
            nc = x.get("node_config") or {}
            mm = nc.get("model") or (nc.get("primary_model") or {}).get("model")
            if nc.get("address") and mm and nc["address"].lower() not in cfg:
                cfg[nc["address"].lower()] = mm
        for rn, e in enumerate(hist):
            lr = e.get("leader_result") or []
            laddr = ""
            for x in lr:
                if x.get("mode") == "leader":
                    laddr = ((x.get("node_config") or {}).get("address") or "").lower()
            entries = [(x, "L" if x.get("mode") == "leader" else "R") for x in lr]
            entries += [(x, "V") for x in e.get("validator_results") or []]
            for x, kind in entries:
                nc = x.get("node_config") or {}
                addr = (nc.get("address") or "").lower() or (laddr if kind == "R" else "")
                bill = (((x.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
                billed = next(iter(bill), None)
                m = billed.split("/", 1)[1] if billed and "/" in billed else None
                m = m or nc.get("model") or (nc.get("primary_model") or {}).get("model") or cfg.get(addr)
                out = read_line((x.get("genvm_result") or {}).get("stdout"))
                seats.append({"h": h, "key": key, "arm": arm, "pid": pid, "rn": rn, "kind": kind,
                              "model": model_label(m), "vote": x.get("vote"), "out": out})
    lm = {(s["h"], s["rn"]): s["model"] for s in seats if s["kind"] == "L"}
    for s in seats:
        s["lm"] = lm.get((s["h"], s["rn"]))
    return run, seats


def same(a, b, ws=False):
    """True / False / None for two outputs (text, digest, full)."""
    ta, da, fa = a
    tb, db, fb = b
    if not ws:
        if da is not None and db is not None:
            return da == db
        n = min(len(ta), len(tb))
        return None if ta[:n] == tb[:n] else False
    if da is not None and da == db:
        return True
    xa, xb = re.sub(r"\s+", " ", ta).strip(), re.sub(r"\s+", " ", tb).strip()
    if fa and fb:
        return xa == xb
    n = min(len(xa), len(xb))
    return None if xa[:n] == xb[:n] else False


# --------------------------------------------------------------------------------- bootstrap

def boot(units, stat, reps=3000, seed=7):
    """units: pid -> list of transaction hashes. stat(multiplicity dict h->count) -> value or None."""
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        mult = defaultdict(int)
        for pid, hs in units.items():
            for _ in hs:
                mult[hs[int(rng.random() * len(hs))]] += 1
        v = stat(mult)
        if v is not None:
            vals.append(v)
    vals.sort()
    if not vals:
        return [None, None]
    lo = vals[int(0.025 * (len(vals) - 1))]
    hi = vals[int(math.ceil(0.975 * (len(vals) - 1)))]
    return [lo, hi]


def pair_list(outs, ws=False):
    """outs: seats with output. -> list of (pid, h1, h2, same_model, match) over determined pairs."""
    res, und = [], 0
    by = defaultdict(list)
    for s in outs:
        by[s["pid"]].append(s)
    for pid, ss in by.items():
        for i, a in enumerate(ss):
            for b in ss[i + 1:]:
                v = same(a["out"], b["out"], ws)
                if v is None:
                    und += 1
                    continue
                res.append((pid, a["h"], b["h"], a["model"] == b["model"], v, a["model"]))
    return res, und


def weighted(pairs, mult, cond):
    k = n = 0
    for pid, h1, h2, sm, v, m in pairs:
        if not cond(pid, sm, m):
            continue
        w = mult.get(h1, 0) * (mult.get(h2, 0) if h1 != h2 else 1)
        k += w * v
        n += w
    return (k / n) if n else None


def wilson(k, n, z=1.959963984540054):
    if not n:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, mid - half), min(1.0, mid + half)]


# --------------------------------------------------------------------------------- main

def main(argv):
    S = json.load(open(os.path.join(D, "summary.json"), encoding="utf-8"))
    P = json.load(open(os.path.join(D, "prereg.json"), encoding="utf-8"))
    run, seats = collect()

    # 1. integrity and ordering
    for ln in open(os.path.join(D, "live", "SHA256SUMS"), encoding="utf-8"):
        want, name = ln.split()
        check("raw sha256 " + name, sha_file(os.path.join(D, "live", name)) == want)
    body = json.dumps(P["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    check("prereg hash", hashlib.sha256(body.encode()).hexdigest() == P["sha256"] == run.get("prereg_sha256"))
    first_send = min(r["sent_at"] for b in ("precheck", "txs") for r in run.get(b, {}).values() if r.get("sent_at"))
    check("prereg registered before first transaction", P["registered_at_utc"] < first_send,
          P["registered_at_utc"], first_send)
    check("transactions sent <= 80", run["sent"] <= 80, run["sent"], 80)
    check("transactions sent", run["sent"] == S["transactions"]["sent_total"], run["sent"],
          S["transactions"]["sent_total"])

    # 2. sample
    sample = [s for s in seats if s["arm"] == "main" or (run.get("salt_main") is False and "|unsalted|" in s["key"])]
    outs = [s for s in sample if s["out"] is not None]
    check("seats in main sample", len(sample) == S["seats"]["in_main_sample"], len(sample), S["seats"]["in_main_sample"])
    check("seats with output", len(outs) == S["seats"]["with_output"], len(outs), S["seats"]["with_output"])
    units = defaultdict(list)
    for s in outs:
        if s["h"] not in units[s["pid"]]:
            units[s["pid"]].append(s["h"])

    # 3. pair rates, exact and whitespace-normalised, within and between model
    mine = {}
    for ws, tag in ((False, "exact"), (True, "normalized")):
        pairs, und = pair_list(outs, ws)
        ones = defaultdict(lambda: 1)
        for g in ("copy", "short", "long"):
            for kind, want_same in (("within_model", True), ("between_model", False)):
                cond = (lambda pid, sm, m, g=g, w=want_same: GROUP[pid] == g and sm == w)
                sel = [p for p in pairs if cond(p[0], p[3], p[5])]
                k, n = sum(p[4] for p in sel), len(sel)
                rate = k / n if n else None
                ref = S[kind][g][tag]
                check("%s %s %s pairs" % (kind, g, tag), n == ref["pairs"] and k == ref["matches"], [k, n],
                      [ref["matches"], ref["pairs"]])
                check("%s %s %s rate" % (kind, g, tag), close(rate, ref["rate"]), rate, ref["rate"])
                mine[(kind, g, tag)] = rate
                if tag == "exact" and n:
                    u = {p: h for p, h in units.items() if GROUP[p] == g}
                    ci = boot(u, lambda mult, c=cond: weighted(pairs, mult, c))
                    ok = ci[0] is not None and abs(ci[0] - ref["ci95"][0]) <= 0.03 and abs(ci[1] - ref["ci95"][1]) <= 0.03
                    check("%s %s exact CI (independent bootstrap, +-0.03)" % (kind, g), ok, ci, ref["ci95"])

    # 4. per-model long self-match and C3
    pairs, _ = pair_list(outs)
    pm = defaultdict(lambda: [0, 0])
    for pid, h1, h2, sm, v, m in pairs:
        if sm and GROUP[pid] == "long":
            pm[m][0] += v
            pm[m][1] += 1
    elig = {m: k / n for m, (k, n) in pm.items() if n >= 10}
    c3 = min(elig.values()) if elig else None
    check("C3 observed (min long self-match, >=10 pairs)", close(c3, S["claims"]["C3"]["observed"]), c3,
          S["claims"]["C3"]["observed"])
    check("C3 eligible models", len(elig) == S["claims"]["C3"]["eligible_models"], len(elig),
          S["claims"]["C3"]["eligible_models"])

    # 5. C4 ratio
    w_l, b_l = mine[("within_model", "long", "exact")], mine[("between_model", "long", "exact")]
    c4 = (1 - w_l) / (1 - b_l) if (w_l is not None and b_l is not None and b_l < 1) else None
    check("C4 ratio", close(c4, S["claims"]["C4"]["observed"]), c4, S["claims"]["C4"]["observed"])

    # 6. consensus-relevant same-model disagreement, short prompts: by hash and by the chain's own vote
    lead_out = {(s["h"], s["rn"]): s for s in outs if s["kind"] == "L"}
    res = {}
    for g, gs in (("short", ("copy", "short")), ("long", ("long",))):
        rows = []
        for s in outs:
            if s["kind"] != "V" or GROUP[s["pid"]] not in gs or s["vote"] not in ("agree", "disagree"):
                continue
            L = lead_out.get((s["h"], s["rn"]))
            if not L:
                continue
            v = same(s["out"], L["out"])
            if v is None:
                continue
            rows.append((s["pid"], s["h"], s["model"] == L["model"], not v, s["vote"] == "disagree"))
        sm = [r for r in rows if r[2]]
        k_h, k_v, n = sum(r[3] for r in sm), sum(r[4] for r in sm), len(sm)
        ref = S["consensus_same_model_disagree"][g]
        check("same-model disagree by hash (%s)" % g, k_h == ref["same_model_by_hash"]["count"] and
              n == ref["same_model_by_hash"]["n"], [k_h, n], [ref["same_model_by_hash"]["count"], ref["same_model_by_hash"]["n"]])
        check("same-model disagree by vote (%s)" % g, k_v == ref["same_model_by_vote"]["count"], k_v,
              ref["same_model_by_vote"]["count"])
        check("every vote agrees with the hash comparison (%s)" % g, all(r[3] == r[4] for r in rows),
              sum(r[3] == r[4] for r in rows), len(rows))
        u = defaultdict(list)
        for r in sm:
            if r[1] not in u[r[0]]:
                u[r[0]].append(r[1])

        def st(mult, sm=sm):
            kk = nn = 0
            for pid, h, _, d, _v in sm:
                kk += mult.get(h, 0) * d
                nn += mult.get(h, 0)
            return kk / nn if nn else None
        res[g] = (k_h / n if n else None, boot(u, st) if n else [None, None])

    # 7. atlas same-model disagreement, from the original atlas file if present, else the slice
    atlas_src = os.path.join(os.path.dirname(HERE), "receipts-atlas", "data", "atlas_seats.csv.gz")
    a = S["atlas"]
    if os.path.exists(atlas_src):
        check("atlas source sha256", sha_file(atlas_src) == a["source_sha256"])
        rows = list(csv.DictReader(gzip.open(atlas_src, "rt", encoding="utf-8")))
        lead = {(r["hash"], r["round_idx"]): model_label(r["configured_model"])
                for r in rows if r["role"] == "leader" and r["configured_model"]}
        vs = [(model_label(r["configured_model"]), lead.get((r["hash"], r["round_idx"])), r["vote"])
              for r in rows if r["role"] == "validator" and r["configured_model"]]
        vs = [x for x in vs if x[1] and x[2] in ("agree", "disagree")]
    else:
        rows = list(csv.DictReader(open(os.path.join(D, "atlas_same_model.csv"), encoding="utf-8")))
        vs = [(r["model"], r["leader_model"], r["vote"]) for r in rows if r["vote"] in ("agree", "disagree")]
    smv = [x for x in vs if x[0] == x[1]]
    ka, na = sum(x[2] == "disagree" for x in smv), len(smv)
    check("atlas same-model disagree", ka == a["same_model"]["disagree"] and na == a["same_model"]["n"], [ka, na],
          [a["same_model"]["disagree"], a["same_model"]["n"]])
    a_ci = wilson(ka, na)
    s_rate, s_ci = res["short"]
    overlap = None if None in s_ci else not (a_ci[1] < s_ci[0] or s_ci[1] < a_ci[0])
    check("C5 overlap verdict (own intervals)", overlap == S["claims"]["C5"]["observed"], overlap,
          S["claims"]["C5"]["observed"])

    # 7b. exploratory: empty outputs and long pairs without them
    emp = defaultdict(int)
    for s_ in outs:
        if s_["out"][0] == "" and s_["out"][2]:
            emp["%s|%s" % (s_["model"], s_["pid"])] += 1
    check("empty outputs by model and prompt", dict(emp) == S["exploratory"]["empty_outputs_by_model_prompt"],
          dict(emp), S["exploratory"]["empty_outputs_by_model_prompt"])
    ne, _ = pair_list([s_ for s_ in outs if not (s_["out"][0] == "" and s_["out"][2])])
    sel = [p for p in ne if GROUP[p[0]] == "long" and p[3]]
    ref = S["exploratory"]["long_without_empty_outputs"]["within_model"]
    check("long within-model pairs without empty outputs", [sum(p[4] for p in sel), len(sel)] ==
          [ref["matches"], ref["pairs"]], [sum(p[4] for p in sel), len(sel)], [ref["matches"], ref["pairs"]])

    # 8. verdicts from the thresholds in prereg.json
    th = {c["id"]: c for c in P["registration"]["claims"]}
    obs = {"C1": mine[("within_model", "copy", "exact")], "C2": mine[("within_model", "short", "exact")],
           "C3": c3, "C4": c4, "C5": overlap}
    for cid, c in th.items():
        o = obs[cid]
        if o is None:
            v = "not testable"
        elif c["direction"] == "ge":
            v = "supported" if o >= c["value"] else "not supported"
        elif c["direction"] == "lt":
            v = "supported" if o < c["value"] else "not supported"
        else:
            v = "supported" if o else "not supported"
        check("verdict " + cid, v == S["claims"][cid]["verdict"], v, S["claims"][cid]["verdict"])

    ok = all(c["pass"] for c in CHECKS)
    report = {"schema": "consensus-noise-floor.crosscheck.v1", "pass": ok,
              "passed": sum(c["pass"] for c in CHECKS), "total": len(CHECKS), "checks": CHECKS,
              "independent_values": {"C1": obs["C1"], "C2": obs["C2"], "C3": c3, "C4": c4,
                                     "C5_this_study_same_model_disagree_short": s_rate, "C5_this_study_ci95": s_ci,
                                     "C5_atlas": [ka, na], "C5_atlas_ci95": a_ci}}
    if "--write" in argv:
        with open(os.path.join(D, "crosscheck.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, sort_keys=True, default=str)
            f.write("\n")
    for c in CHECKS:
        if not c["pass"]:
            print("FAIL", c["check"], c["verify"], c["summary"])
    print("verify: %d of %d checks pass" % (report["passed"], report["total"]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
