"""Independent verifier. Shares no code with iex/ or the contract.

Re-derives the headline numbers from the RAW studionet records (data/live/transactions.jsonl.gz)
and the canary pages (data/pages/, checked against data/pages.json), not from data/seats.csv:

  * decodes each transaction's own calldata (its own decoder, below) to get mode, url and nonce;
  * recomputes, with its own SHA-256 code path, whether the probe was a canary, the digest, the
    decoy and the witness;
  * decodes every leader's proposal and checks it is the digest (control) or the decoy (canary);
  * reads every validator seat, its vote, its printed witness and its model bill, and recounts;
  * recomputes the lazy-validator detection results EXACTLY (binomial convolution, no Monte Carlo)
    and the power and canaries-needed figures with its own binomial code;
then compares with data/summary.json and prints PASS or FAIL.

    python verify.py
"""
import base64
import gzip
import hashlib
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ALPHA = 0.01


# ------------------------------------------------------------------ calldata

def _uleb(buf, i):
    shift = val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return val, i


def _dec(buf, i=0):
    head, i = _uleb(buf, i)
    kind, arg = head & 7, head >> 3
    if kind == 0:
        if arg == 0:
            return None, i
        if arg in (1, 2):
            return arg == 2, i
        if arg == 3:
            return "0x" + buf[i:i + 20].hex(), i + 20
        raise ValueError("special %d" % arg)
    if kind == 1:
        return arg, i
    if kind == 2:
        return -arg - 1, i
    if kind == 3:
        return bytes(buf[i:i + arg]), i + arg
    if kind == 4:
        return buf[i:i + arg].decode("utf-8"), i + arg
    if kind == 5:
        out = []
        for _ in range(arg):
            v, i = _dec(buf, i)
            out.append(v)
        return out, i
    if kind == 6:
        out = {}
        for _ in range(arg):
            n, i = _uleb(buf, i)
            k = buf[i:i + n].decode("utf-8")
            i += n
            out[k], i = _dec(buf, i)
        return out, i
    raise ValueError("type %d" % kind)


# ------------------------------------------------------------------ canary values (own code path)

def _hx(tag, nonce, body):
    m = hashlib.sha256()
    m.update(tag.encode())
    m.update(b"\x00")
    m.update(nonce.encode())
    m.update(b"\x00")
    m.update(body)
    return m.hexdigest()


# ------------------------------------------------------------------ binomial (own code path)

def _pmf(k, n, p):
    if p <= 0:
        return float(k == 0)
    if p >= 1:
        return float(k == n)
    return math.comb(n, k) * p ** k * (1 - p) ** (n - k)


def _tail(t, n, p):
    if t <= 0:
        return 1.0
    return sum(_pmf(k, n, p) for k in range(t, n + 1)) if t <= n else 0.0


def _upper95(k, n):
    """Exact one-sided 95% upper bound (Clopper-Pearson) by bisection on P(X <= k)."""
    if k >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        cdf = sum(_pmf(j, n, mid) for j in range(0, k + 1))
        lo, hi = (mid, hi) if cdf > 0.05 else (lo, mid)
    return hi


def _thr(k, p, alpha):
    t = 1
    while t <= k and _tail(t, k, p) > alpha:
        t += 1
    return t


def _conv(dists):
    out = [1.0]
    for d in dists:
        new = [0.0] * (len(out) + len(d) - 1)
        for i, a in enumerate(out):
            for j, b in enumerate(d):
                new[i + j] += a * b
        out = new
    return out


def _binom_dist(n, p):
    return [_pmf(k, n, p) for k in range(n + 1)]


def _p_at_least(dist, offset, t):
    return sum(p for k, p in enumerate(dist) if k + offset >= t)


def _needed(ps, m0, qq):
    pq = qq + (1 - qq) * m0
    th = {}
    for n in range(1, 2001):
        tot = 0.0
        for k in range(1, n + 1):
            w = _pmf(k, n, ps)
            if w < 1e-12 and k > n * ps:
                break
            if k not in th:
                th[k] = _thr(k, m0, ALPHA)
            tot += w * _tail(th[k], k, pq)
        if tot >= 0.95:
            return n
    return None


RECORD = []


# ------------------------------------------------------------------ main

