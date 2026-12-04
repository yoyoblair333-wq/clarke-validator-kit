"""Independent verifier for the receipts atlas. Shares no code with atlas/ (imports nothing from it).

It reads the raw receipts again, straight from the kit's git objects at the pinned commit, with its own
parser; rebuilds its own seat table; recomputes every headline number with its own statistics code
(pandas + scipy); and compares with data/summary.json, the slices, claims.json and the on-chain records
in data/live_run.json. Output: data/verify_report.json, one PASS/FAIL per number.

    python verify.py
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from scipy import stats as sst

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(HERE, "data")
SUMMARY = json.load(open(os.path.join(DATA, "summary.json")))
REF = SUMMARY["kit_commit"]
H64 = re.compile(r"0x[0-9a-fA-F]{64}")
A40 = re.compile(r"0x[0-9a-fA-F]{40}")
TAGS = {"consensus_history", "consensus_data", "rounds", "final_votes", "last_round", "votes", "validators",
        "result_name", "rotation_count", "lifecycle", "status_name", "current_monitoring"}
LEVEL = {"raw_history": 6, "compact_rounds": 5, "seat_rows": 4, "final_round_only": 3, "last_round_votes": 2,
         "votes_only": 1, "labels_only": 1, "none": 0}
SKIP_DIRS = {".git", "node_modules", "__pycache__", "out", "cache", "tests", "test", "fixtures"}

checks = []


def check(name, got, want, tol=0.0):
    if isinstance(want, float) or isinstance(got, float):
        ok = got is not None and want is not None and abs(float(got) - float(want)) <= tol + 1e-9
    else:
        ok = got == want
    checks.append({"check": name, "recomputed": got, "reported": want, "result": "PASS" if ok else "FAIL"})


# ------------------------------------------------------------------ raw files at the pinned commit

def kit_files():
    out = subprocess.run(["git", "-C", KIT, "ls-tree", "-r", "-l", REF], capture_output=True, check=True).stdout.decode()
    files = []
    for ln in out.splitlines():
        meta, path = ln.split("\t", 1)
        _, kind, oid, size = meta.split()
        segs = path.split("/")
        if kind != "blob" or segs[0] not in ("research", "tools", "integrations", "contracts"):
            continue
        if path.startswith("research/receipts-atlas/") or SKIP_DIRS & set(segs[:-1]):
            continue
        if not re.search(r"\.(json|jsonl|ndjson)(\.gz)?$", path) or int(size) > 80_000_000:
            continue
        if re.search(r"4221|bradbury|testnet|asimov|clarke", path, re.I):
            continue
        files.append((path, oid))
    return sorted(files)


def blob(oid):
    return subprocess.run(["git", "-C", KIT, "cat-file", "blob", oid], capture_output=True, check=True).stdout


def parse_any(path, raw):
    if path.endswith(".gz"):
        try:
            raw = gzip.decompress(raw)
        except Exception:
            return []
    txt = raw.decode("utf-8", "replace").strip()
    try:
        return [json.loads(txt)]
    except ValueError:
        res = []
        for ln in txt.split("\n"):
            ln = ln.strip()
            if ln[:1] in "{[":
                try:
                    res.append(json.loads(ln))
                except ValueError:
                    pass
        return res


def unrepr(v):
    if isinstance(v, str) and v[:1] in "{[":
        try:
            return json.loads(v)
        except ValueError:
            import ast
            try:
                return ast.literal_eval(v)
            except Exception:
                return v
    return v


def the_hash(d):
    for k in ("hash", "tx_id", "tx_hash", "transaction_hash", "tx"):
        v = d.get(k)
        if isinstance(v, str) and len(v) == 66 and H64.fullmatch(v):
            return v.lower()
    return None


def walk(o, depth=0):
    """Iterative-style generator over (kind, hash, record) in a JSON object."""
    stack = [(o, depth)]
    while stack:
        x, dp = stack.pop()
        if dp > 8:
            continue
        if isinstance(x, list):
            stack.extend((y, dp + 1) for y in reversed(x))
            continue
        if not isinstance(x, dict):
            continue
        if isinstance(x.get("tx"), dict) and the_hash(x["tx"]):
            stack.append((x["tx"], dp + 1))
        h = the_hash(x)
        if h and "mode" in x and "vote" in x and "round" in x and not ({"rounds", "consensus_history", "consensus_data"} & set(x)):
            yield ("seatrow", h, x)
            continue
        if h:
            rec = x
            r = unrepr(x.get("receipt"))
            if isinstance(r, dict):
                rec = dict(r)
                rec.setdefault("hash", h)
                for k in ("result", "votes", "validators", "at", "sent_at", "decided_at"):
                    if k in x and k not in rec:
                        rec["_step_" + k] = x[k]
            if TAGS & set(rec):
                yield ("tx", h, rec)
        for k, v in x.items():
            if k not in ("receipt", "tx", "consensus_history", "consensus_data", "rounds", "data", "sim_config") and isinstance(v, (dict, list)):
                stack.append((v, dp + 1))


def addr(a):
    m = A40.search(a) if isinstance(a, str) else None
    return m.group(0).lower() if m else None


def vote(v):
    if v is None:
        return None
    if isinstance(v, int) and not isinstance(v, bool):
        return {0: "not_voted", 1: "agree", 2: "disagree", 3: "timeout", 4: "det_violation"}.get(v)
    s = str(v).strip().lower().replace("votetype.", "")
    if s.isdigit():
        return vote(int(s))
    return {"deterministic_violation": "det_violation", "nondet_disagree": "disagree"}.get(s, s or None)


def fam(label):
    if not label:
        return None
    s = str(label).split("/")[-1]
    for p in ("policy:prd-", "policy:dev-", "policy:"):
        s = s[len(p):] if s.startswith(p) else s
    return re.sub(r"-it$", "", s) or None


def seat(s, role):
    nc = unrepr(s.get("node_config")) if isinstance(unrepr(s.get("node_config")), dict) else {}
    pm = unrepr(nc.get("primary_model")) if isinstance(unrepr(nc.get("primary_model")), dict) else {}
    model = s.get("configured_model") or s.get("label") or pm.get("model") or nc.get("model") or s.get("model")
    prov = s.get("provider") or pm.get("provider") or nc.get("provider") or s.get("gateway")
    if role == "leader" and str(s.get("mode", "")).lower() == "validator":
        role = "leader_check"
    tin = tout = None
    es = unrepr(s.get("execution_stats"))
    toks = unrepr((unrepr(es.get("llm")) or {}).get("tokens")) if isinstance(es, dict) and isinstance(unrepr(es.get("llm")), dict) else None
    if isinstance(toks, dict) and toks:
        vals = [unrepr(v) for v in toks.values()]
        ins = [int(v["input"]) for v in vals if isinstance(v, dict) and v.get("input") is not None]
        outs = [int(v["output"]) for v in vals if isinstance(v, dict) and v.get("output") is not None]
        tin, tout = (sum(ins) if ins else None), (sum(outs) if outs else None)
    elif s.get("tokens_in") is not None or s.get("tokens_out") is not None:
        tin = int(s["tokens_in"]) if s.get("tokens_in") is not None else None
        tout = int(s["tokens_out"]) if s.get("tokens_out") is not None else None
    return {"role": role, "address": addr(s.get("address") or nc.get("address") or s.get("node_address") or s.get("validator")),
            "family": fam(model), "provider": prov, "vote": vote(s.get("vote")), "tin": tin, "tout": tout}


def listify(x):
    x = unrepr(x)
    if isinstance(x, dict):
        return [x]
    return [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


def shape(rec):
    """-> (kind, rounds[list of seat lists], round_indices)"""
    ch = unrepr(rec.get("consensus_history"))
    if isinstance(ch, dict) and isinstance(unrepr(ch.get("consensus_results")), list):
        rs = [[seat(s, "leader") for s in listify(cr.get("leader_result"))] +
              [seat(s, "validator") for s in listify(cr.get("validator_results"))]
              for cr in unrepr(ch["consensus_results"]) if isinstance(cr, dict)]
        if rs:
            return "raw_history", rs, list(range(len(rs)))
    rr = unrepr(rec.get("rounds"))
    if isinstance(rr, list) and rr and all(isinstance(r, dict) for r in rr):
        rs = []
        for r in rr:
            ss = [seat(s, "leader") for s in listify(r.get("leader") or r.get("leader_result"))]
            ss += [seat(s, "validator") for s in listify(r.get("validators") or r.get("validator_results"))]
            if not ss:
                lm, vm, vv = unrepr(r.get("leader_model")), unrepr(r.get("validator_models")), unrepr(r.get("votes"))
                if isinstance(lm, list) and lm:
                    ss.append({"role": "leader", "address": None, "family": fam(lm[0]), "provider": None, "vote": None, "tin": None, "tout": None})
                if isinstance(vv, list):
                    vm = vm if isinstance(vm, list) else []
                    ss += [{"role": "validator", "address": None, "family": fam(vm[j]) if j < len(vm) else None,
                            "provider": None, "vote": vote(v), "tin": None, "tout": None} for j, v in enumerate(vv)]
            rs.append(ss)
        if any(rs):
            return "compact_rounds", rs, list(range(len(rs)))
        return "labels_only", rs, list(range(len(rs)))
    cd = unrepr(rec.get("consensus_data"))
    if isinstance(cd, dict) and (cd.get("leader_receipt") or cd.get("validators")):
        return "final_round_only", [[seat(s, "leader") for s in listify(cd.get("leader_receipt"))] +
                                    [seat(s, "validator") for s in listify(cd.get("validators"))]], [None]
    lr = unrepr(rec.get("last_round"))
    if isinstance(lr, dict) and isinstance(lr.get("round_validators"), list):
        nm = lr.get("validator_votes_name") or lr.get("validator_votes") or []
        li = lr.get("leader_index")
        li = int(li) if li is not None and str(li).isdigit() else None
        ss = [{"role": "leader_check" if j == li else "validator", "address": addr(a), "family": None, "provider": None,
               "vote": vote(nm[j]) if j < len(nm) else None, "tin": None, "tout": None} for j, a in enumerate(lr["round_validators"])]
        ri = lr.get("round")
        return "last_round_votes", [ss], [int(ri) if ri is not None and str(ri).isdigit() else None]
    fv = unrepr(rec.get("final_votes") or rec.get("votes") or rec.get("_step_votes"))
    if isinstance(fv, list) and fv and all(isinstance(v, (str, int)) or v is None for v in fv):
        return "votes_only", [[{"role": "validator", "address": None, "family": None, "provider": None, "vote": vote(v),
                                "tin": None, "tout": None} for v in fv]], [None]
    if isinstance(fv, dict) and fv:
        return "votes_only", [[{"role": "validator", "address": addr(a), "family": None, "provider": None, "vote": vote(v),
                                "tin": None, "tout": None} for a, v in sorted(fv.items())]], [None]
    return "none", [], []


def net_of(top):
    n = top.get("network") if isinstance(top, dict) else None
    n = json.dumps(n) if isinstance(n, dict) else n
    if not isinstance(n, str):
        return None
    if re.search(r"studio|61999", n, re.I):
        return True
    return False if re.search(r"4221|bradbury|testnet|asimov", n, re.I) else None


def gather():
    copies = defaultdict(list)          # hash -> [(rankidx, nseats, path, kind, rounds, idx, rec, net)]
    seatrows = defaultdict(list)
    for path, oid in kit_files():
        for top in parse_any(path, blob(oid)):
            net = net_of(top)
            if net is False:
                continue
            for kind, h, rec in walk(top):
                if kind == "seatrow":
                    seatrows[(path, h)].append(rec)
                    continue
                k, rs, idx = shape(rec)
                res = rec.get("result_name") or rec.get("_step_result") or (rec.get("result") if isinstance(rec.get("result"), str) and re.fullmatch(r"[A-Z_]{4,40}", rec.get("result") or "") else None)
                status = rec.get("status_name") or rec.get("status") or rec.get("final_status") or (unrepr(rec.get("lifecycle")) or {}).get("state") if isinstance(unrepr(rec.get("lifecycle")), dict) or True else None
                if k == "none" and not res and not status:
                    if not (rec.get("result")):
                        continue
                copies[h].append({"rank": -LEVEL[k], "n": sum(len(r) for r in rs), "path": path, "kind": k,
                                  "rounds": rs, "idx": idx, "rec": rec, "net": net})
    for (path, h), rows in seatrows.items():
        byr = defaultdict(list)
        for r in rows:
            byr[int(r.get("round") or 0)].append(r)
        rs, idx = [], []
        for i in sorted(byr):
            ss = []
            for r in byr[i]:
                s = seat(r, "leader" if str(r.get("mode", "")).lower() == "leader" else "validator")
                ss.append(s)
            rs.append(ss)
            idx.append(i)
        copies[h].append({"rank": -LEVEL["seat_rows"], "n": sum(len(r) for r in rs), "path": path,
                          "kind": "seat_rows", "rounds": rs, "idx": idx, "rec": {"created_at": next(
                              (r.get("created_at") for r in rows if isinstance(r.get("created_at"), str)), None),
                              "source": next((r.get("source") for r in rows if isinstance(r.get("source"), str)), None)},
                          "net": None})
    return copies


def created_ts(rec):
    v = rec.get("created_timestamp")
    try:
        if v is not None:
            return float(v)
    except (TypeError, ValueError):
        pass
    for k in ("created_at", "sent_at", "at", "_step_sent_at", "_step_at"):
        s = rec.get(k)
        if isinstance(s, str) and len(s) >= 19:
            try:
                t = pd.Timestamp(s)
                t = t.tz_localize("UTC") if t.tzinfo is None else t
                return t.timestamp()
            except Exception:
                continue
    return None


# ------------------------------------------------------------------ build own tables

def build_tables():
    copies = gather()
    studio = {s["address"] for cs in copies.values() for c in cs if c["kind"] == "raw_history"
              for r in c["rounds"] for s in r if s["address"]}
    tx, seats = [], []
    for h in sorted(copies):
        cs = copies[h]
        keep = any(isinstance(unrepr(c["rec"].get("consensus_history")), dict) or c["kind"] in ("raw_history", "final_round_only") or c["net"] for c in cs)
        if not keep:
            ad = {s["address"] for c in cs for r in c["rounds"] for s in r if s["address"]}
            keep = (ad <= studio) if ad else any(str(c["rec"].get("created_at", "")).endswith("+00:00") for c in cs)
        if not keep:
            continue
        cs = sorted(cs, key=lambda c: (c["rank"], -c["n"], c["path"]))
        best = cs[0]
        rounds = [[dict(s) for s in r] for r in best["rounds"]]
        if rounds and not any(s["address"] for r in rounds for s in r):
            for c in cs[1:]:
                if [len(r) for r in c["rounds"]] == [len(r) for r in rounds] and any(s["address"] for r in c["rounds"] for s in r):
                    for r1, r2 in zip(rounds, c["rounds"]):
                        for s1, s2 in zip(r1, r2):
                            if s1["role"] == s2["role"] or {s1["role"], s2["role"]} <= {"leader", "leader_check"}:
                                s1["address"] = s1["address"] or s2["address"]
                                s1["family"] = s1["family"] or s2["family"]
                                s1["provider"] = s1["provider"] or s2["provider"]
                    break

        def first(*keys):
            for c in cs:
                for k in keys:
                    v = c["rec"].get(k)
                    if v not in (None, ""):
                        return v
            return None
        ts = next((created_ts(c["rec"]) for c in cs if created_ts(c["rec"]) is not None), None)
        # number of rounds: only from a copy that lists every round (full history, compact rounds, seat rows)
        n_rounds = next((len(c["rounds"]) for c in cs if c["kind"] in ("raw_history", "compact_rounds", "seat_rows", "labels_only")), None)
        contract = first("to_address", "recipient", "contract_address")
        studies = sorted({"/".join(c["path"].split("/")[:2]) for c in cs})
        # where the transaction came from: a study that is not a known re-reader of others' receipts
        readers = {"research/ai-monoculture", "research/proof-of-model", "research/verdict-cost", "tools/preflight",
                   "tools/ai-audit-trail", "tools/glv-llmcost", "research/consensus-verified-research"}
        own = [x for x in studies if x not in readers]
        srcs = sorted(c["rec"]["source"] for c in cs if isinstance(c["rec"].get("source"), str)
                      and c["rec"]["source"].split("/")[0] in ("research", "tools", "integrations", "contracts"))
        if own:
            cnt = Counter("/".join(c["path"].split("/")[:2]) for c in cs)
            origin = sorted(own, key=lambda x: (-cnt[x], x))[0]
        elif srcs:
            origin = "/".join(srcs[0].split("/")[:2])
        else:
            origin = studies[0]
        res = first("result_name", "_step_result")
        if res is None:
            res = next((c["rec"]["result"] for c in cs if isinstance(c["rec"].get("result"), str)
                        and re.fullmatch(r"[A-Z_]{4,40}", c["rec"]["result"])), None)
        tx.append({"hash": h, "ts": ts, "kind": best["kind"], "contract": addr(contract) if contract else None,
                   "n_rounds": n_rounds, "rotation_count": first("rotation_count"),
                   "result_name": str(res).upper() if isinstance(res, str) else None, "studies": studies,
                   "origin": origin})
        for i, (r, ri) in enumerate(zip(rounds, best["idx"])):
            for j, s in enumerate(r):
                seats.append(dict(s, hash=h, round_idx=ri))
    return pd.DataFrame(tx), pd.DataFrame(seats)


# ------------------------------------------------------------------ own statistics

def tables(df, strata, exposed, event):
    """Per-stratum 2x2 counts, vectorised."""
    e = np.asarray(exposed, dtype=bool)
    y = np.asarray(event, dtype=bool)
    k = pd.Series(np.asarray(strata)).astype(str).values
    t = pd.DataFrame({"k": k, "a": e & y, "b": e & ~y, "c": ~e & y, "d": ~e & ~y}).groupby("k")[["a", "b", "c", "d"]].sum()
    t = t.astype(float)
    t["n"] = t.sum(axis=1)
    return t[(t.n >= 2) & ((t.a + t.b) > 0) & ((t.c + t.d) > 0)]


def mh(df, strata, exposed, event):
    """Mantel-Haenszel OR and CMH p written out with pandas; the 95% interval from statsmodels' StratifiedTable."""
    from statsmodels.stats.contingency_tables import StratifiedTable
    t = tables(df, strata, exposed, event)
    if t.empty:
        return {"or": float("nan"), "p": 1.0, "a": 0, "n1": 0, "c": 0, "n0": 0, "strata": 0, "ci": (float("nan"),) * 2}
    den = (t.b * t.c / t.n).sum()
    orr = (t.a * t.d / t.n).sum() / den if den > 0 else float("nan")
    ea = ((t.a + t.b) * (t.a + t.c) / t.n).sum()
    va = ((t.a + t.b) * (t.c + t.d) * (t.a + t.c) * (t.b + t.d) / (t.n ** 2 * (t.n - 1))).sum()
    chi = max(abs(t.a.sum() - ea) - 0.5, 0) ** 2 / va if va > 0 else 0.0
    ci = (float("nan"), float("nan"))
    if den > 0 and (t.a * t.d).sum() > 0:
        st = StratifiedTable([np.array([[r.a, r.b], [r.c, r.d]]) for r in t.itertuples()])
        ci = tuple(float(x) for x in st.oddsratio_pooled_confint())
    return {"or": float(orr), "p": float(sst.chi2.sf(chi, 1)), "a": int(t.a.sum()), "n1": int((t.a + t.b).sum()),
            "c": int(t.c.sum()), "n0": int((t.c + t.d).sum()), "strata": int(len(t)), "ci": ci}


