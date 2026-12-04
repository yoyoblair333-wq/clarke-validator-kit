"""Load the chain data that earlier studies in this repository already saved.

No network access. Every loader names the file it reads, and every validator leaves this
module under an anonymous ID (V01 = largest stake at epoch 10; ties broken by a hash of the
on-chain wallet address, so the order is stable but carries no name). Names and addresses
are used only to join files; they are never written to an output.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent          # research/jury-fairness
RESEARCH = HERE.parent                                   # research/
KIT = RESEARCH.parent

SRC = {
    "epochs": RESEARCH / "stake-economics/data/bradbury_epochs.json",
    "stable": RESEARCH / "full-history/data/bradbury_stable.json",
    "history_stats": RESEARCH / "full-history/data/stats.json",
    "validators_csv": RESEARCH / "quantum-exposure/data/validators.csv",
    "bans": RESEARCH / "idleness-bans/data/stats.json",
    "studionet_seats": RESEARCH / "ai-monoculture/data/seats.jsonl",
    "studionet_validators": RESEARCH / "ai-monoculture/data/studionet_validators_raw.json",
}

MIN_STAKE = 42_000          # docs: minimum validator self-stake (economic-model.mdx)
BETA_ONCHAIN = 0.5          # SetValidatorWeightParams on Bradbury (full-history study)
ALPHA_ONCHAIN = 0.6


def rel(p: Path) -> str:
    return str(Path(p).resolve().relative_to(KIT))


@dataclass
class Registry:
    """name <-> anonymous id <-> addresses. Never exported."""
    names: list[str]
    anon: dict[str, str]
    wallet: dict[str, str] = field(default_factory=dict)
    operator: dict[str, str] = field(default_factory=dict)

    def by_address(self) -> dict[str, str]:
        out = {}
        for n in self.names:
            for d in (self.wallet, self.operator):
                if n in d:
                    out[d[n].lower()] = self.anon[n]
        return out


def _addresses():
    wallet, operator = {}, {}
    with open(SRC["validators_csv"]) as f:
        for row in csv.DictReader(f):
            if row["network"] != "bradbury":
                continue
            name = row["name"] or "(no moniker)"
            wallet[name] = row["validator_wallet"]
            operator[name] = row["operator"]
    return wallet, operator


def registry() -> Registry:
    d = json.load(open(SRC["epochs"]))
    wallet, operator = _addresses()
    rows = d["rows"]
    def key(r):
        h = hashlib.sha256(wallet.get(r[0], r[0]).lower().encode()).hexdigest()
        return (-r[1][-1], h)
    ordered = sorted(rows, key=key)
    anon = {r[0]: f"V{i + 1:02d}" for i, r in enumerate(ordered)}
    return Registry([r[0] for r in ordered], anon, wallet, operator)


@dataclass
class EpochData:
    epochs: list[int]
    proposals: dict[int, int]
    ids: list[str]                      # anonymous ids, row order
    stake: np.ndarray                   # (V, E) stake after the prime of each epoch
    seats: np.ndarray                   # (V, E) seats in 5-validator proposals
    ban_epoch: dict[str, int]           # anon id -> epoch in which a ban started (partial epoch)


def ban_starts(reg: Registry) -> dict[str, int]:
    """Epochs in which a Bradbury idleness ban began, by anonymous id (from idleness-bans)."""
    st = json.load(open(SRC["bans"]))
    out = {}
    for suffix, _amt, epoch, _rate, note in st["bradbury_slashes"]:
        if note != "banned":
            continue
        sfx = suffix.lstrip("…").lower()
        for name, w in reg.wallet.items():
            if w.lower().endswith(sfx) and name in reg.anon:
                out[reg.anon[name]] = int(epoch)
    return out


def epoch_data(reg: Registry | None = None) -> EpochData:
    reg = reg or registry()
    d = json.load(open(SRC["epochs"]))
    ids = [reg.anon[r[0]] for r in d["rows"]]
    stake = np.array([r[1] for r in d["rows"]], float)
    seats = np.array([r[2] for r in d["rows"]], int)
    return EpochData(d["epochs"], dict(zip(d["epochs"], d["proposals"])), ids, stake, seats,
                     ban_starts(reg))


@dataclass
class StableWindow:
    ids: list[str]
    stake_now: np.ndarray
    seats: np.ndarray
    leaders: np.ndarray
    activators: np.ndarray
    proposals: int
    new_txs: int
    window: str


def stable_window(reg: Registry | None = None) -> StableWindow:
    reg = reg or registry()
    d = json.load(open(SRC["stable"]))
    rows = d["rows"]
    return StableWindow([reg.anon[r[0]] for r in rows], np.array([r[1] for r in rows], float),
                        np.array([r[2] for r in rows]), np.array([r[3] for r in rows]),
                        np.array([r[4] for r in rows]), d["proposals"], d["new_txs"], d["window"])


def appeal_aggregates() -> dict:
    st = json.load(open(SRC["history_stats"]))["bradbury"]["appeals"]
    return {"count": st["count"], "sizes": st["sizes"],
            "seats_overlapping_earlier_rounds": st["appeal_validators_overlapping_earlier_rounds"],
            "overturned": st["overturned"]}


def stake_snapshot(reg: Registry | None = None, epoch_index: int = -1) -> tuple[list[str], np.ndarray]:
    """Stake of every Bradbury validator after the prime of the last epoch (epoch 10)."""
    reg = reg or registry()
    d = json.load(open(SRC["epochs"]))
    return [reg.anon[r[0]] for r in d["rows"]], np.array([r[1][epoch_index] for r in d["rows"]], float)


def studionet_rounds():
    """Studionet control: rounds from this kit's own 906 saved receipts (ai-monoculture).

    Returns list of dicts: {tx, round_index, kind, leader, members (non-leader seats)} with
    addresses replaced by S01..S20 (sorted address hash)."""
    vals = json.load(open(SRC["studionet_validators"]))
    vals = vals.get("result", vals) if isinstance(vals, dict) else vals
    addrs = sorted({v["address"].lower() for v in vals},
                   key=lambda a: hashlib.sha256(a.encode()).hexdigest())
    sid = {a: f"S{i + 1:02d}" for i, a in enumerate(addrs)}
    stakes = {v["address"].lower(): float(v.get("stake", 0)) for v in vals}
    out = []
    for line in open(SRC["studionet_seats"]):
        tx = json.loads(line)
        for ri, r in enumerate(tx.get("rounds", [])):
            leader_seats = r.get("leader") or []
            lead = leader_seats[0]["address"].lower() if leader_seats else None
            mem = [v["address"].lower() for v in r.get("validators", [])]
            out.append({"tx": tx["hash"], "round_index": ri, "kind": r.get("consensus_round"),
                        "leader": sid.get(lead), "members": [sid.get(a) for a in mem],
                        "n_initial": tx.get("num_of_initial_validators")})
    return out, sid, {sid[a]: s for a, s in stakes.items() if a in sid}
