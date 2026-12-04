"""Round-level tests on logs saved by collector/index.html (data/collected/*.json).

The saved datasets from earlier studies hold seat totals per validator and epoch, leader
totals for one window, and only aggregate appeal counts. The collector's raw logs add, for
every round: the committee (TransactionReceiptProposed), its leader (TransactionActivated /
TransactionLeaderRotated) and every appeal committee (AppealStarted). With them this module
tests, per epoch: leaders unconditionally, non-leader members separately, and appeal
committees against fresh weighted draws from the validators not yet used in that
transaction. If no file is present, `run` returns {"status": "no collected data"}.
"""
from __future__ import annotations

import glob
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import chi2

from .inputs import HERE, MIN_STAKE, EpochData, Registry
from .sampling import draw_committees, inclusion_probs
from .stats import bh, g_stat, holm, mc_p, sum_of_binomials_pmf, two_sided_p

FORMAT = "jury-fairness-collector/1"
COLLECTED_DIR = HERE / "data" / "collected"


# ----------------------------------------------------------------------------------------
# decoding
# ----------------------------------------------------------------------------------------

def _words(data: str) -> list[str]:
    d = data[2:] if data.startswith("0x") else data
    return [d[i:i + 64] for i in range(0, len(d), 64)]


def _addr(word_or_topic: str) -> str:
    w = word_or_topic[2:] if word_or_topic.startswith("0x") else word_or_topic
    return "0x" + w[-40:].lower()


def decode_address_array(data: str, head_index: int) -> list[str]:
    """ABI dynamic address[] whose offset sits in head word `head_index`."""
    w = _words(data)
    off = int(w[head_index], 16) // 32
    n = int(w[off], 16)
    return [_addr(x) for x in w[off + 1: off + 1 + n]]


def decode_uint(data: str, i: int) -> int:
    return int(_words(data)[i], 16)


def load_files(directory: Path = COLLECTED_DIR):
    files = sorted(glob.glob(str(Path(directory) / "*.json")))
    out = []
    for f in files:
        d = json.load(open(f))
        if d.get("format") != FORMAT:
            continue
        out.append((f, d))
    return out


def merge(files):
    """Merge several collector files; duplicate logs (same block, logIndex, contract) dropped."""
    seen = set()
    cons, stak, gaps, metas = [], [], [], []
    for f, d in files:
        metas.append({"file": Path(f).name, **{k: d["meta"][k] for k in
                      ("from_block", "to_block", "complete", "chain_id_reported", "consensus", "staking")}})
        gaps += d.get("gaps", [])
        for kind, src, dst in (("c", d["consensus"], cons), ("s", d["staking"], stak)):
            for row in src:
                key = (kind, row[0], row[1])
                if key not in seen:
                    seen.add(key)
                    dst.append(row)
    cons.sort(key=lambda r: (r[0], r[1]))
    stak.sort(key=lambda r: (r[0], r[1]))
    return cons, stak, gaps, metas


# ----------------------------------------------------------------------------------------
# reconstruction
# ----------------------------------------------------------------------------------------

def epoch_starts(stak) -> list[tuple[int, int]]:
    out = []
    for block, _li, name, _topics, data in stak:
        if name == "EpochAdvance":
            out.append((block, decode_uint(data, 0)))
    return sorted(out)


def epoch_of(block: int, starts) -> int | None:
    e = None
    for b, ep in starts:
        if b <= block:
            e = ep
        else:
            break
    return e


def rounds(cons, starts):
    """Rebuild proposals and appeals in chain order."""
    leader = {}
    used = defaultdict(set)
    nprop = defaultdict(int)
    props, appeals = [], []
    other = defaultdict(int)
    for block, li, name, topics, data in cons:
        if name in ("TransactionActivated", "TransactionLeaderRotated"):
            leader[topics[0]] = _addr(topics[1])
        elif name == "TransactionReceiptProposed":
            tx = topics[0]
            com = decode_address_array(data, 0)
            props.append({"tx": tx, "block": block, "epoch": epoch_of(block, starts), "committee": com,
                          "leader": leader.get(tx), "k": nprop[tx], "fresh": not (used[tx] & set(com))})
            nprop[tx] += 1
            used[tx] |= set(com)
        elif name == "AppealStarted":
            tx = topics[0]
            com = decode_address_array(data, 1)
            appeals.append({"tx": tx, "block": block, "epoch": epoch_of(block, starts), "committee": com,
                            "excluded": set(used[tx]), "overlap": len(used[tx] & set(com))})
            used[tx] |= set(com)
        else:
            other[name] += 1
    return props, appeals, dict(other)


