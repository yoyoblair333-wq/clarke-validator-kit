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
# Amendment A3: F7 compares a simulator burn with a Studio refund to the sender. Where both send
# the remainder to the sender (F4 then agrees) that is not a difference. F7b scores only a burn.
AMENDED_FIELDS = ("F1", "F2", "F3", "F4", "F6", "F7b")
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


def protocol_valid(path):
    """Copy of the simulator's graph.is_protocol_valid_path (101c31e): after a successful validator
    appeal exactly one terminal normal round follows, and it cannot be appealed (amendment A4)."""
    terminal_normal_seen = False
    expect_terminal_normal = False
    for node in path:
        if terminal_normal_seen and node != "END":
            return False
        if expect_terminal_normal:
            if node == "END":
                return True
            if "APPEAL" in node or node == "START":
                return False
            expect_terminal_normal = False
            terminal_normal_seen = True
            continue
        if node == "VALIDATOR_APPEAL_SUCCESSFUL":
            expect_terminal_normal = True
    return True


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
        return {"outcome": "studio_error", "outcome_A3": "studio_error", "error": st["error"], "fields": {}}
    if "error" in sim:
        return {"outcome": "sim_error", "outcome_A3": "sim_error", "error": sim["error"], "fields": {}}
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
        if sburn != 0:  # A3: Studio burns nothing; any simulator burn of bond principal differs
            diffs["F7b"].append({"appeal": k, "sim_burned": sburn, "studio_burned": 0})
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
    fields["F7b"] = not diffs.get("F7b")
    amended = all(fields[f] for f in AMENDED_FIELDS)
    return {"outcome": "agree" if all(fields[f] for f in SETTLEMENT_FIELDS) else "diverge",
            "outcome_A3": "agree" if amended else "diverge",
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


# ---- root-cause classes (amendment A5: assignment rules written after the first run; see
# PREREG_AMENDMENTS.md). Every differing element of a path is assigned to one class; an element no
# rule explains is "UNCLASSIFIED" and is reported as such. Records of paths that touch a class
# reported privately (amendment A6) are committed as sha256 commitments only, so no rule for that
# class appears here.
CLASSES = {
    "C1": "Chained validator appeal: the simulator pays the second appellant 2.5x the FIRST bond (BR1, simulator)",
    "C2": "A replay later overturned by an appeal is still paid by Studio; the simulator skips it (BR3 family)",
    "C0": "Adapter label only (registered mapping): a leader-appeal replay ending in a disagree majority labelled successful; disappears under amendment A2",
    "C5": "Leader-appeal replay that ends in a validators-timeout majority: Studio pays the leader and the timeout-aligned validators, the simulator pays 50% of the leader",
    "C6": "Forfeited leader-appeal or leader-timeout-appeal bond: the simulator burns it, Studio pays it out (to the replay committee or 50/50 leader/sender)",
    "C7": "The simulator labels a leader appeal after a chained leader-timeout appeal as a validator appeal (bond, payout and round pay follow)",
}


def root_classes(rec, cmp):
    if cmp["outcome"] in ("studio_error", "sim_error"):
        return {cmp["outcome"]: 1}
    nodes = rec["path"][1:-1]
    sim, st = rec["sim"], rec["studio"]
    labels = sim["labels"]
    m = {int(k): int(v) for k, v in rec["map"].items()}
    rule = {int(r["round"]): r["rule"] for r in st["settlement_rounds"]}
    ar = [int(x) for x in rec["appeal_rounds"]]
    diffs = cmp["diffs"]
    out = collections.Counter()
    burned_outcome_rounds = set()
    for d in diffs.get("F7b", []):
        out["C6"] += 1
        k = d["appeal"]
        burned_outcome_rounds.update(range(ar[k], ar[k + 1] if k + 1 < len(ar) else len(nodes)))
    mislabel = {a for a in ar if nodes[a].startswith("LEADER_APPEAL") and labels[a].startswith("APPEAL_VALIDATOR")}
    for d in diffs.get("F1", []):
        i = d["sim_round"]
        if i is None:
            out["UNCLASSIFIED"] += 1
            continue
        r = rule.get(m[i])
        n = nodes[i]
        if any(a in mislabel for a in (i, i - 1)):
            out["C7"] += 1
        elif r in ("leader_appeal_replay", "post_timeout_appeal_150_percent", "post_timeout_appeal_repeated_timeout") and labels[i] == "SKIP_ROUND":
            out["C2"] += 1
        elif r == "leader_appeal_replay" and n == "LEADER_RECEIPT_MAJORITY_TIMEOUT":
            out["C5"] += 1
        elif i in burned_outcome_rounds:
            out["C6"] += 1
        else:
            out["UNCLASSIFIED"] += 1
    for d in diffs.get("F2", []):
        k = d.get("appeal")
        out["C7" if k is not None and ar[k] in mislabel else "UNCLASSIFIED"] += 1
    for d in diffs.get("F3", []):
        k = d["appeal"]
        a = ar[k]
        if a in mislabel:
            out["C7"] += 1
        elif nodes[a] == "VALIDATOR_APPEAL_SUCCESSFUL" and a >= 1 and nodes[a - 1] == "VALIDATOR_APPEAL_UNSUCCESSFUL":
            out["C1"] += 1
        else:
            out["UNCLASSIFIED"] += 1
    if not out and (diffs.get("F4") or diffs.get("F6")):
        out["UNCLASSIFIED"] += 1
    if out.get("UNCLASSIFIED") and rec.get("mapping") == "registered" and any(
            nodes[k] == "LEADER_APPEAL_SUCCESSFUL" and nodes[k + 1] == "LEADER_RECEIPT_MAJORITY_DISAGREE"
            for k in range(len(nodes) - 1)):
        out["C0"] = out.pop("UNCLASSIFIED")
    return dict(out)
