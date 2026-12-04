# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
IndexedClauses - example contract built on glgov
================================================

Two kinds of clause that settle on official statistics, with real GEN locked and paid out:

  Indexed payment (an inflation escalator, like a CPI-linked rent review or a COLA):
    create_indexed_payment(payee, "bls:CUUR0000SA0", "2024-09", "2025-09", base_amount, "first",
                           "2025-11-30", void_after)       payable: the payer locks a deposit (cap)
    settle(id) pays the payee base_amount x CPI(2025-09) / CPI(2024-09), integer arithmetic,
    capped at the deposit; the rest of the deposit goes back to the payer.

  Trigger (a macro clause: "if euro-area inflation for Oct 2022 was at least 10%, pay"):
    create_trigger(payee, "ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", ">=", 10_000_000, "first",
                   "2026-11-30", void_after)                payable: the amount at stake
    settle(id): yes -> the amount to the payee; no -> back to the payer.

How a clause settles
  * Anyone can call settle(id) once its as_of day is at least 2 days before the transaction date.
    Validators fetch the agency's data themselves and must agree on the exact canonical reading.
  * basis "first": the first published figure. ECB and Statistics Canada prove it from their own
    publication records (see glgov). BLS and the World Bank keep no history, so for them "first"
    is the first reading agreed on chain: readings are stored once and every clause on the same
    (series, period, as_of) settles on that same number, even if the agency revises it later.
    basis "latest": ECB as published on as_of; the others as published when first read on chain.
  * A preliminary figure (BLS footnote "P") never settles; the call reverts until it is final.
  * void: the agency states there is no number (BLS "-", e.g. October 2025 CPI, never collected
    because of the 2025 lapse in appropriations) -> the whole deposit goes back to the payer.
  * unknown (not published yet, outage, refusal, disagreement, unprovable "first") -> the call
    reverts, nothing moves, try again later. After void_after, void(id) returns the deposit.
GEN moves with external transfer messages through a gl.evm.contract_interface (as in glsat).
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, timedelta

# @@GLGOV@@

UNKNOWN = "no agreed, final figure yet (not published, preliminary, outage or validators disagree); nothing moved, try again later"


def _addr(a, name: str) -> str:
    s = str(a or "").strip()
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", s):
        gg_fail(name + " must be a 0x address")
    return s