# ----------------------------------------------------------------------------------------
# tests
# ----------------------------------------------------------------------------------------

def _pool_for_epoch(ed: EpochData, e: int, seated_ids: set, lag: int = 1):
    if e not in ed.epochs or ed.epochs.index(e) - lag < 0:
        return None
    j = ed.epochs.index(e)
    st = ed.stake[:, j - lag]
    own = ed.stake[:, j]
    rows = []
    for i, a in enumerate(ed.ids):
        if a not in seated_ids:
            continue
        full = st[i] >= MIN_STAKE and own[i] >= MIN_STAKE and ed.ban_epoch.get(a) != e
        rows.append((i, a, full))
    return rows, st


def run(ed: EpochData, reg: Registry, rng, directory: Path = COLLECTED_DIR, reps: int = 2000):
    files = load_files(directory)
    if not files:
        d = Path(directory)
        return {"status": "no collected data",
                "directory": str(d.relative_to(HERE)) if d.is_relative_to(HERE) else d.name}
    cons, stak, gaps, metas = merge(files)
    starts = epoch_starts(stak)
    props, appeals, other = rounds(cons, starts)
    amap = reg.by_address()
    def aid(a):
        return amap.get(a)
    unknown = sorted({a for p in props for a in p["committee"] if aid(a) is None})

    first5 = [p for p in props if p["k"] == 0 and len(p["committee"]) == 5 and p["epoch"] is not None]
    lead_in = sum(1 for p in first5 if p["leader"] in p["committee"])
    by_epoch = defaultdict(list)
    for p in first5:
        by_epoch[p["epoch"]].append(p)

    V = len(ed.ids)
    idx = {a: i for i, a in enumerate(ed.ids)}
    seatO = np.zeros(V); seatE = np.zeros(V)
    leadO = np.zeros(V); leadE = np.zeros(V)
    memO = np.zeros(V); memE = np.zeros(V)
    seat_ns = defaultdict(list); seat_ps = defaultdict(list)
    epochs_used, epochs_skipped = [], []
    epoch_pools = {}
    for e, ps in sorted(by_epoch.items()):
        seated = {aid(a) for p in ps for a in p["committee"] if aid(a)}
        pool = _pool_for_epoch(ed, e, seated)
        if pool is None:
            epochs_skipped.append(e)
            continue
        rows, st = pool
        w = np.array([max(st[i], 1.0) ** 0.5 for i, _a, _f in rows])
        pi = inclusion_probs(w, 5)
        epoch_pools[e] = (rows, w)
        n = len(ps)
        epochs_used.append(e)
        cnt_s = defaultdict(int); cnt_l = defaultdict(int)
        for p in ps:
            for a in p["committee"]:
                if aid(a):
                    cnt_s[aid(a)] += 1
            if p["leader"] in p["committee"] and aid(p["leader"]):
                cnt_l[aid(p["leader"])] += 1
        for (i, a, full), q in zip(rows, pi):
            if not full:
                continue
            seatO[i] += cnt_s[a]; seatE[i] += n * q
            leadO[i] += cnt_l[a]; leadE[i] += n * q / 5
            memO[i] += cnt_s[a] - cnt_l[a]; memE[i] += n * q * 4 / 5
            seat_ns[i].append(n); seat_ps[i].append(q)

    def role_table(O, E, ps_scale):
        t = np.where(E > 0)[0]
        pvals = np.array([two_sided_p(sum_of_binomials_pmf(seat_ns[i], [q * ps_scale for q in seat_ps[i]]), int(O[i]))
                          for i in t])
        X = float(((O[t] - E[t]) ** 2 / E[t]).sum())
        return {"validators": int(len(t)), "observed": int(O[t].sum()), "expected": float(E[t].sum()),
                "X_poisson_approx": X, "df": int(len(t) - 1), "p_chi2": float(chi2.sf(X, len(t) - 1)),
                "flagged_holm_0.05": int((holm(pvals) < 0.05).sum()) if len(t) else 0,
                "flagged_bh_0.05": int((bh(pvals) < 0.05).sum()) if len(t) else 0}

    res = {"status": "ok", "files": metas, "gaps": gaps, "complete": all(m["complete"] for m in metas) and not gaps,
           "blocks": [min(m["from_block"] for m in metas), max(m["to_block"] for m in metas)],
           "epochs_seen": sorted({p["epoch"] for p in props if p["epoch"] is not None}),
           "epochs_tested": epochs_used, "epochs_without_stake_table": epochs_skipped,
           "proposals": len(props), "first_proposals_size5": len(first5),
           "leader_in_committee_share": lead_in / max(1, len(first5)),
           "later_or_expanded_proposals_not_tested": len(props) - len(first5),
           "appeals": len(appeals), "appeal_sizes": dict(sorted(_count(len(a["committee"]) for a in appeals).items())),
           "appeal_seats_overlapping_earlier_rounds": int(sum(a["overlap"] for a in appeals)),
           "unknown_addresses": len(unknown), "other_events": other}
    if epochs_used:
        res["seats"] = role_table(seatO, seatE, 1.0)
        res["leaders"] = role_table(leadO, leadE, 0.2)
        res["members_excluding_leader"] = role_table(memO, memE, 0.8)
        S = seatO; L = leadO
        t = np.where(S > 0)[0]
        Xc = float(((L[t] - S[t] / 5) ** 2 / (S[t] * 0.2 * 0.8)).sum())
        res["leader_given_seat"] = {"X": Xc, "df": int(len(t) - 1), "p_chi2": float(chi2.sf(Xc, len(t) - 1)),
                                    "rate": float(L[t].sum() / S[t].sum())}
    res["appeal_test"] = appeal_test(appeals, ed, epoch_pools, aid, idx, rng, reps)
    return res


