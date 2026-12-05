"""Affinity rows: one per validator seat that cast an agree or disagree vote in a round whose leader's model
family is known, joined with the transaction's equivalence mode (anchor/modes.py).

Same definitions as research/receipts-atlas (same_family_affinity): validator seats only (not the leader's
own check), votes agree/disagree only (idle and timeout carry no opinion), family = the seat's configured
model family, leader = the round's leader seat.
"""
import csv
import gzip
import os

from . import modes as M

ROOT = M.ROOT
INP = M.INP


def rd(name):
    with gzip.open(os.path.join(INP, name), "rt") as f:
        return list(csv.DictReader(f))


def exposure_rows():
    """Rows WITHOUT the vote's direction used anywhere downstream unless the caller reads 'vote'."""
    tx = rd("atlas_tx.csv.gz")
    seats = rd("atlas_seats.csv.gz")
    modes = M.classify(tx)
    T = {t["hash"].lower(): t for t in tx}
    leaders = {}
    for s in seats:
        if s["role"] == "leader":
            leaders[(s["hash"].lower(), s["round_idx"])] = s
    rows = []
    for s in seats:
        if s["role"] != "validator" or s["vote"] not in ("agree", "disagree") or not s["address"] or not s["family"]:
            continue
        h = s["hash"].lower()
        L = leaders.get((h, s["round_idx"]))
        if not L or not L["family"]:
            continue
        m = modes[h]
        t = T[h]
        rows.append({
            "hash": h, "round": s["round_idx"], "address": s["address"].lower(), "family": s["family"],
            "leader_family": L["family"], "leader_address": (L["address"] or "").lower(),
            "same": L["family"] == s["family"], "vote": s["vote"], "mode": m["mode"], "llm": m["llm"],
            "item": m["item"], "contract": m["contract"], "study": t["origin_study"],
            "created_ts": t["created_ts"], "n_rounds": t["n_rounds"], "provider": s["provider"],
            "leader_provider": L["provider"],
        })
    return rows


def stratum_contract(r):
    """Primary stratum: the atlas's contract x validator family, split by mode."""
    return r["contract"] + "|" + r["mode"] + "|" + r["family"]


def stratum_item(r):
    """Design stratum (equivalence benchmark, greybox league): the same input text x mode x validator family."""
    return r["item"] + "|" + r["mode"] + "|" + r["family"]
