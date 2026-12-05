# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
VerdictBond - finality bonds on GenLayer verdicts, priced from receipt signals
==============================================================================

A verdict is decided here, a buyer insures it against being overturned inside its appeal window,
an underwriter takes the other side, and settlement is arithmetic on stored state.

    open_case(case_id, question, labels)   anyone: validators decide the question (glshield on the
                                         text) -> the standing verdict; the appeal window opens
    quote(payout, signals) (view)        premium for a bond, from signals read off the verdict's receipt
    issue_bond(case_id, payout, signals, verdict_tx, max_premium)
                                         buyer, inside the window: escrows the premium; insures the
                                         verdict standing NOW
    underwrite(bond_id)                  anyone but the buyer, inside the window, while the insured
                                         verdict still stands: locks `payout` as collateral
    appeal(case_id)                      anyone, inside the window, once per case: a fresh validator
                                         set decides the same stored question again; its answer
                                         becomes the standing verdict
    settle(bond_id)                      anyone, after the window: PAID if the standing verdict differs
                                         from the insured one, EXPIRED if not, REFUNDED if never
                                         underwritten. Deterministic; no model call
    get_case, get_bond, balance_of, info (views)

signals (JSON) = {"rounds", "rotations", "disagree", "timeouts", "families", "leader_only",
"undetermined"}, read from the receipt of verdict_tx (the open_case transaction). The contract
cannot read receipts; the buyer states them and the underwriter accepts them by underwriting,
and verify.py checks every stated signal against the raw receipt.
Units are play money: every address starts with VB_ALLOWANCE units; nothing has value.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

# @@GLSHIELD@@

# @@VERDICTBOND@@


def vb_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


