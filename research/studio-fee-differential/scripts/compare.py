"""Comparison rules (frozen in PREREG.md). Standard library only, so verify.py can rerun it.

Input: one record per (variant, path) as written by run_differential.py:
  rec["sim"]    : simulator summary (rounds, appellant flows by round, sender cost/earned, burns)
  rec["studio"] : Studio settlement view (adapter.run_studio) or {"error": ...}
  rec["map"]    : simulator round index -> Studio logical round
  rec["appeal_rounds"]: simulator round index of each appeal, in order

Fields, all exact integers in time units (price 1):
  F1 round payout   : per simulator round i, what leaders + validators earned (sim) vs Studio
                      timeUnitAmount + forfeited bond distributed to that round + leader-timeout
                      split paid in that round, at map[i]; every Studio round not mapped from a
                      simulator round must pay 0.
  F2 appeal bond    : per appeal, appellant cost in its round (sim) vs Studio bond amount.
  F3 appeal payout  : per appeal, appellant earned from its round up to the next appeal (sim) vs
                      Studio payout.
  F4 sender net     : sender earned - cost (sim) vs refund - deposit (Studio).
  F6 per-address net: for every appellant address, sum(earned) - sum(cost) - sum(burned) (sim) vs
                      sum(payout) - sum(amount + funding) (Studio).
  F7 bond remainder : per appeal, the bond part paid to nobody in the round (sim: appellant burned
                      from its round up to the next appeal) vs Studio senderRefund of that bond.
  F5 deposit quote  : sim sender cost vs Studio required deposit (secondary; not in H1/H2).
  F8 stake burns/slashes: simulator only (Studio's fee module has no stake); reported, not scored.
A path AGREES when F1, F2, F3, F4, F6 and F7 all agree. A Studio exception is its own outcome.
"""
from __future__ import annotations

import collections

SETTLEMENT_FIELDS = ("F1", "F2", "F3", "F4", "F6", "F7")
ABBR = {"VALIDATOR_APPEAL_SUCCESSFUL": "VA+", "VALIDATOR_APPEAL_UNSUCCESSFUL": "VA-",
        "LEADER_APPEAL_SUCCESSFUL": "LA+", "LEADER_APPEAL_UNSUCCESSFUL": "LA-",
        "LEADER_APPEAL_TIMEOUT_SUCCESSFUL": "LT+", "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL": "LT-"}


def signature(path):
    sig = [ABBR[n] for n in path if n in ABBR]
    return ">".join(sig) if sig else "none"


def bucket(path):
    sig = [ABBR[n] for n in path if n in ABBR]
    n = len(sig)
    if n == 0:
        return "no appeal"
    if n == 1:
        return "single appeal"
    return "chained (2+ appeals)"


def replay_origin(path):
    """A validator jury whose source decision is a leader-appeal replay (the F-B01 shape)."""
    nodes = path[1:-1]
    for k in range(2, len(nodes)):
        if nodes[k].startswith("VALIDATOR_APPEAL") and nodes[k - 2].startswith("LEADER_APPEAL"):
            return True
    return False


