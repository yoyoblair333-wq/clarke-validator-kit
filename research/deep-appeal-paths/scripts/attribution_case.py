"""Build the simulator's N-B02 attribution case (core/attribution.py) from one studionet record.

Mapping (frozen in PREREG.md before any transaction):
  ordinary funding  one lot for the sender: its contributions (primary, overlay).
  admissions        one per data.fee_accounting.appeal_bonds entry, in appealRound order: payer =
                    appealer; quotaKind = beyondQuota when Studio marked extendsSchedule, else
                    inQuota; generation 0; bookRound = appealRound if odd, else appealRound - 1;
                    reserve = Studio's fundingBreakdown (taxableWork, appellantProfit,
                    executionBacking, overlay); bondPrincipal = amount; result from the matching
                    appeal_bond_settlements status.
  charges           every simulator round's leader + validator earnings (minus the forfeited bond
                    in a failed appeal round) as taxableWork. The k-th appeal round's work is
                    jury work of admission k when it is beyondQuota, otherwise ordinary. The round
                    after a successful appeal k is replacement work of admission k (beyondQuota:
                    all of it; inQuota: above prepaidScheduledBase = Studio's scheduled committee
                    for that round x validator units + leader units). A successful appeal's profit
                    (payout - bond) is an appellantProfit charge on its admission (beyondQuota) or
                    ordinary (inQuota). A successful beyondQuota appeal's executionBacking charge is
                    Studio's receiptFee for the execution attempts after its appeal round
                    (historical_execution_attempts), the opaque input the simulator allows.
  overlay           overlayBps = time_unit_overlay_settlement_bps; the one actual routed overlay
                    = time_unit_overlay_spent (developer + DAO together).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import appeal_rounds, sim_events  # noqa: E402

VALIDATORS_PER_ROUND = (5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 383, 385, 767, 769)


def _settlement_for(fa, bond):
    for s in fa.get("appeal_bond_settlements") or []:
        if int(s.get("round", -1)) == int(bond.get("round", -2)) and str(s.get("appealer") or "").lower() == str(bond.get("appealer") or "").lower() \
                and int(s.get("amount", -1)) == int(bond.get("amount", -2)):
            return s
    return {}


def build_case(tx, to_sim):
    fa = tx["data"]["fee_accounting"]
    sender = tx["from_address"].lower()
    L = int(fa["fees_distribution"]["leaderTimeunitsAllocation"])
    V = int(fa["fees_distribution"]["validatorTimeunitsAllocation"])
    events, labels, _ = sim_events(tx, to_sim)
    work = {}
    for e in events:
        if e.role in ("LEADER", "VALIDATOR") and e.earned:
            work[e.round_index] = work.get(e.round_index, 0) + int(e.earned)
    sim_ap = list(appeal_rounds(events).items())
    paid_validators = {}
    for e in events:
        if e.role == "VALIDATOR" and e.earned:
            paid_validators[e.round_index] = paid_validators.get(e.round_index, 0) + 1
    contrib = [c for c in fa.get("contributions") or [] if str(c.get("depositor") or "").lower() == sender]
    ordinary = [{"id": "ordinary-sender", "payer": sender,
                 "reserve": {"primary": sum(int(c.get("primary", 0)) for c in contrib),
                             "overlay": sum(int(c.get("overlay", 0)) for c in contrib)}}]
    bonds = sorted(fa.get("appeal_bonds") or [], key=lambda b: int(b.get("appealRound", 0)))
    admissions, owner = [], {}
    for k, b in enumerate(bonds):
        st = _settlement_for(fa, b)
        ok = str(st.get("status") or "").lower() == "successful"
        ar = int(b.get("appealRound", 1))
        fb = b.get("fundingBreakdown") or {}
        adm = {"id": f"appeal-{k}", "payer": str(b.get("appealer")).lower(),
               "quotaKind": "beyondQuota" if b.get("extendsSchedule") else "inQuota",
               "generation": 0, "bookRound": ar if ar % 2 else max(1, ar - 1),
               "result": "successful" if ok else "unsuccessful",
               "bondPrincipal": int(b.get("amount", 0)),
               "reserve": {c: int(fb.get(c, 0)) for c in ("taxableWork", "appellantProfit", "executionBacking", "overlay")}}
        if adm["quotaKind"] == "inQuota":
            sched = VALIDATORS_PER_ROUND[min(ar + 1, len(VALIDATORS_PER_ROUND) - 1)]
            adm["prepaidScheduledBase"] = sched * V + L
        admissions.append(adm)
        if k < len(sim_ap):
            r, (bond, payout) = sim_ap[k]
            if str(labels[r]).startswith("APPEAL_LEADER"):
                # leader-family appeal: the round itself is bookkeeping; the replay (r + 1) is the
                # work the admission induced, and a forfeited bond is paid inside the replay
                owner[r] = (adm, "jury", ok, bond, payout)
                owner[r + 1] = (adm, "replacement", ok, bond, payout)
            else:
                owner[r] = (adm, "jury", ok, bond, payout)
                if ok:
                    owner[r + 1] = (adm, "replacement", ok, bond, payout)
    charges = []
    for r in sorted(work):
        amount = work[r]
        o = owner.get(r)
        if o and not o[2] and (o[1] == "jury" or str(labels[r - 1]).startswith("APPEAL_LEADER")):
            # forfeited principal is not fee-funded work. It is split equally among the paid
            # validators of the round; the integer-division dust goes back to the sender.
            n = paid_validators.get(r, 0)
            amount = max(0, amount - (o[3] // n * n if n else 0))
        if not amount:
            continue
        if o is None or (o[0]["quotaKind"] == "inQuota" and (o[1] == "jury" or not o[2])):
            charges.append({"sourceFundingId": "ordinary", "kind": "taxableWork", "amount": amount})
        else:
            adm = o[0]
            charges.append({"sourceFundingId": adm["id"], "kind": "taxableWork", "workKind": o[1], "amount": amount,
                            "generation": adm["generation"], "bookRound": adm["bookRound"]})
    for r, o in sorted(owner.items()):
        adm, kind, ok, bond, payout = o
        if kind != "jury" or not ok:
            continue
        profit = max(0, payout - bond)
        if profit:
            if adm["quotaKind"] == "beyondQuota":
                charges.append({"sourceFundingId": adm["id"], "kind": "appellantProfit", "amount": profit,
                                "generation": adm["generation"], "bookRound": adm["bookRound"]})
            else:
                charges.append({"sourceFundingId": "ordinary", "kind": "appellantProfit", "amount": profit})
        if adm["quotaKind"] == "beyondQuota":
            ar = next(int(b.get("appealRound", 0)) for b in bonds if str(b.get("appealer")).lower() == adm["payer"]
                      and int(b.get("amount", 0)) == adm["bondPrincipal"])
            ex = sum(int(x.get("receiptFee", 0)) for x in fa.get("historical_execution_attempts") or [] if int(x.get("round", 0)) > ar)
            if ex:
                charges.append({"sourceFundingId": adm["id"], "kind": "executionBacking", "amount": ex,
                                "generation": adm["generation"], "bookRound": adm["bookRound"]})
    return {"ordinaryFunding": ordinary, "rescueFunding": [], "admissions": admissions, "charges": charges,
            "overlayBps": int(fa.get("time_unit_overlay_settlement_bps") or 0),
            "actualOverlayRouted": {"developer": int(fa.get("time_unit_overlay_spent") or 0), "dao": 0}}


def ledger_for(tx, to_sim):
    sim_root = os.path.abspath(to_sim.SIM)
    if sim_root not in sys.path:
        sys.path.insert(0, sim_root)
    from src.fee_simulator.core.attribution import settle_attribution
    case = build_case(tx, to_sim)
    return case, settle_attribution(case)