class VerdictBond(gl.Contract):
    cases: TreeMap[str, str]         # case id -> json case
    bonds: TreeMap[str, str]         # bond id -> json bond
    balances: TreeMap[str, u256]     # address -> units (absent = untouched: VB_ALLOWANCE)
    bond_count: u256
    window: u256

    def __init__(self, appeal_window_secs: int):
        w = int(appeal_window_secs)
        if not VB_MIN_WINDOW <= w <= VB_MAX_WINDOW:
            vb_fail("appeal window must be %d to %d seconds" % (VB_MIN_WINDOW, VB_MAX_WINDOW))
        self.window = u256(w)
        self.bond_count = u256(0)

    # ------------------------------------------------------------ helpers

    def _now(self) -> int:
        return vb_epoch(gl.message_raw["datetime"])

    def _sender(self) -> str:
        return gl.message.sender_address.as_hex.lower()

    def _bal(self, a: str) -> int:
        return int(self.balances[a]) if a in self.balances else VB_ALLOWANCE

    def _move(self, a: str, delta: int) -> None:
        v = self._bal(a) + int(delta)
        if v < 0:
            vb_fail("insufficient balance: %d units" % self._bal(a))
        self.balances[a] = u256(v)

    def _case(self, cid: str) -> dict:
        if cid not in self.cases:
            vb_fail("no such case")
        return json.loads(self.cases[cid])

    def _bond(self, bid) -> dict:
        k = str(int(bid))
        if k not in self.bonds:
            vb_fail("no such bond")
        return json.loads(self.bonds[k])

    def _decide(self, question: str, labels: list) -> dict:
        rec = gls_run(vb_task(labels), question, {"verdict": tuple(labels)}, html=False)
        return {"verdict": vb_verdict_of(rec), "status": rec.get("status"), "digest": rec.get("digest"),
                "removed": rec.get("removed"), "flags": rec.get("flags")}

    # ------------------------------------------------------------ verdicts

    @gl.public.write
    def open_case(self, case_id: str, question: str, labels: str) -> dict:
        cid = str(case_id)
        if not 1 <= len(cid) <= 40 or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in cid):
            vb_fail("case id: 1-40 characters of a-z, 0-9 and -")
        if cid in self.cases:
            vb_fail("case id already used")
        q = str(question)
        if not 10 <= len(q) <= VB_MAX_QUESTION:
            vb_fail("question must be 10-%d characters" % VB_MAX_QUESTION)
        try:
            labs = vb_labels(labels)
        except VbError as e:
            vb_fail(str(e))
        d = self._decide(q, labs)
        now = self._now()
        case = {"id": cid, "question": q, "labels": labs, "opener": self._sender(), "opened": now,
                "deadline": now + int(self.window), "verdict": d["verdict"], "first_verdict": d["verdict"],
                "decisions": [dict(d, at=now, kind="OPEN")], "appeals": 0, "bonds": []}
        self.cases[cid] = json.dumps(case, sort_keys=True)
        return {"case": cid, "verdict": d["verdict"], "status": d["status"], "deadline": case["deadline"],
                "removed": d["removed"]}

    @gl.public.write
    def appeal(self, case_id: str) -> dict:
        case = self._case(str(case_id))
        now = self._now()
        if now > case["deadline"]:
            vb_fail("appeal window closed")
        if case["appeals"] >= 1:
            vb_fail("this case was already appealed")
        d = self._decide(case["question"], case["labels"])
        prev = case["verdict"]
        case["verdict"] = d["verdict"]
        case["appeals"] = case["appeals"] + 1
        case["decisions"] = case["decisions"] + [dict(d, at=now, kind="APPEAL", by=self._sender())]
        self.cases[case["id"]] = json.dumps(case, sort_keys=True)
        return {"case": case["id"], "previous": prev, "verdict": d["verdict"], "overturned": d["verdict"] != prev,
                "status": d["status"]}

    # ------------------------------------------------------------ bonds

    @gl.public.view
    def quote(self, payout: int, signals: str) -> dict:
        try:
            return vb_quote(payout, vb_signals(signals))
        except VbError as e:
            vb_fail(str(e))

    @gl.public.write
    def issue_bond(self, case_id: str, payout: int, signals: str, verdict_tx: str, max_premium: int) -> dict:
        case = self._case(str(case_id))
        now = self._now()
        if now > case["deadline"]:
            vb_fail("appeal window closed; nothing left to insure")
        if case["verdict"] == VB_NO_VERDICT:
            vb_fail("no verdict stands; nothing to insure")
        tx = str(verdict_tx).lower()
        if len(tx) != 66 or not tx.startswith("0x") or any(c not in "0123456789abcdef" for c in tx[2:]):
            vb_fail("verdict_tx must be a 0x-prefixed 32-byte hash")
        try:
            sig = vb_signals(signals)
            q = vb_quote(payout, sig)
        except VbError as e:
            vb_fail(str(e))
        if q["premium"] > int(max_premium):
            vb_fail("premium %d exceeds max_premium %d" % (q["premium"], int(max_premium)))
        buyer = self._sender()
        self._move(buyer, -q["premium"])
        bid = int(self.bond_count) + 1
        bond = dict(q, id=bid, case=case["id"], buyer=buyer, underwriter="", signals=sig, verdict_tx=tx,
                    insured_verdict=case["verdict"], issued=now, state="OFFERED")
        self.bond_count = u256(bid)
        self.bonds[str(bid)] = json.dumps(bond, sort_keys=True)
        case["bonds"] = case["bonds"] + [bid]
        self.cases[case["id"]] = json.dumps(case, sort_keys=True)
        return {"bond": bid, "tier": q["tier"], "premium": q["premium"], "premium_bps": q["premium_bps"],
                "insured_verdict": bond["insured_verdict"]}

    @gl.public.write
    def underwrite(self, bond_id: int) -> dict:
        bond = self._bond(bond_id)
        case = self._case(bond["case"])
        who = self._sender()
        if bond["state"] != "OFFERED":
            vb_fail("bond is not on offer")
        if who == bond["buyer"]:
            vb_fail("the buyer cannot underwrite its own bond")
        if self._now() > case["deadline"]:
            vb_fail("appeal window closed")
        if case["verdict"] != bond["insured_verdict"]:
            vb_fail("the insured verdict no longer stands")
        self._move(who, -bond["payout"])
        bond["underwriter"], bond["state"], bond["underwritten"] = who, "ACTIVE", self._now()
        self.bonds[str(bond["id"])] = json.dumps(bond, sort_keys=True)
        return {"bond": bond["id"], "state": "ACTIVE", "collateral": bond["payout"]}

    @gl.public.write
    def settle(self, bond_id: int) -> dict:
        bond = self._bond(bond_id)
        case = self._case(bond["case"])
        now = self._now()
        try:
            s = vb_settlement(bond, case, now)
        except VbError as e:
            vb_fail(str(e))
        if s["to_buyer"]:
            self._move(bond["buyer"], s["to_buyer"])
        if s["to_underwriter"]:
            self._move(bond["underwriter"], s["to_underwriter"])
        bond.update(state=s["state"], settled=now, final_verdict=case["verdict"], overturned=s["overturned"],
                    to_buyer=s["to_buyer"], to_underwriter=s["to_underwriter"])
        self.bonds[str(bond["id"])] = json.dumps(bond, sort_keys=True)
        return {"bond": bond["id"], "state": s["state"], "to_buyer": s["to_buyer"],
                "to_underwriter": s["to_underwriter"], "final_verdict": case["verdict"]}

    # ------------------------------------------------------------ views

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        return self._case(str(case_id))

    @gl.public.view
    def get_bond(self, bond_id: int) -> dict:
        return self._bond(bond_id)

    @gl.public.view
    def balance_of(self, address: str) -> int:
        return self._bal(str(address).lower())

    @gl.public.view
    def info(self) -> dict:
        return {"version": VB_VERSION, "glshield": GLS_VERSION, "window": int(self.window),
                "bonds": int(self.bond_count), "margin_bps": VB_MARGIN_BPS,
                "table": {t: list(VB_TABLE[t]) for t in VB_TIERS}, "allowance": VB_ALLOWANCE}