def compare(rec):
    sim, st = rec["sim"], rec["studio"]
    if "error" in st:
        return {"outcome": "studio_error", "error": st["error"], "fields": {}}
    if "error" in sim:
        return {"outcome": "sim_error", "error": sim["error"], "fields": {}}
    m = {int(k): int(v) for k, v in rec["map"].items()}
    ar = [int(x) for x in rec["appeal_rounds"]]
    nsim = len(sim["paid"])
    diffs = collections.defaultdict(list)

    # Studio per-round payout
    sround = collections.Counter()
    for r in st["settlement_rounds"]:
        sround[int(r["round"])] += int(r["timeUnitAmount"])
    for b in st["bond_settlements"]:
        if b.get("outcomeRound") is not None:
            sround[int(b["outcomeRound"])] += int(b.get("bondDistributed") or 0) + int(b.get("leaderPayout") or 0)
    # F1
    for i in range(nsim):
        s = sround.get(m[i], 0)
        if int(sim["paid"][i]) != s:
            diffs["F1"].append({"sim_round": i, "studio_round": m[i], "sim": int(sim["paid"][i]), "studio": s})
    for r in sorted(set(sround) - set(m.values())):
        if sround[r]:
            diffs["F1"].append({"sim_round": None, "studio_round": r, "sim": 0, "studio": sround[r]})
    # per-appeal windows on the simulator side
    windows = [(ar[k], ar[k + 1] if k + 1 < len(ar) else nsim) for k in range(len(ar))]

    def window_sum(key, k):
        lo, hi = windows[k]
        return sum(int(sim[key][i]) for i in range(lo, hi))
    bonds = st["bond_settlements"]
    if len(bonds) != len(ar):
        diffs["F2"].append({"appeal": None, "sim": len(ar), "studio": len(bonds), "what": "appeal count"})
    for k in range(min(len(ar), len(bonds))):
        sb, sp, sburn = int(sim["appellant_cost"][ar[k]]), window_sum("appellant_earned", k), window_sum("appellant_burned", k)
        b = bonds[k]
        if sb != int(b["amount"]):
            diffs["F2"].append({"appeal": k, "sim": sb, "studio": int(b["amount"])})
        if sp != int(b["payout"]):
            diffs["F3"].append({"appeal": k, "sim": sp, "studio": int(b["payout"])})
        if sburn != int(b.get("senderRefund") or 0):
            diffs["F7"].append({"appeal": k, "sim_burned": sburn, "studio_sender_refund": int(b.get("senderRefund") or 0)})
    # F4
    sim_sender = int(sim["sender_earned"]) - int(sim["sender_cost"])
    st_sender = int(st["refund"]) - int(st["deposit"])
    if sim_sender != st_sender:
        diffs["F4"].append({"sim": sim_sender, "studio": st_sender})
    # F6
    sim_net = {a: int(v) for a, v in sim["appellant_net"].items()}
    st_net = collections.Counter()
    for k, b in enumerate(bonds):
        funding = int(st["admissions"][k]["funding"]) if k < len(st["admissions"]) else 0
        st_net[str(b["appealer"]).lower()] += int(b["payout"]) - int(b["amount"]) - funding
    for a in sorted(set(sim_net) | set(st_net)):
        if sim_net.get(a, 0) != st_net.get(a, 0):
            diffs["F6"].append({"address": a, "sim": sim_net.get(a, 0), "studio": st_net.get(a, 0)})
    # F5 (secondary)
    f5 = int(sim["sender_cost"]) == int(st["deposit"])
    fields = {f: (not diffs.get(f)) for f in SETTLEMENT_FIELDS}
    fields["F5"] = f5
    return {"outcome": "agree" if all(fields[f] for f in SETTLEMENT_FIELDS) else "diverge",
            "fields": fields, "diffs": dict(diffs),
            "deposit": {"sim": int(sim["sender_cost"]), "studio": int(st["deposit"])},
            "stake": {"burned": int(sim["validator_burned"]), "slashed": int(sim["slashed"])}}


def studio_conservation(st):
    """deposit + bonds + funding == round payouts + bond payouts + refund (Studio-internal identity)."""
    if "error" in st:
        return None
    lhs = int(st["deposit"]) + sum(int(b["amount"]) for b in st["bond_settlements"]) + sum(int(a["funding"]) for a in st["admissions"])
    rhs = (sum(int(r["timeUnitAmount"]) for r in st["settlement_rounds"])
           + sum(int(b.get("bondDistributed") or 0) + int(b.get("leaderPayout") or 0) for b in st["bond_settlements"])
           + sum(int(b["payout"]) for b in st["bond_settlements"]) + int(st["refund"]))
    return lhs == rhs


def sim_conservation(sim):
    return int(sim["total_cost"]) == int(sim["total_earned"]) + int(sim["appellant_burned_total"])