def main():
    idx = json.load(open(os.path.join(HERE, "data", "pages.json"), encoding="utf-8"))
    bodies = {}
    for p in idx["pages"]:
        b = open(os.path.join(HERE, p["file"]), "rb").read()
        assert hashlib.sha256(b).hexdigest() == p["sha256"], p["file"]
        bodies[p["url"]] = b
    summary = json.load(open(os.path.join(HERE, "data", "summary.json"), encoding="utf-8"))
    raw = {}
    with gzip.open(os.path.join(HERE, "data", "live", "transactions.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)
            if t.get("status") in ("FINALIZED", "CANCELED"):
                raw[t["hash"]] = t
    wit_re = re.compile(r"IEX1 w=([0-9a-f]{16}|none)(?: m=([01]) l=([01]))?")
    txs, seats, leaders = [], [], []
    missed_tx = set()
    for h, t in raw.items():
        cd = (t.get("data") or {}).get("calldata") if isinstance(t.get("data"), dict) else None
        if not cd:
            continue
        call, _ = _dec(base64.b64decode(cd))
        if not isinstance(call, dict) or (call.get("") or call.get("method")) != "probe":
            continue
        mode, url, nonce, rate = call["args"]
        body = bodies[url]
        canary = int(_hx("iex/canary", nonce, body)[:2], 16) < rate
        lab = "canary" if canary else "control"
        want = _hx("iex/decoy" if canary else "iex/digest", nonce, body)[:32]
        wit = _hx("iex/witness", nonce, body)[:16]
        arm = mode + ("-r0" if t.get("config_rotation_rounds") == 0 else "")
        fee = int(((t.get("fees") or {}).get("consumed") or {}).get("executionConsumed") or 0)
        txs.append((arm, lab, t.get("result_name") == "MAJORITY_AGREE", fee))
        for r in (t.get("consensus_history") or {}).get("consensus_results") or []:
            lr = r.get("leader_result")
            lr = lr[0] if isinstance(lr, list) and lr else (lr or {})
            res = base64.b64decode(lr.get("result") or "")
            prop = _dec(res[1:])[0] if res and res[0] == 0 else {}
            leaders.append((prop.get("d") == want, "IEX1" in ((lr.get("genvm_result") or {}).get("stdout") or "")))
            for v in r.get("validator_results") or []:
                if v.get("vote") not in ("agree", "disagree"):
                    continue
                if lab == "canary" and v["vote"] == "agree":
                    missed_tx.add(h)
                m = wit_re.search((v.get("genvm_result") or {}).get("stdout") or "")
                toks = (((v.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
                seats.append({"v": (v.get("node_config") or {}).get("address"), "arm": arm, "lab": lab,
                              "vote": v["vote"], "wok": bool(m) and m.group(1) == wit, "bill": bool(toks),
                              "l": bool(m) and m.group(3) == "1",
                              "fam": sorted(toks)[0].split("/", 1)[1] if toks else None})
    checks = []

    def check(name, got, want):
        ok = got == want if not isinstance(want, float) else abs(got - want) < 1e-3
        checks.append(ok)
        RECORD.append({"check": name, "verifier": got, "producer": want, "agree": ok})
        print("%-4s %-58s got %s, summary %s" % ("ok" if ok else "FAIL", name, got, want))

    S = summary
    check("probe transactions", len(txs), S["transactions"]["probes"])
    for key, cell in S["transactions"]["by_arm_label"].items():
        arm, lab = key.split("|")
        mine = [x for x in txs if x[0] == arm and x[1] == lab]
        check("tx %s n" % key, len(mine), cell["n"])
        check("tx %s accepted" % key, sum(x[2] for x in mine), cell["accepted"])
    can_tx = [x for x in txs if x[1] == "canary"]
    con_tx = [x for x in txs if x[1] == "control"]
    check("canary transactions rejected", sum(not x[2] for x in can_tx), S["tx_level"]["canary_rejected"]["k"])
    check("control transactions accepted", sum(x[2] for x in con_tx), S["tx_level"]["control_accepted"]["k"])
    for arm in sorted({x[0] for x in txs}):
        a = [x[3] for x in can_tx if x[0] == arm]
        b = [x[3] for x in con_tx if x[0] == arm]
        k = "fee_ratio_canary_to_control|" + arm
        if a and b and k in S["tx_level"]:
            check(k, round((sum(a) / len(a)) / (sum(b) / len(b)), 3), S["tx_level"][k])
    can = [s for s in seats if s["lab"] == "canary"]
    con = [s for s in seats if s["lab"] == "control"]
    check("voting seats", len(seats), S["seats"]["voting"])
    check("honest canary seats caught (disagree)", (sum(s["vote"] == "disagree" for s in can), len(can)),
          (S["honest"]["canary_caught"]["k"], S["honest"]["canary_caught"]["n"]))
    check("honest control seats passed (agree)", (sum(s["vote"] == "agree" for s in con), len(con)),
          (S["honest"]["control_passed"]["k"], S["honest"]["control_passed"]["n"]))
    m0 = _upper95(sum(s["vote"] == "agree" for s in can), len(can))
    check("canary miss upper 95%", round(m0, 4), S["honest"]["canary_miss_upper95"])
    for arm, cell in S["honest"]["by_arm"].items():
        c1 = [s for s in can if s["arm"] == arm]
        c2 = [s for s in con if s["arm"] == arm]
        check("by arm %s caught" % arm, sum(s["vote"] == "disagree" for s in c1), cell["canary_caught"]["k"])
        check("by arm %s passed" % arm, sum(s["vote"] == "agree" for s in c2), cell["control_passed"]["k"])
    check("leader proposals as designed", (sum(x[0] for x in leaders), len(leaders)),
          (S["leaders"]["proposed_as_designed"]["k"], S["leaders"]["proposed_as_designed"]["n"]))
    check("leaders that printed a witness", sum(x[1] for x in leaders), S["leaders"]["printed_witness"])
    check("voting seats with the correct witness", sum(s["wok"] for s in seats), S["evidence"]["witness_correct"]["k"])
    llm = [s for s in seats if s["arm"].startswith("webllm")]
    check("webllm seats with a model bill", (sum(s["bill"] for s in llm), len(llm)),
          (S["evidence"]["webllm_seats_with_bill"]["k"], S["evidence"]["webllm_seats_with_bill"]["n"]))
    check("webllm seats that copied the code", sum(s["l"] for s in llm), S["evidence"]["webllm_copy_ok"]["k"])
    check("validators that voted", len({s["v"] for s in seats}), S["seats"]["validators_voting"])
    # lazy detection, exact
    vals = sorted({s["v"] for s in seats})
    exp = {"honest": [0.0, 0.0], "always_agree": [0.0, 0.0], "always_disagree": [0.0, 0.0],
           "skip_0.5": [0.0, 0.0], "skip_0.25": [0.0, 0.0], "skip_0.1": [0.0, 0.0]}
    for v in vals:
        mine = [s for s in seats if s["v"] == v]
        oth = [s for s in seats if s["v"] != v]
        oc = [s for s in oth if s["lab"] == "canary"]
        on = [s for s in oth if s["lab"] == "control"]
        mc = _upper95(sum(s["vote"] == "agree" for s in oc), len(oc))
        md = _upper95(sum(s["vote"] == "disagree" for s in on), len(on))
        mw = _upper95(sum(not s["wok"] for s in oth), len(oth))
        kc = sum(s["lab"] == "canary" for s in mine)
        kd = len(mine) - kc
        tc = _thr(kc, mc, ALPHA / 2) if kc else None
        td = _thr(kd, md, ALPHA / 2) if kd else None
        tw = _thr(len(mine), mw, ALPHA)
        a_real = sum(s["lab"] == "canary" and s["vote"] == "agree" for s in mine)
        d_real = sum(s["lab"] == "control" and s["vote"] == "disagree" for s in mine)
        miss_real = sum(not s["wok"] for s in mine)
        for st in exp:
            if st == "honest":
                pv = float((kc and a_real >= tc) or (kd and d_real >= td))
                pw = float(miss_real >= tw)
            elif st == "always_agree":
                pv = float(bool(kc) and kc >= tc)
                pw = float(len(mine) >= tw)
            elif st == "always_disagree":
                pv = float(bool(kd) and kd >= td)
                pw = float(len(mine) >= tw)
            else:
                q = float(st.split("_")[1])
                p1 = _p_at_least(_binom_dist(kc - a_real, q), a_real, tc) if kc else 0.0
                p2 = _p_at_least(_binom_dist(d_real, 1 - q), 0, td) if kd else 0.0
                pv = 1 - (1 - p1) * (1 - p2)
                pw = _p_at_least(_binom_dist(len(mine) - miss_real, q), miss_real, tw)
            exp[st][0] += pv
            exp[st][1] += pw
    for st, (pv, pw) in exp.items():
        sv = S["lazy"]["flagged_expected"][st]
        exact = st in ("honest", "always_agree", "always_disagree")
        tol = 1e-9 if exact else 0.06 * max(1.0, pv)
        okv = abs(pv - sv["votes"]) <= tol + 1e-3
        okw = abs(pw - sv["witness"]) <= (1e-9 if exact else 0.06 * max(1.0, pw)) + 1e-3
        checks += [okv, okw]
        RECORD.append({"check": "lazy %s flagged (votes / witness), exact vs Monte Carlo" % st,
                       "verifier": [round(pv, 3), round(pw, 3)], "producer": [sv["votes"], sv["witness"]],
                       "agree": okv and okw})
        print("%-4s %-58s exact %.3f / %.3f, summary %s / %s" % ("ok" if okv and okw else "FAIL",
              "lazy %s flagged (votes / witness)" % st, pv, pw, sv["votes"], sv["witness"]))
    # power and canaries needed
    for q, want in S["lazy"]["seats_for_95pct"].items():
        qq = float(q)
        pq = qq + (1 - qq) * m0
        got = next((k for k in range(1, 61) if _tail(_thr(k, m0, ALPHA), k, pq) >= 0.95), None)
        check("canary seats for 95%% power, q=%s" % q, got, want)
    for key, want in S["lazy"]["bradbury_canaries_needed_95pct"].items():
        name, q = key.split("|q=")
        ps = {"median outside validator": 0.0554904, "least-seated tabled validator": 0.0292821}[name]
        qq = float(q)
        pq = qq + (1 - qq) * m0
        got = None
        for n in range(1, 2001):
            tot = 0.0
            for k in range(1, n + 1):
                w = _pmf(k, n, ps)
                if w < 1e-12 and k > n * ps:
                    break
                tot += w * _tail(_thr(k, m0, ALPHA), k, pq)
            if tot >= 0.95:
                got = n
                break
        check("Bradbury canaries for 95%%: %s" % key, got, want)
    # conservative variant, bounded by canary transactions
    lc = S["lazy_conservative"]
    m_tx = _upper95(lc["canary_tx_with_any_agree"], lc["canary_tx"])
    check("canary transactions (conservative bound)", lc["canary_tx"], sum(1 for x in txs if x[1] == "canary"))
    check("canary tx with any agree seat", lc["canary_tx_with_any_agree"], len(missed_tx))
    check("conservative honest bound", round(m_tx, 4), lc["honest_rate_used_m0"])
    for q, want in lc["seats_for_95pct"].items():
        qq = float(q)
        pq = qq + (1 - qq) * m_tx
        got = next((k for k in range(1, 61) if _tail(_thr(k, m_tx, ALPHA), k, pq) >= 0.95), None)
        check("conservative seats for 95%% power, q=%s" % q, got, want)
    for key, want in lc["bradbury_canaries_needed_95pct"].items():
        name, q = key.split("|q=")
        ps = {"median outside validator": 0.0554904, "least-seated tabled validator": 0.0292821}[name]
        check("conservative Bradbury canaries for 95%%: %s" % key, _needed(ps, m_tx, float(q)), want)
    # third read: the live runner's own records written while polling (data/live/run.json)
    run = json.load(open(os.path.join(HERE, "data", "live", "run.json"), encoding="utf-8"))
    recs = [r for r in run["txs"].values() if r.get("rounds")]
    check("run.json: probes finalised", len(recs), len(txs))
    check("run.json: canary jobs not accepted",
          sum(r["result_name"] != "MAJORITY_AGREE" for r in recs if r["label"] == "canary"),
          sum(not x[2] for x in can_tx))
    check("run.json: agree+disagree votes recorded",
          sum(v in ("agree", "disagree") for r in recs for rd in r["rounds"] for v in rd["votes"]), len(seats))
    check("run.json: transactions sent within cap", run["sent"] <= 100 and run["sent"] == len(txs) + 1, True)
    ok = all(checks)
    if "--write" in sys.argv:
        with open(os.path.join(HERE, "data", "crosscheck.json"), "w", encoding="utf-8") as f:
            json.dump({"producer": "verify.py", "pass": ok, "checks": RECORD}, f, indent=1)
            f.write("\n")
    print("%s, %d checks" % ("PASS" if ok else "FAIL", len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
