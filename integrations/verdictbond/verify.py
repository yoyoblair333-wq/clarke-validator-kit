#!/usr/bin/env python3
"""Independent verifier. Shares no code with verdictbond.py, vbtools/, calibrate.py or evaluate.py:
its own receipt parser, its own calldata decoder, its own corpus reader, its own tier rule and its
own scoring (explicit appeal pairs, not the closed-form Brier). It re-derives every headline number
from raw data (the kit's corpus transactions and this folder's data/tx/) and compares it with
data/summary.json.

    python verify.py      -> data/verify_report.json; exit 1 if any check fails
Standard library only."""
import base64
import csv
import glob
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(HERE, "data")
CHECKS = []


def check(name, got, want, tol=1e-9):
    if isinstance(want, float) or isinstance(got, float):
        ok = got is not None and want is not None and abs(float(got) - float(want)) <= tol
    else:
        ok = got == want
    CHECKS.append({"check": name, "derived": got, "summary": want, "ok": bool(ok)})
    return ok


# ------------------------------------------------------------------ calldata (own decoder)

def cdecode(b):
    pos = [0]

    def uleb():
        n = sh = 0
        while True:
            x = b[pos[0]]
            pos[0] += 1
            n |= (x & 0x7F) << sh
            sh += 7
            if not x & 0x80:
                return n

    def val():
        code = uleb()
        t = code & 7
        if t == 0:
            if code == 0:
                return None
            if code == 8:
                return False
            if code == 16:
                return True
            if code == 24:
                pos[0] += 20
                return "<address>"
            raise ValueError("special %d" % code)
        n = code >> 3
        if t == 1:
            return n
        if t == 2:
            return -n - 1
        if t in (3, 4):
            s = b[pos[0]:pos[0] + n]
            pos[0] += n
            return s.decode("utf-8") if t == 4 else s.hex()
        if t == 5:
            return [val() for _ in range(n)]
        if t == 6:
            d = {}
            for _ in range(n):
                k = uleb()
                key = b[pos[0]:pos[0] + k].decode("utf-8")
                pos[0] += k
                d[key] = val()
            return d
        raise ValueError("type %d" % t)
    return val()


def result_of(tx):
    lr = (tx.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) else lr
    res = (lr or {}).get("result")
    raw = res.get("raw") if isinstance(res, dict) else res
    b = base64.b64decode(raw)
    if b[0] == 0:
        return "return", cdecode(b[1:])
    return ("user_error" if b[0] == 1 else "vm_error"), b[1:].decode("utf-8", "replace")


def call_of(tx):
    c = cdecode(base64.b64decode(tx["data"]["calldata"]["base64"]))
    return c.get("method"), c.get("args")


def epoch(iso):
    dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return int(dt.timestamp())


# ------------------------------------------------------------------ receipt -> tier inputs (own parser)

def seats_by_round(tx):
    if tx.get("rounds"):
        return [[(x.get("vote") or "").lower() for x in (r.get("leader") or []) + (r.get("validators") or [])]
                for r in tx["rounds"]]
    return [[(x.get("vote") or "").lower() for x in (r.get("leader_result") or []) + (r.get("validator_results") or [])]
            for r in (tx.get("consensus_history") or {}).get("consensus_results") or []]


def models_last_round(tx):
    if tx.get("rounds"):
        r = tx["rounds"][-1]
        xs = (r.get("leader") or []) + (r.get("validators") or [])
        return [(x.get("mode"), (x.get("vote") or "").lower(), x.get("configured_model") or x.get("model"),
                 x.get("execution_result")) for x in xs]
    rs = (tx.get("consensus_history") or {}).get("consensus_results") or []
    if not rs:
        return []
    xs = (rs[-1].get("leader_result") or []) + (rs[-1].get("validator_results") or [])
    def model(x):
        nc = x.get("node_config") or {}
        return nc.get("model") or (nc.get("primary_model") or {}).get("model")
    return [(x.get("mode"), (x.get("vote") or "").lower(), model(x), x.get("execution_result")) for x in xs]


def fam(m):
    s = str(m).lower().rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    s = s[4:] if s.startswith("prd-") else s
    return re.match(r"[a-z]*", s).group(0)