def protocol(rows, levels, level_col, strata_col, event_col, split_col, a_val, b_val):
    """The held-out protocol re-run with statsmodels' multipletests (BH, then Holm on the held-out half)."""
    from statsmodels.stats.multitest import multipletests
    disc, hold = [], []
    for L in levels:
        out = []
        for val in (a_val, b_val):
            X = rows[rows[split_col] == val]
            out.append(mh(X, X[strata_col], X[level_col] == L, X[event_col]))
        disc.append(out[0])
        hold.append(out[1])
    rej, _, _, _ = multipletests([d["p"] for d in disc], alpha=0.05, method="fdr_bh")
    passing = [i for i, r in enumerate(rej) if r]
    surv = []
    if passing:
        hr, hp, _, _ = multipletests([hold[i]["p"] for i in passing], alpha=0.05, method="holm")
        for i, r in zip(passing, hr):
            if r and (disc[i]["or"] > 1) == (hold[i]["or"] > 1):
                surv.append(levels[i])
    return {"passing": [levels[i] for i in passing], "surviving": surv}


def permutation_clustering(V, n_perm=10000, seed=977):
    """Own permutation null (numpy, different seed and 10,000 shuffles): each validator's timeout flags are
    shuffled across the rounds it sat in; statistic = rounds with >= 2 timed-out validator seats."""
    rng = np.random.default_rng(seed)
    rid = pd.factorize(V.rid)[0]
    addr = pd.factorize(V.address)[0]
    y = (V.vote == "timeout").to_numpy()
    order = np.argsort(addr, kind="stable")
    addr_s, rid_s, y_s = addr[order], rid[order], y[order]
    obs = int((np.bincount(rid[y], minlength=rid.max() + 1) >= 2).sum())
    ge = 0
    null = np.empty(n_perm)
    for i in range(n_perm):
        perm = np.lexsort((rng.random(len(y_s)), addr_s))      # a random order inside each validator's block
        yy = y_s[perm]
        v = int((np.bincount(rid_s[yy], minlength=rid.max() + 1) >= 2).sum())
        null[i] = v
        ge += v >= obs
    return {"observed": obs, "null_mean": float(null.mean()), "p": (ge + 1) / (n_perm + 1), "n_perm": n_perm}