def _int(v, name: str, lo: int, hi: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
        gg_fail(f"{name} must be an integer from {lo} to {hi}")
    return v


def _basis(b) -> str:
    if b not in ("first", "latest"):
        gg_fail("basis must be first (as first published) or latest (as published on as_of)")
    return b


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain. Sending GEN to it is an external message."""
    class View:
        pass

    class Write:
        pass


class IndexedClauses(gl.Contract):
    clauses: TreeMap[str, str]       # "<id>" -> json clause
    readings: TreeMap[str, str]      # "<ref>|<period>|<as_of>" -> json reading (stored once)
    next_id: u256

    def __init__(self):
        self.next_id = u256(0)

    # ------------------------------------------------------------ helpers

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))

    def _new(self, c: dict) -> int:
        i = int(self.next_id)
        c.update({"id": i, "status": "open", "payer": gl.message.sender_address.as_hex,
                  "deposit": int(gl.message.value)})
        if c["deposit"] <= 0:
            gg_fail("send the GEN to lock with the call (the deposit)")
        self.clauses[str(i)] = json.dumps(c, sort_keys=True)
        self.next_id = u256(i + 1)
        return i

    def _load(self, clause_id: int) -> dict:
        k = str(int(clause_id))
        if k not in self.clauses:
            gg_fail("no such clause")
        return json.loads(self.clauses[k])

    def _save(self, c: dict) -> None:
        self.clauses[str(c["id"])] = json.dumps(c, sort_keys=True)

    def _reading(self, ref: str, period: str, as_of: str) -> dict:
        """Agreed reading, stored once. Unknown is never stored."""
        key = f"{ref}|{period}|{as_of}"
        if key in self.readings:
            return json.loads(self.readings[key])
        r = stat(ref, period, as_of)
        if not r:
            gg_fail(UNKNOWN)
        if r.get("preliminary"):
            return r              # F-G4: never store a preliminary figure (it would freeze the clause)
        self.readings[key] = json.dumps(r, sort_keys=True)
        return r

    def _value(self, r: dict, basis: str):
        """The number a clause settles on, or "void", or None (unknown)."""
        if r.get("found") is False:
            return "void"
        if r.get("preliminary"):
            return None
        if basis == "first" and r["ref"].split(":")[0] in ("ecb", "statcan"):
            return r.get("first_e6")              # proven by the agency's own records, else unknown
        return r.get("value_e6")                  # bls/wb "first": this stored, first agreed reading

    def _check_due(self, as_of: str) -> None:
        if as_of > gg_cutoff():
            gg_fail("too early: this clause can be settled from "
                    f"{(date.fromisoformat(as_of) + timedelta(days=GG_SETTLE_DAYS)).isoformat()} (UTC)")

    def _close(self, c: dict, status: str, to_payee: int, evidence: dict) -> dict:
        self._pay(c["payee"], to_payee)
        self._pay(c["payer"], c["deposit"] - to_payee)
        c.update({"status": status, "paid_to_payee": to_payee, "returned_to_payer": c["deposit"] - to_payee,
                  "evidence": evidence, "settled_at": str(gl.message_raw["datetime"])[:19] + "Z"})
        self._save(c)
        return c

    # ------------------------------------------------------------ clauses

    @gl.public.write.payable
    def create_indexed_payment(self, payee: str, ref: str, base_period: str, target_period: str,
                               base_amount: int, basis: str, as_of: str, void_after: str) -> int:
        _, _, r, pb, a = gg_args(ref, base_period, as_of)
        _, _, _, pt, _ = gg_args(ref, target_period, as_of)
        if pb[1] != pt[1] or pb[0] >= pt[0]:
            gg_fail("base_period and target_period must be the same kind and base before target")
        v = gg_day(void_after, "void_after")
        if v <= a:
            gg_fail("void_after must be after as_of")
        return self._new({"kind": "indexed", "payee": _addr(payee, "payee"), "ref": r,
                          "base_period": pb[0], "target_period": pt[0],
                          "base_amount": _int(base_amount, "base_amount", 1, 2 ** 200),
                          "basis": _basis(basis), "as_of": a, "void_after": v})

    @gl.public.write.payable
    def create_trigger(self, payee: str, ref: str, period: str, op: str, threshold_e6: int,
                       basis: str, as_of: str, void_after: str) -> int:
        _, _, r, p, a = gg_args(ref, period, as_of)
        if op not in (">=", "<="):
            gg_fail("op must be >= or <=")
        v = gg_day(void_after, "void_after")
        if v <= a:
            gg_fail("void_after must be after as_of")
        return self._new({"kind": "trigger", "payee": _addr(payee, "payee"), "ref": r, "period": p[0],
                          "op": op, "threshold_e6": _int(threshold_e6, "threshold_e6", -10 ** 30, 10 ** 30),
                          "basis": _basis(basis), "as_of": a, "void_after": v})

    @gl.public.write
    def settle(self, clause_id: int) -> dict:
        c = self._load(clause_id)
        if c["status"] != "open":
            gg_fail("clause already " + c["status"])
        self._check_due(c["as_of"])
        if c["kind"] == "indexed":
            rb = self._reading(c["ref"], c["base_period"], c["as_of"])
            rt = self._reading(c["ref"], c["target_period"], c["as_of"])
            vb, vt = self._value(rb, c["basis"]), self._value(rt, c["basis"])
            ev = {"base": rb, "target": rt}
            if "void" in (vb, vt):
                return self._close(c, "void", 0, ev)
            if not isinstance(vb, int) or not isinstance(vt, int) or vb <= 0 or vt < 0:
                gg_fail(UNKNOWN)
            owed = c["base_amount"] * vt // vb
            ev.update({"base_e6": vb, "target_e6": vt, "owed": owed})
            return self._close(c, "paid", min(owed, c["deposit"]), ev)
        r = self._reading(c["ref"], c["period"], c["as_of"])
        v = self._value(r, c["basis"])
        if v == "void":
            return self._close(c, "void", 0, {"reading": r})
        if not isinstance(v, int):
            gg_fail(UNKNOWN)
        hit = v >= c["threshold_e6"] if c["op"] == ">=" else v <= c["threshold_e6"]
        return self._close(c, "yes" if hit else "no", c["deposit"] if hit else 0,
                           {"reading": r, "value_e6": v})

    @gl.public.write
    def void(self, clause_id: int) -> dict:
        """After void_after, an open clause that never settled returns the deposit to the payer."""
        c = self._load(clause_id)
        if c["status"] != "open":
            gg_fail("clause already " + c["status"])
        if gg_tx_day().isoformat() <= c["void_after"]:
            gg_fail("void is possible only after " + c["void_after"])
        return self._close(c, "voided", 0, {})

    @gl.public.write
    def record(self, ref: str, period: str, as_of: str) -> dict:
        """Read and store one official figure (stored once; unknown reverts)."""
        _, _, r, p, a = gg_args(ref, period, as_of)
        return self._reading(r, p[0], a)

    # ------------------------------------------------------------ views

    @gl.public.view
    def clause(self, clause_id: int) -> dict:
        k = str(int(clause_id))
        return json.loads(self.clauses[k]) if k in self.clauses else {}

    @gl.public.view
    def clause_count(self) -> int:
        return int(self.next_id)

    @gl.public.view
    def reading(self, ref: str, period: str, as_of: str) -> dict:
        _, _, r, p, a = gg_args(ref, period, as_of)
        key = f"{r}|{p[0]}|{a}"
        return json.loads(self.readings[key]) if key in self.readings else {}