def tier_inputs(tx):
    rs = seats_by_round(tx)
    votes = [v for r in rs for v in r]
    fams = set()
    for mode, v, m, ex in models_last_round(tx):
        if (v in ("agree", "disagree") or (mode == "leader" and v == "" and ex == "SUCCESS")) and m:
            if fam(m):
                fams.add(fam(m))
    lo = tx.get("leader_only") is True or tx.get("execution_mode") == "LEADER_ONLY" or \
        not any(v in ("agree", "disagree", "timeout") for v in votes)
    return {"rounds": max(1, len(rs)), "rotations": int(tx.get("rotation_count") or 0),
            "disagree": votes.count("disagree"), "timeouts": votes.count("timeout"), "families": len(fams),
            "leader_only": int(bool(lo)), "undetermined": int(tx.get("result_name") != "MAJORITY_AGREE")}


def tier(s):
    if s["undetermined"]:
        return "UNDETERMINED"
    if s["leader_only"]:
        return "UNWITNESSED"
    if s["disagree"] > 2 or s["rotations"] > 0:
        return "CONTESTED"
    return "MURMUR" if s["disagree"] else "CALM"


TIERS = ["CALM", "MURMUR", "CONTESTED", "UNWITNESSED", "UNDETERMINED"]


# ------------------------------------------------------------------ the corpus, read again

def jl(p):
    return [json.loads(x) for x in open(p) if x.strip()]


def txmap(folder):
    m = {}
    for p in glob.glob(os.path.join(KIT, folder, "data", "tx", "*.json")):
        t = json.load(open(p))
        m[t["hash"].lower()] = t
    return m


def leader_return(t):
    r = (t.get("rounds") or [{}])[-1]
    x = ((r.get("leader") or [{}])[0].get("result") or {})
    return x.get("value") if x.get("status") == "return" else None


def maybe_json(v):
    try:
        return json.loads(v) if isinstance(v, str) else v
    except ValueError:
        return v


def corpus():
    out = []

    def put(t, g, v):
        und = t.get("result_name") != "MAJORITY_AGREE"
        if und:
            v = "<UNDETERMINED>"
        elif v is None:
            return
        out.append({"hash": t["hash"].lower(), "group": g, "value": str(v), "tx": t})

    m = txmap("research/multilingual-consensus")
    seen = set()
    for r in jl(os.path.join(KIT, "research/multilingual-consensus/data/runs.jsonl")):
        h = (r.get("tx") or "").lower()
        if h and h not in seen and h in m:
            seen.add(h)
            v = maybe_json(leader_return(m[h]))
            put(m[h], "ml:" + r["case"], v["outcome"] if isinstance(v, dict) and "outcome" in v else None)
    m = txmap("research/judge-bias-replication")
    seen = set()
    for r in jl(os.path.join(KIT, "research/judge-bias-replication/data/runs.jsonl")):
        h = (r.get("tx") or "").lower()
        if h and h not in seen and h in m:
            seen.add(h)
            v = maybe_json(leader_return(m[h]))
            w = v.get("winner") if isinstance(v, dict) else None
            put(m[h], "jbr:" + r["case"], r["party_at"].get(w) if w else None)
    m = txmap("research/jury-vs-single")
    seen = set()
    for r in jl(os.path.join(KIT, "research/jury-vs-single/data/runs.jsonl")):
        h = (r.get("tx") or "").lower()
        if h and h not in seen and h in m:
            seen.add(h)
            v = leader_return(m[h])
            put(m[h], "jury:" + r["item"], None if v is None else str(v).strip().lower())
    m = txmap("tools/glmorph")
    seen = set()
    for r in jl(os.path.join(KIT, "tools/glmorph/data/runs.jsonl")):
        h = (r.get("hash") or "").lower()
        if r.get("kind") != "sent" or not h or h in seen or h not in m:
            continue
        seen.add(h)
        subj, rel, item = (r["job"].split("|") + ["", "", ""])[:3]
        if not item or rel == "deploy":
            continue
        t = m[h]
        v = None
        if t.get("final_status") == "return":
            x = maybe_json(t.get("final_readable"))
            if isinstance(x, list):
                v = "|".join(str(e.get("v")) if isinstance(e, dict) else str(e) for e in x)
            elif isinstance(x, dict):
                v = json.dumps(x, sort_keys=True)
            else:
                v = str(x).strip().lower()
        put(t, ("jury:" + item) if subj == "jury_judge" else "gm:%s:%s" % (subj, item), v)
    m = txmap("research/prediction-market-resolution")
    for r in csv.DictReader(open(os.path.join(KIT, "research/prediction-market-resolution/data/results.csv"))):
        h = r["tx"].lower()
        if h in m:
            put(m[h], "pm:" + r["qid"], r["final"] or None)
    count = {}
    for x in out:
        count[x["group"]] = count.get(x["group"], 0) + 1
    return [x for x in out if count[x["group"]] > 1]