def _count(it):
    c = defaultdict(int)
    for x in it:
        c[x] += 1
    return c


def appeal_test(appeals, ed, epoch_pools, aid, idx, rng, reps):
    usable = []
    for a in appeals:
        if a["epoch"] not in epoch_pools:
            continue
        rows, w = epoch_pools[a["epoch"]]
        excl = np.array([any(aid(x) == r[1] for x in a["excluded"]) for r in rows])
        if (~excl).sum() < len(a["committee"]):
            continue
        usable.append((a, rows, w, excl))
    if not usable:
        return {"status": "no appeals inside epochs with a stake table", "appeals_total": len(appeals)}
    V = len(ed.ids)
    O = np.zeros(V); E = np.zeros(V)
    per_val = defaultdict(list)
    sims = np.zeros((reps, V))
    for a, rows, w, excl in usable:
        n = len(a["committee"])
        keep = np.where(~excl)[0]
        pi = inclusion_probs(w[keep], n)
        for q, r in zip(pi, keep):
            i = rows[r][0]
            E[i] += q
            per_val[i].append(q)
        for x in a["committee"]:
            if aid(x) in idx:
                O[idx[aid(x)]] += 1
        c = draw_committees(w[keep], n, reps, rng)
        for col in range(n):
            np.add.at(sims, (np.arange(reps), np.array([rows[keep[j]][0] for j in c[:, col]])), 1)
    t = np.where(E > 0)[0]
    G = g_stat(O[t], E[t])
    nullG = np.array([g_stat(s[t], E[t]) for s in sims])
    pv = np.array([two_sided_p(sum_of_binomials_pmf([1] * len(per_val[i]), per_val[i]), int(O[i])) for i in t])
    return {"appeals_tested": len(usable), "appeal_seats": int(O.sum()), "validators": int(len(t)),
            "G": G, "p_mc": mc_p(G, nullG), "flagged_holm_0.05": int((holm(pv) < 0.05).sum()),
            "note": "per-validator power is low: about five appeal seats per validator on Bradbury's history"}