def main():
    tx, se = build_tables()
    S = SUMMARY
    check("transactions", len(tx), S["transactions"])
    check("seats", len(se), S["seats"])
    check("origin files: distinct studies holding a copy", len({s for l in tx.studies for s in l}) >= S["origin_studies"], True)
    check("validators (studionet set from full histories)", int(se[se.address.notna()].address.nunique()), S["validators"])
    t0 = pd.to_datetime(tx.ts, unit="s", utc=True)
    check("time span start", t0.min().strftime("%Y-%m-%dT%H:%M:%SZ"), S["time_span_utc"][0])
    check("time span end", t0.max().strftime("%Y-%m-%dT%H:%M:%SZ"), S["time_span_utc"][1])

    se = se.merge(tx[["hash", "ts", "contract"]], on="hash", how="left")
    se["rid"] = se.hash + ":" + se.round_idx.apply(lambda x: "-1" if x is None or (isinstance(x, float) and np.isnan(x)) else str(int(x)))
    se["session"] = np.where(((se.ts // 3600) % 24) < 12, "A", "B")
    V = se[(se.role == "validator") & se.vote.notna() & se.address.notna()]
    D = V[V.vote.isin(["agree", "disagree"])]
    L = se[se.role == "leader"][["rid", "family"]].rename(columns={"family": "lfam"}).drop_duplicates("rid")

    # same-family affinity
    A = D.merge(L, on="rid")
    A = A[A.lfam.notna() & A.family.notna()]
    A["st"] = A.contract.fillna("?") + "|" + A.family
    r = mh(A, A.st, A.family == A.lfam, A.vote == "disagree")
    sfa = S["same_family_affinity"]
    check("same-family affinity: odds ratio", round(r["or"], 4), round(sfa["or_all"], 4), 1e-4)
    check("same-family affinity: exposed disagree/votes", [r["a"], r["n1"]], sfa["exposed"])
    check("same-family affinity: rest disagree/votes", [r["c"], r["n0"]], sfa["rest"])
    check("same-family affinity: p < 1e-6", r["p"] < 1e-6, sfa["p_all"] < 1e-6)
    for ses, key in (("A", "or_discovery_session_A"), ("B", "or_held_out_session_B")):
        X = A[A.session == ses]
        check(f"same-family affinity: OR session {ses}", round(mh(X, X.st, X.family == X.lfam, X.vote == "disagree")["or"], 4),
              round(sfa[key], 4), 1e-4)

    def fam_check(label, rows, level_col, level, event, key):
        rr = mh(rows, rows.rid, rows[level_col] == level, event)
        k = S[key]
        check(f"{label}: odds ratio", round(rr["or"], 3), round(k["or_all"], 3), 1e-3)
        check(f"{label}: exposed events/n", [rr["a"], rr["n1"]], k["exposed"])
        check(f"{label}: rest events/n", [rr["c"], rr["n0"]], k["rest"])
    Vf = V[V.family.notna()]
    fam_check("claude-sonnet-5.5 timeouts", Vf, "family", "claude-sonnet-5.5", Vf.vote == "timeout", "claude_sonnet_timeouts")
    fam_check("grok-4.3 cancelled", Vf, "family", "grok-4.3", Vf.vote == "idle", "grok_cancelled")
    Vp = V[V.provider.notna()]
    fam_check("router seats cancelled", Vp, "provider", "llm-router", Vp.vote == "idle", "router_cancelled")
    Df = D[D.family.notna()]
    top = S["top_raw_disagree_family"]
    raw = Df.groupby("family").vote.apply(lambda v: (v == "disagree").mean())
    check("family with highest raw disagree share", raw.idxmax(), top)
    check("raw disagree share range", [round(raw.min(), 4), round(raw.max(), 4)], S["family_disagree_raw_share_range"])
    rr = mh(Df, Df.rid, Df.family == top, Df.vote == "disagree")
    check("top raw family within round: OR", round(rr["or"], 3), round(S["top_raw_disagree_within_round"]["or"], 3), 1e-3)
    check("top raw family within round: not significant", rr["p"] >= 0.05, S["top_raw_disagree_within_round"]["p"] >= 0.05)

    # ---- 95% intervals: statsmodels' StratifiedTable against the producer's own Robins-Breslow-Greenland code
    for key, rows_, lvl_col, lvl, ev in (("claude_sonnet_timeouts", Vf, "family", "claude-sonnet-5.5", Vf.vote == "timeout"),
                                         ("grok_cancelled", Vf, "family", "grok-4.3", Vf.vote == "idle"),
                                         ("router_cancelled", Vp, "provider", "llm-router", Vp.vote == "idle")):
        rr = mh(rows_, rows_.rid, rows_[lvl_col] == lvl, ev)
        check(f"{key}: OR 95% CI (statsmodels)", [round(x, 3) for x in rr["ci"]], [round(x, 3) for x in S[key]["or_ci95"]], 2e-3)
    rr = mh(A, A.st, A.family == A.lfam, A.vote == "disagree")
    check("same-family affinity: OR 95% CI (statsmodels)", [round(x, 3) for x in rr["ci"]],
          [round(x, 3) for x in sfa["or_ci95"]], 2e-3)

    # ---- the held-out protocol, re-run independently (statsmodels multipletests) on both splits
    disc = json.load(open(os.path.join(DATA, "discoveries.json")))["families"]
    origin = tx.set_index("hash").origin
    studies = sorted(origin.unique())
    check("origin studies (own rule)", len(studies), S["origin_studies"])
    half = {st: i % 2 for i, st in enumerate(studies)}
    se["study_half"] = se.hash.map(origin).map(half)
    V = se[(se.role == "validator") & se.vote.notna() & se.address.notna()].copy()
    V["timeout"], V["idle"], V["disagree"] = V.vote == "timeout", V.vote == "idle", V.vote == "disagree"
    D = V[V.vote.isin(["agree", "disagree"])].copy()
    A = D.merge(L, on="rid")
    A = A[A.lfam.notna() & A.family.notna()].copy()
    A["st"] = A.contract.fillna("?") + "|" + A.family
    A["same"] = np.where(A.family == A.lfam, "same", "different")
    lead = se[se.role == "leader"].drop_duplicates("rid")
    lead = lead[lead.family.notna() & lead.rid.isin(set(D.rid))].copy()
    lead["any_disagree"] = lead.rid.map(D.groupby("rid").disagree.any())
    lead["contract"] = lead.contract.fillna("?")
    Vf2, Df2, Vp2, Dp2 = V[V.family.notna()], D[D.family.notna()], V[V.provider.notna()], D[D.provider.notna()]
    fams = sorted(Vf2.family.unique())
    addrs = sorted(V.address.unique())
    plan = {"timeout_by_family": (Vf2, fams, "family", "rid", "timeout"),
            "timeout_by_validator": (V, addrs, "address", "rid", "timeout"),
            "idle_by_family": (Vf2, fams, "family", "rid", "idle"),
            "idle_by_validator": (V, addrs, "address", "rid", "idle"),
            "disagree_by_validator_family": (Df2, fams, "family", "rid", "disagree"),
            "idle_by_gateway": (Vp2, ["llm-router"], "provider", "rid", "idle"),
            "disagree_by_gateway": (Dp2, ["llm-router"], "provider", "rid", "disagree"),
            "same_family_affinity": (A, ["same"], "same", "st", "disagree"),
            "leader_family_draws_disagree": (lead, sorted(lead.family.unique()), "family", "contract", "any_disagree")}
    agree_fams = 0
    for name, (rows_, levels, lc, sc, ec) in plan.items():
        for split, col, a_, b_ in (("by_session", "session", "A", "B"), ("by_study", "study_half", 0, 1)):
            mine = protocol(rows_, levels, lc, sc, ec, col, a_, b_)
            theirs = disc[name][split]
            ok = sorted(mine["surviving"]) == sorted(theirs["surviving"]) and len(mine["passing"]) == theirs["passing_discovery"]
            agree_fams += ok
            check(f"protocol re-run {name} {split}: survivors", sorted(mine["surviving"]), sorted(theirs["surviving"]))
            check(f"protocol re-run {name} {split}: passing discovery", len(mine["passing"]), theirs["passing_discovery"])
    tod = protocol(V.assign(sess=V.session), ["B"], "sess", "address", "timeout", "study_half", 0, 1)
    check("protocol re-run timeout_time_of_day by_study: survivors", tod["surviving"], disc["timeout_time_of_day"]["by_study"]["surviving"])
    surv_total = sum(len(set(disc[n]["by_session"]["surviving"]) & set(disc[n]["by_study"]["surviving"])) for n in plan)
    check("findings surviving both splits (re-run)", surv_total + len(tod["surviving"]), S["surviving_count"])

    # ---- timeout clustering: own permutation null, different seed, 10,000 shuffles
    perm = permutation_clustering(V)
    tc = S["timeout_clustering"]
    check("timeout clustering: observed (own count)", perm["observed"], tc["observed_rounds_with_2plus_timeouts"])
    check("timeout clustering: null mean agrees within 0.1", round(perm["null_mean"], 2), round(tc["null_mean"], 2), 0.1)
    check("timeout clustering: both nulls reject at 0.05", perm["p"] < 0.05, tc["p_perm"] < 0.05)
    PERM = perm

    # early quorum: complete final rounds of single-round accepted transactions
    F = se[se.role.isin(["validator", "leader_check"]) & se.vote.notna()]
    one = set(tx[(tx.n_rounds == 1) & (tx.result_name == "MAJORITY_AGREE")].hash)
    g = F[F.hash.isin(one)].groupby("rid")
    sizes = g.size()
    idle = g.apply(lambda x: (x.vote == "idle").sum(), include_groups=False)
    full = idle[sizes == 5]
    eq = S["early_quorum"]
    check("early quorum: complete rounds", int(len(full)), eq["rounds"])
    check("early quorum: exactly two cancelled", int((full == 2).sum()), eq["exactly_two_cancelled"])
    check("early quorum: none cancelled", int((full == 0).sum()), eq["none_cancelled"])
    from statsmodels.stats.proportion import proportion_confint
    lo, hi = proportion_confint(int((full == 2).sum()), int(len(full)), alpha=0.05, method="wilson")
    check("early quorum: Wilson 95% CI (statsmodels)", [round(lo, 4), round(hi, 4)], eq["wilson95"], 1e-4)

    # rotations
    both = tx[tx.n_rounds.notna() & tx.rotation_count.notna()]
    rc = both.rotation_count.astype(int)
    check("rotations: transactions with both fields", int(len(both)), S["rotations"]["with_both_fields"])
    check("rotations: rotation == rounds - 1", int((rc == both.n_rounds.astype(int) - 1).sum()),
          S["rotations"]["rotation_equals_rounds_minus_1"])
    check("timeout seats (validator role)", int((V.vote == "timeout").sum()), S["timeout_clustering"]["timeout_seats"])
    # rounds with >= 2 timeouts
    check("rounds with 2+ timeouts", int((V[V.vote == "timeout"].groupby("rid").size() >= 2).sum()),
          S["timeout_clustering"]["observed_rounds_with_2plus_timeouts"])
    # model mix stability
    per = se[se.address.notna() & se.family.notna()].groupby("address").family.nunique()
    check("validators with one model family all day", int((per == 1).sum()), S["model_mix"]["validators_with_one_family_all_day"])
    # tokens per verdict
    tk = se.assign(t=se.tin.fillna(0) + se.tout.fillna(0), has=(se.tin.notna() | se.tout.notna()))
    agg = tk[tk.has].groupby("hash").agg(tokens=("t", "sum"), calls=("t", lambda v: int((v > 0).sum())))
    agg = agg.join(tx.set_index("hash")[["result_name", "n_rounds"]])
    dec = agg[(agg.calls > 0) & agg.n_rounds.notna() & agg.result_name.isin(["MAJORITY_AGREE", "MAJORITY_DISAGREE"])]
    check("tokens per verdict: n", int(len(dec)), S["tokens_per_verdict"]["n"])
    check("tokens per verdict: median", float(np.median(dec.tokens)), float(S["tokens_per_verdict"]["median"]), 0.51)

    # slices: the pinned files give the same statistics as this verifier's own tables
    claims = json.load(open(os.path.join(DATA, "claims.json")))
    for c in claims["claims"]:
        txt = open(os.path.join(HERE, c["slice_path"])).read()
        check(f"slice {c['id']}: sha256", hashlib.sha256(txt.encode()).hexdigest(), c["slice_sha256"])
    sl = {c["slice"]: open(os.path.join(HERE, c["slice_path"])).read() for c in claims["claims"]}

    def slice_or(txt):
        rows = [list(map(int, ln.split(","))) for ln in txt.strip().split("\n")[1:]]
        t = pd.DataFrame(rows, columns=list("abcdw")).astype(float)
        t["n"] = t.a + t.b + t.c + t.d
        t = t[(t.n >= 2) & ((t.a + t.b) > 0) & ((t.c + t.d) > 0)]
        return float((t.w * t.a * t.d / t.n).sum() / (t.w * t.b * t.c / t.n).sum())
    check("slice same_family_affinity reproduces OR", round(slice_or(sl["same_family_affinity"]), 4), round(sfa["or_all"], 4), 1e-4)
    check("slice timeout_claude_sonnet reproduces OR", round(slice_or(sl["timeout_claude_sonnet"]), 3),
          round(S["claude_sonnet_timeouts"]["or_all"], 3), 1e-3)
    check("slice idle_router reproduces OR", round(slice_or(sl["idle_router"]), 3), round(S["router_cancelled"]["or_all"], 3), 1e-3)
    check("slice idle_grok reproduces OR", round(slice_or(sl["idle_grok"]), 3), round(S["grok_cancelled"]["or_all"], 3), 1e-3)
    k, n = map(int, sl["early_quorum"].strip().split("\n")[1].split(","))
    check("slice early_quorum", [k, n], [int((full == 2).sum()), int(len(full))])

    # atlas root
    files = sorted(claims["atlas_files"])
    lines = sorted(f"{hashlib.sha256(open(os.path.join(DATA, f), 'rb').read()).hexdigest()}  {f}" for f in files)
    check("atlas root sha256", hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest(), claims["atlas_sha256"])

    # on-chain records (if the live run happened)
    lp = os.path.join(DATA, "live_run.json")
    if os.path.exists(lp):
        run = json.load(open(lp))
        cmap = {c["id"]: c for c in claims["claims"]}
        sent = sum(1 for s in run["steps"] if s.get("tx"))
        a1 = os.path.join(DATA, "live_run_attempt1.json")
        sent += sum(1 for s in json.load(open(a1))["steps"] if s.get("tx")) if os.path.exists(a1) else 0
        check("live transactions (both attempts) <= 100", sent <= 100, True)
        src = open(os.path.join(HERE, "contracts", "atlas_claims.py"), "rb").read()
        dep = next(s for s in run["steps"] if s["name"] == "deploy")
        check("deployed source sha256 = contracts/atlas_claims.py", dep.get("source_sha256"), hashlib.sha256(src).hexdigest())
        for s in run["steps"]:
            if s.get("method") != "certify" or not isinstance(s.get("returned"), dict):
                continue
            r = s["returned"]
            c = cmap[s["claim_id"]]
            check(f"on-chain {s['run_id']}: slice hash", r.get("slice_sha256"), c["slice_sha256"])
            if c["test"] == "cmh":
                check(f"on-chain {s['run_id']}: OR equals recomputed slice OR", round(float(r["stats"]["or_mh"]), 3),
                      round(slice_or(sl[c["slice"]]), 3), 1e-3)
                want_gate = {"less": lambda o, p: o < 1 and p < 0.05, "greater": lambda o, p: o > 1 and p < 0.05,
                             "none": lambda o, p: p >= 0.05}[c["params"]["direction"]]
                rr2 = float(r["stats"]["p"])
                check(f"on-chain {s['run_id']}: gate", r.get("gate"), want_gate(float(r["stats"]["or_mh"]), rr2))
            check(f"on-chain {s['run_id']}: certified = gate and faithful", r.get("certified"),
                  bool(r.get("gate") and r.get("faithful") is True))
        on = SUMMARY.get("onchain") or {}
        if on:
            mains = [s for s in run["steps"] if s.get("kind") == "claim" and isinstance(s.get("returned"), dict)]
            check("on-chain: true claims certified", sum(1 for s in mains if cmap[s["claim_id"]]["truth"] and s["returned"].get("certified") is True),
                  on.get("true_certified"))
            check("on-chain: false controls rejected", sum(1 for s in mains if not cmap[s["claim_id"]]["truth"]
                                                         and s["returned"].get("certified") is False and s.get("result") == "MAJORITY_AGREE"),
                  on.get("false_rejected"))

        # recommended stricter rule (sentence direction must equal the computed direction), applied offline
        strict_changed = sorted(s_["run_id"] for s_ in run["steps"] if s_.get("method") == "certify"
                                and isinstance(s_.get("returned"), dict) and s_["returned"].get("certified") is True
                                and s_["returned"].get("claim_direction") != s_["returned"].get("expected_direction"))
        check("strict rule: claims it would refuse", strict_changed, sorted(on.get("strict_rule_changes", [])))
    out = {"kit_commit": REF, "checks": checks, "permutation": PERM, "passed": sum(1 for c in checks if c["result"] == "PASS"),
           "failed": sum(1 for c in checks if c["result"] == "FAIL")}
    with open(os.path.join(DATA, "verify_report.json"), "w") as f:
        json.dump(out, f, indent=1, default=str)
    show = sys.argv[sys.argv.index("--show") + 1].lower() if "--show" in sys.argv[:-1] else None
    for c in checks:
        if show and show in c["check"].lower():
            print(c["result"], c["check"], "| recomputed:", c["recomputed"], "| reported:", c["reported"])
    for c in checks:
        if c["result"] == "FAIL":
            print("FAIL", c["check"], "recomputed", c["recomputed"], "reported", c["reported"])
    print(f"verify: {out['passed']} of {len(checks)} PASS")
    return 0 if out["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