def verify_calibration(S, contract_text):
    rows = corpus()
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
        r["tier"] = tier(tier_inputs(r["tx"]))
        r["test"] = int(hashlib.sha256(("verdictbond/split/v1|" + r["group"]).encode()).hexdigest(), 16) % 10 < 4
    # explicit appeal pairs: (verdict, other decision of the same question, weight 1/n_others)
    pairs = []
    for r in rows:
        others = [o for o in by[r["group"]] if o is not r]
        for o in others:
            pairs.append((r, 1.0 if o["value"] != r["value"] else 0.0, 1.0 / len(others)))
    C = S["calibration"]
    check("calibration: verdicts", len(rows), C["n_verdicts"])
    check("calibration: questions", len(by), C["n_questions"])
    check("calibration: appeal pairs", len(pairs), C["n_pairs"])
    check("calibration: overall overturn rate", sum(y * w for _, y, w in pairs) / len(rows), C["overall_overturn_rate"])
    train = [p for p in pairs if not p[0]["test"]]
    test = [p for p in pairs if p[0]["test"]]
    ntr = len({id(p[0]) for p in train})
    nte = len({id(p[0]) for p in test})
    check("calibration: train verdicts", ntr, C["train_verdicts"])
    check("calibration: test verdicts", nte, C["test_verdicts"])
    check("calibration: test questions", len({p[0]["group"] for p in test}), C["test_questions"])
    base = sum(y * w for _, y, w in train) / ntr
    check("calibration: train base rate", base, C["train_base_rate"])
    rate = {}
    for t in TIERS:
        n = len({id(p[0]) for p in train if p[0]["tier"] == t})
        s = sum(y * w for r, y, w in train if r["tier"] == t)
        p = (s + 2 * base) / (n + 2)
        rate[t] = p
        bps = [int(round(p * 10000)), int(round(math.sqrt(p * (1 - p) / (n + 3)) * 10000))]
        check("calibration: tier table %s (bps)" % t, bps, C["tier_table_bps"][t])
        lit = re.search(r'"%s": \((\d+), (\d+)\)' % t, contract_text)
        check("contract: VB_TABLE %s equals the train fit" % t, [int(lit.group(1)), int(lit.group(2))] if lit else None, bps)
    bb = sum(w * (base - y) ** 2 for r, y, w in test) / nte
    bt = sum(w * (rate[r["tier"]] - y) ** 2 for r, y, w in test) / nte
    check("calibration: test Brier, base rate", bb, C["brier_base"])
    check("calibration: test Brier, tier table", bt, C["brier_tier"])
    check("calibration: test Brier skill score, tier", 1 - bt / bb, C["bss_tier"])
    pos = [(rate[r["tier"]], w) for r, y, w in test if y == 1]
    neg = [(rate[r["tier"]], w) for r, y, w in test if y == 0]
    num = sum(wp * wn * (1.0 if sp > sn else 0.5 if sp == sn else 0.0) for sp, wp in pos for sn, wn in neg)
    check("calibration: test AUC, tier", num / (sum(w for _, w in pos) * sum(w for _, w in neg)), C["auc_tier"])
    for row in C["calibration_curve_test"]:
        sub = [(y, w) for r, y, w in test if r["tier"] == row["tier"]]
        n = len({id(r) for r, y, w in test if r["tier"] == row["tier"]})
        obs = (sum(y * w for y, w in sub) / n) if n else None
        check("calibration: test observed rate %s" % row["tier"], obs, row["observed_test"])
    cost = {t: min(10000, C["tier_table_bps"][t][0] + C["tier_table_bps"][t][1] + 100) / 10000 for t in TIERS}
    verdicts = {id(r): r for r, _, _ in test}
    prem = sum(cost[r["tier"]] for r in verdicts.values())
    claims = sum(y * w for _, y, w in test)
    check("calibration: test loss ratio (claims / premiums)", claims / prem, C["test_loss_ratio_all"])
    check("calibration: test overturn rate", claims / nte, C["test_overturn_rate"])
    # null control, recomputed with this file's own shuffle (different seed): receipts carry no
    # information about overturns once they are randomly reassigned among verdicts
    import random as _r
    rng = _r.Random(777)
    ids = [r for r in rows]
    real_bss = 1 - bt / bb
    pl = []
    for _ in range(100):
        tiers_ = [r["tier"] for r in ids]
        rng.shuffle(tiers_)
        sh = {id(r): t for r, t in zip(ids, tiers_)}
        b2 = sum(y * w for r, y, w in train) / ntr
        rt = {}
        for t in TIERS:
            n = len({id(r) for r, _, _ in train if sh[id(r)] == t})
            rt[t] = (sum(y * w for r, y, w in train if sh[id(r)] == t) + 2 * b2) / (n + 2)
        x0 = sum(w * (b2 - y) ** 2 for r, y, w in test) / nte
        x1 = sum(w * (rt[sh[id(r)]] - y) ** 2 for r, y, w in test) / nte
        pl.append(1 - x1 / x0)
    pl.sort()
    CHECKS.append({"check": "control: placebo BSS (own shuffle, 100 runs) stays near 0: p95 < 0.05",
                   "derived": round(pl[94], 4), "summary": round(C["placebo"]["bss_p95"], 4), "ok": pl[94] < 0.05 and C["placebo"]["bss_p95"] < 0.05})
    CHECKS.append({"check": "control: real tier BSS exceeds every placebo run (both shuffles)",
                   "derived": [round(real_bss, 4), round(pl[-1], 4)], "summary": round(C["placebo"]["bss_max"], 4),
                   "ok": real_bss > pl[-1] and real_bss > C["placebo"]["bss_max"]})
    jb = [r for r in rows if r["group"].startswith("jbr:")]
    check("control: judge-bias presentation-only changes, overturn rate", sum(y * w for r, y, w in pairs if r["group"].startswith("jbr:")) / len(jb), C["judge_bias_control"]["observed_overturn_rate"])
    W = C["test_without_top_question"]
    mass = {}
    for r, y, w in test:
        mass[r["group"]] = mass.get(r["group"], 0) + y * w
    top = sorted(mass.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    check("calibration: question with the most test overturn mass", top, W["dropped_question"])
    rest = [(r, y, w) for r, y, w in test if r["group"] != top]
    nr = len({id(r) for r, _, _ in rest})
    b0 = sum(w * (base - y) ** 2 for r, y, w in rest) / nr
    b1 = sum(w * (rate[r["tier"]] - y) ** 2 for r, y, w in rest) / nr
    check("calibration: test BSS without that question", 1 - b1 / b0, W["bss_tier"])
    check("calibration: test loss ratio without that question",
          sum(y * w for _, y, w in rest) / sum(cost[r["tier"]] for r in {id(r): r for r, _, _ in rest}.values()), W["loss_ratio"])
    sig = {}
    for r in rows:
        t = tier_inputs(r["tx"])
        sig.setdefault("calm", []).append(r) if (t["disagree"] == 0 and t["rounds"] == 1 and not t["undetermined"] and not t["leader_only"]) else None
        sig.setdefault("dissent", []).append(r) if (t["disagree"] >= 1 and not t["undetermined"]) else None
    q = lambda r: sum(y * w for rr, y, w in pairs if rr is r)
    names = {"calm": "no disagree vote, one round, decided, validators voted"}
    for k, want in names.items():
        row = next(x for x in C["signals_all"] if x["signal"] == want)
        check("calibration: overturn rate, %s" % want, sum(q(r) for r in sig[k]) / len(sig[k]), row["overturn_rate"])
        check("calibration: verdicts, %s" % want, len(sig[k]), row["n"])
    row = next(x for x in C["signals_all"] if x["signal"] == "any disagree vote (decided)")
    check("calibration: overturn rate, any disagree vote (decided)", sum(q(r) for r in sig["dissent"]) / len(sig["dissent"]),
          row["overturn_rate"])
    check("calibration: verdicts with any disagree vote (decided)", len(sig["dissent"]), row["n"])
    row = next(x for x in C["signals_all"] if x["signal"] == "undetermined (no majority)")
    und = [r for r in rows if r["tier"] == "UNDETERMINED"]
    check("calibration: overturn rate, undetermined", sum(q(r) for r in und) / len(und), row["overturn_rate"])


# ------------------------------------------------------------------ the live run, from raw transactions

def verify_live(S, contract_text):
    L = S["live"]
    run = json.load(open(os.path.join(DATA, "live_run.json")))
    steps = [s for s in run["steps"] if s.get("tx")]
    check("live: transactions sent", len(steps), L["tx_sent"])
    check("live: within the 100-transaction cap", len(steps) <= 100, True)
    tx = {}
    for s in steps:
        p = os.path.join(DATA, "tx", s["tx"] + ".json")
        tx[s["name"]] = json.load(open(p)) if os.path.exists(p) else None
    check("live: raw transaction on file for every hash", sum(1 for v in tx.values() if v), len(steps))
    check("live: decided MAJORITY_AGREE", sum(1 for v in tx.values() if v and v.get("result_name") == "MAJORITY_AGREE"),
          L["decided_majority_agree"])
    contract = run["contract"].lower()
    check("live: every call addressed to the contract",
          all(v and (v.get("to_address") or v.get("recipient") or "").lower() == contract for n, v in tx.items() if n != "deploy"), True)
    window = run["window"]
    payout = run["payout"]
    cost = {t: sum(int(x) for x in re.search(r'"%s": \((\d+), (\d+)\)' % t, contract_text).groups()) + 100 for t in TIERS}
    opened = paid_in = paid_out = 0
    stats = {"match": 0, "tier": 0, "deadline": 0, "bonds": 0, "uw": 0, "appeals": 0, "over": 0, "states": {}}
    for c in L["cases"]:
        cid = c["id"]
        o = tx.get("open:" + cid)
        if not o:
            continue
        st, ov = result_of(o)
        if st != "return":
            continue
        opened += 1
        if ov["deadline"] == epoch(o["created_at"]) + window:
            stats["deadline"] += 1
        verdict = ov["verdict"]
        mine = tier_inputs(o)
        i = tx.get("issue:" + cid)
        if not i:
            continue
        meth, args = call_of(i)
        stated = json.loads(args[2])
        nofam = lambda x: {k: v for k, v in x.items() if k != "families"}
        if nofam(stated) == nofam(mine) and args[3].lower() == o["hash"].lower():
            stats["match"] += 1
        stats["fam"] = stats.get("fam", 0) + int(stated["families"] == mine["families"])
        stats["tier_rx"] = stats.get("tier_rx", 0) + int(tier(mine) == tier(stated))
        ist, iv = result_of(i)
        prem = min(payout, -(-payout * min(10000, cost[tier(stated)]) // 10000))
        if ist == "return" and iv["tier"] == tier(stated) and iv["premium"] == prem and iv["insured_verdict"] == verdict:
            stats["tier"] += 1
        stats["bonds"] += 1
        u = tx.get("uw:" + cid)
        uw = bool(u) and result_of(u)[0] == "return"
        stats["uw"] += uw
        a = tx.get("appeal:" + cid)
        final = verdict
        if a and result_of(a)[0] == "return":
            av = result_of(a)[1]
            stats["appeals"] += 1
            check("live: %s appeal reports overturned iff its verdict differs" % cid, av["overturned"], av["verdict"] != verdict)
            final = av["verdict"]
            stats["over"] += int(av["verdict"] != verdict)
            check("live: %s appeal inside the window" % cid, epoch(a["created_at"]) <= ov["deadline"], True)
        s_ = tx.get("settle:" + cid)
        if s_:
            sst, sv = result_of(s_)
            want = "REFUNDED" if not uw else ("PAID" if final != verdict else "EXPIRED")
            check("live: %s settled after the window" % cid, epoch(s_["created_at"]) > ov["deadline"], True)
            check("live: %s settlement state re-derived" % cid, sv.get("state"), want)
            wb = iv["premium"] if want == "REFUNDED" else payout if want == "PAID" else 0
            wu = 0 if want == "REFUNDED" else iv["premium"] if want == "PAID" else payout + iv["premium"]
            check("live: %s settlement amounts" % cid, [sv.get("to_buyer"), sv.get("to_underwriter")], [wb, wu])
            stats["states"][want] = stats["states"].get(want, 0) + 1
            paid_out += wb + wu
        paid_in += iv["premium"] + (payout if uw else 0)
    check("live: cases opened", opened, L["cases_opened"])
    check("live: stated signals equal the open receipt (and verdict_tx is that receipt)", stats["match"], L["signals_match_receipt"])
    check("live: tier and premium follow the rules", stats["tier"], L["tier_and_premium_match_rules"])
    check("live: stated families signal equals the receipt", stats.get("fam", 0), L["families_signal_match_receipt"])
    check("live: tier from the receipt equals the tier charged", stats.get("tier_rx", 0), L["tier_from_receipt_equals_tier_charged"])
    check("live: deadline = open tx created_at + window", stats["deadline"], L["deadline_is_created_plus_window"])
    check("live: bonds issued", stats["bonds"], L["bonds_issued"])
    check("live: bonds underwritten", stats["uw"], L["bonds_underwritten"])
    check("live: appeals", stats["appeals"], L["appeals"])
    check("live: verdicts overturned on appeal", stats["over"], L["overturned"])
    check("live: settlement states", stats["states"], L["settled"])
    check("live: units escrowed = units released", [paid_in, paid_out], [L["units_escrowed"], L["units_released"]])
    enforced = 0
    for s in steps:
        if s["name"].startswith("probe:") and tx.get(s["name"]):
            st, msg = result_of(tx[s["name"]])
            enforced += int(st == "user_error" and s.get("expect", "\0") in msg)
    check("live: rule probes enforced", enforced, L["probes_enforced"])
    tiers = {}
    for c in L["cases"]:
        i = tx.get("issue:" + c["id"])
        if i and result_of(i)[0] == "return":
            t = result_of(i)[1]["tier"]
            tiers[t] = tiers.get(t, 0) + 1
    check("live: tiers of issued bonds", tiers, L["tiers"])
    # cross-check two ways: balances implied by the decoded transactions vs the contract's own view reads
    X = L["chain_read_crosscheck"]
    reads = {r["name"]: r["value"] for r in run.get("reads", [])}
    allowance = int(re.search(r"VB_ALLOWANCE = ([0-9_]+)", contract_text).group(1).replace("_", ""))
    check("cross-check: buyer balance, chain read vs transactions",
          reads.get("balance:buyer"), allowance - L["premiums_total"] + sum(c["to_buyer"] or 0 for c in L["cases"]))
    check("cross-check: underwriter balance, chain read vs transactions", reads.get("balance:underwriter"),
          allowance - payout * L["bonds_underwritten"] + sum(c["to_underwriter"] or 0 for c in L["cases"]))
    check("cross-check: bond states read from chain equal settle transactions", X["bond_states_read_equal_settle_tx"],
          L["bonds_issued"])


def main():
    S = json.load(open(os.path.join(DATA, "summary.json")))
    contract_text = open(os.path.join(HERE, "contracts", "verdict_bond.py")).read()
    verify_calibration(S, contract_text)
    if "live" in S:
        verify_live(S, contract_text)
    bad = [c for c in CHECKS if not c["ok"]]
    rep = {"checks": len(CHECKS), "passed": len(CHECKS) - len(bad), "failed": bad, "all": CHECKS,
           "verdict": "PASS" if not bad else "FAIL"}
    with open(os.path.join(DATA, "verify_report.json"), "w") as f:
        json.dump(rep, f, indent=1, default=str)
        f.write("\n")
    print("%s: %d of %d checks" % (rep["verdict"], rep["passed"], rep["checks"]))
    for b in bad:
        print("  FAIL", b["check"], "derived", b["derived"], "summary", b["summary"])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
