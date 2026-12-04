# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
BountyJudge - neutral, appealable bug-bounty triage
===================================================

A program pins its written security policy (a SECURITY.md or policy page in a public GitHub
repository, at a full commit id), names the severity tiers from that policy, and locks the
payouts in escrow. Anyone can then submit a report; validators read the report against the
pinned terms and decide IN_SCOPE (with a tier from the program's own list), OUT_OF_SCOPE,
DUPLICATE or UNCLEAR, with a reason code and the terms line it rests on, quoted by the contract.
An IN_SCOPE verdict pays the tier's payout from escrow. The payout is an external transfer sent
only when the judging transaction is FINALIZED, so a verdict overturned through GenLayer's appeal
process never pays.

    create_program(owner, repo, sha, path, tiers_json)  payable: reads the terms, locks the escrow
    fund(program_id)                    payable: add to the escrow
    withdraw(program_id, amount)        owner: only what no pending or owed report could need
    close(program_id)                   owner: no new reports
    submit(program_id, text, public_ref)          -> report id (pending)
    flag_public_record(report_id, public_ref)     owner, while pending: "this is already public"
    judge(report_id)                    anyone: consensus verdict, payout if IN_SCOPE and funded
    submit_and_judge(program_id, text, public_ref) both in one transaction
    clarify(report_id, text)            reporter, once, after UNCLEAR: adds detail, re-opens
    claim(report_id)                    pays an IN_SCOPE verdict that was owed for lack of funds
    program(id), terms(id, from_line, count), report(id), preview(id, text), info()

public_ref: a GHSA id, a github.com advisory URL, or a github.com issue / pull request URL.
Amounts are integers in GEN's smallest unit. SDK target: GenVM v0.2.16 Python SDK.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import json
import re

# @@GLGIT@@

# @@GLSHIELD@@

# @@BOUNTYJUDGE@@

UNKNOWN = "GitHub did not give validators an agreed answer (rate limit or outage); nothing changed, try again later"


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain. Sending GEN to it is an external message."""
    class View:
        pass

    class Write:
        pass


def _addr(a) -> str:
    return a.as_hex.lower()


class BountyJudge(gl.Contract):
    programs: TreeMap[str, str]       # id -> json program (without terms text)
    terms_store: TreeMap[str, str]    # id -> json [[line, text], ...]
    reports: TreeMap[str, str]        # id -> json report
    next_program: u256
    next_report: u256

    def __init__(self):
        self.next_program = u256(1)
        self.next_report = u256(1)

    # ------------------------------------------------------------ storage helpers

    def _get(self, store, i: int, what: str) -> dict:
        k = str(int(i))
        if k not in store:
            bj_fail("no such " + what)
        return json.loads(store[k])

    def _put(self, store, i: int, d: dict) -> None:
        store[str(int(i))] = json.dumps(d, sort_keys=True)

    def _now(self) -> str:
        s = str(gl.message_raw["datetime"])
        return s[:19] + "Z" if len(s) >= 19 else s

    def _sender(self) -> str:
        return _addr(gl.message.sender_address)

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))      # on='finalized' (SDK default)

    def _reserve(self, p: dict) -> int:
        """Escrow a program must keep: the top payout for every pending report, plus what it owes."""
        return p["pending"] * max(t[1] for t in p["tiers"]) + p["owed"]

    # ------------------------------------------------------------ programs

    @gl.public.write.payable
    def create_program(self, owner: str, repo: str, sha: str, path: str, tiers_json: str) -> int:
        o, r = gg_repo(owner, repo)
        s, pth = gg_sha(sha), gg_path(path)
        tiers = bj_parse_tiers(tiers_json)
        doc = bj_fetch_terms(o, r, s, pth)
        if not doc:
            bj_fail(UNKNOWN)
        if not doc["found"]:
            bj_fail("no such public file at that commit")
        lines = bj_terms_lines(doc["text"])
        if not 5 <= len(lines) <= BJ_MAX_LINES:
            bj_fail(f"the terms must have 5 to {BJ_MAX_LINES} non-blank lines")
        tl = bj_tier_lines(lines, tiers)
        pid = int(self.next_program)
        self.next_program = u256(pid + 1)
        self._put(self.programs, pid, {
            "owner": self._sender(), "open": True, "created_at": self._now(),
            "source": {"owner": o, "repo": r, "sha": s, "path": pth, "size": doc["size"], "sha256": doc["sha256"],
                       "git_blob_sha1": doc["git_blob_sha1"],
                       "url": f"https://github.com/{o}/{r}/blob/{s}/{pth}"},
            "tiers": [[n, p, tl[n]] for n, p in tiers], "lines": len(lines),
            "terms_flags": bj_terms_flags(lines),
            "escrow": int(gl.message.value), "pending": 0, "owed": 0, "paid": 0,
            "accepted": [], "counts": {v: 0 for v in BJ_VERDICTS}})
        self.terms_store[str(pid)] = json.dumps(lines)
        return pid

    @gl.public.write.payable
    def fund(self, program_id: int) -> dict:
        p = self._get(self.programs, program_id, "program")
        p["escrow"] += int(gl.message.value)
        self._put(self.programs, program_id, p)
        return {"escrow": p["escrow"]}

    @gl.public.write
    def withdraw(self, program_id: int, amount: int) -> dict:
        p = self._get(self.programs, program_id, "program")
        if self._sender() != p["owner"]:
            bj_fail("only the program owner can withdraw")
        free = p["escrow"] - self._reserve(p)
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= free:
            bj_fail(f"amount must be 1..{max(free, 0)}: escrow kept for pending and owed reports is not withdrawable")
        p["escrow"] -= amount
        self._put(self.programs, program_id, p)
        self._pay(p["owner"], amount)
        return {"escrow": p["escrow"], "withdrawn": amount}

    @gl.public.write
    def close(self, program_id: int) -> dict:
        p = self._get(self.programs, program_id, "program")
        if self._sender() != p["owner"]:
            bj_fail("only the program owner can close it")
        p["open"] = False
        self._put(self.programs, program_id, p)
        return {"open": False}

    # ------------------------------------------------------------ reports

    def _new_report(self, program_id: int, text: str, public_ref: str) -> int:
        p = self._get(self.programs, program_id, "program")
        if not p["open"]:
            bj_fail("this program is closed")
        t = str(text or "")
        if not t.strip() or len(t) > BJ_MAX_REPORT:
            bj_fail(f"report text must be 1-{BJ_MAX_REPORT} characters")
        ref = bj_parse_ref(public_ref)
        rid = int(self.next_report)
        self.next_report = u256(rid + 1)
        p["pending"] += 1
        self._put(self.programs, program_id, p)
        self._put(self.reports, rid, {
            "program": int(program_id), "reporter": self._sender(), "text": t, "clarification": "",
            "public_ref": bj_ref_key(ref), "ref_by": "reporter" if ref else "", "submitted_at": self._now(),
            "state": "pending", "verdict": {}, "history": []})
        return rid

    @gl.public.write
    def submit(self, program_id: int, text: str, public_ref: str) -> int:
        return self._new_report(program_id, text, public_ref)

    @gl.public.write
    def flag_public_record(self, report_id: int, public_ref: str) -> dict:
        rep = self._get(self.reports, report_id, "report")
        p = self._get(self.programs, rep["program"], "program")
        if self._sender() != p["owner"]:
            bj_fail("only the program owner can flag a public record")
        if rep["state"] != "pending" or rep["public_ref"]:
            bj_fail("only a pending report without a linked record can be flagged")
        ref = bj_parse_ref(public_ref)
        if not ref:
            bj_fail("public_ref is required")
        rep["public_ref"], rep["ref_by"] = bj_ref_key(ref), "owner"
        self._put(self.reports, report_id, rep)
        return rep

    @gl.public.write
    def judge(self, report_id: int) -> dict:
        return self._judge(int(report_id))

    @gl.public.write
    def submit_and_judge(self, program_id: int, text: str, public_ref: str) -> dict:
        return self._judge(self._new_report(program_id, text, public_ref))

    def _judge(self, rid: int) -> dict:
        rep = self._get(self.reports, rid, "report")
        if rep["state"] != "pending":
            bj_fail("report is already judged")
        pid = rep["program"]
        p = self._get(self.programs, pid, "program")
        lines = json.loads(self.terms_store[str(pid)])
        tiers = [[n, pay] for n, pay, _ in p["tiers"]]
        tier_lines = {n: ln for n, _, ln in p["tiers"]}
        ref = bj_parse_ref(rep["public_ref"]) if rep["public_ref"] else ()
        record = {}
        if ref:
            record = bj_ref_fact(ref)
            if not record:
                bj_fail(UNKNOWN)
        accepted_refs = {}
        for aid in p["accepted"]:
            a = self._get(self.reports, aid, "report")
            if a["public_ref"]:
                accepted_refs.setdefault(a["public_ref"], aid)
        text = rep["text"] + ("\n\nClarification from the reporter:\n" + rep["clarification"] if rep["clarification"] else "")
        public_before = bool(record.get("found")) and record["public_at"] < rep["submitted_at"]
        if rep["ref_by"] == "reporter" and public_before:
            # The reporter's own link shows the issue was public before the report: code decides.
            d = {"verdict": "DUPLICATE", "tier": "NONE", "reason": "PUBLIC_BEFORE_REPORT", "scope_line": 0,
                 "duplicate_of": 0, "digest": "", "removed": 0, "flags": [], "model": {}}
        elif rep["public_ref"] and rep["public_ref"] in accepted_refs:
            d = {"verdict": "DUPLICATE", "tier": "NONE", "reason": "SAME_REF_AS_ACCEPTED", "scope_line": 0,
                 "duplicate_of": accepted_refs[rep["public_ref"]], "digest": "", "removed": 0, "flags": [], "model": {}}
        else:
            acc = [[aid, self._get(self.reports, aid, "report")["verdict"]["summary"]] for aid in p["accepted"]]
            case = bj_case(rid, text, record, rep["submitted_at"], acc)
            ctx = {"tiers": tiers, "tier_lines": tier_lines, "line_set": {n for n, _ in lines},
                   "accepted_ids": set(p["accepted"]), "public_before": case["public_before"], "report_id": rid}
            res = bj_judge_consensus(p["source"], lines, tiers, tier_lines, case, ctx)
            d = bj_decide(res, ctx)
            d.update({"digest": case["digest"], "removed": case["removed"], "flags": case["flags"]})
            if res.get("status") != "OK":
                d["model_status"] = res.get("status")
        if record:
            d["public_record"] = record
        quotes = {}
        bylines = {n: s for n, s in lines}
        if d["scope_line"]:
            quotes[str(d["scope_line"])] = bylines[d["scope_line"]]
        if d["tier"] != "NONE":
            quotes[str(tier_lines[d["tier"]])] = bylines[tier_lines[d["tier"]]]
        d["quotes"] = quotes
        d["source"] = p["source"]["url"]
        d["judged_at"] = self._now()
        d["payout"] = 0
        p["pending"] -= 1
        p["counts"][d["verdict"]] += 1
        rep["state"] = "judged"
        if d["verdict"] == "IN_SCOPE":
            amount = next(pay for n, pay, _ in p["tiers"] if n == d["tier"])
            d["payout"] = amount
            d["summary"] = bj_untrusted(text)["text"][:BJ_ACCEPTED_CHARS]
            p["accepted"] = p["accepted"] + [rid]
            if p["escrow"] >= amount:
                p["escrow"] -= amount
                p["paid"] += amount
                rep["state"] = "paid"
                self._pay(rep["reporter"], amount)
            else:
                p["owed"] += amount
                rep["state"] = "owed"
        rep["verdict"] = d
        rep["history"] = rep["history"] + [{k: d[k] for k in ("verdict", "tier", "reason", "judged_at")}]
        self._put(self.reports, rid, rep)
        self._put(self.programs, pid, p)
        return {"report": rid, **d}

    @gl.public.write
    def clarify(self, report_id: int, text: str) -> dict:
        rep = self._get(self.reports, report_id, "report")
        if self._sender() != rep["reporter"]:
            bj_fail("only the reporter can clarify")
        if rep["state"] != "judged" or rep["verdict"].get("verdict") != "UNCLEAR" or rep["clarification"]:
            bj_fail("only a report judged UNCLEAR can be clarified, once")
        t = str(text or "")
        if not t.strip() or len(t) + len(rep["text"]) > BJ_MAX_REPORT:
            bj_fail(f"clarification must be non-empty and keep the report within {BJ_MAX_REPORT} characters")
        p = self._get(self.programs, rep["program"], "program")
        if not p["open"]:
            bj_fail("this program is closed")
        p["pending"] += 1
        p["counts"]["UNCLEAR"] -= 1
        rep["clarification"], rep["state"], rep["verdict"] = t, "pending", {}
        self._put(self.programs, rep["program"], p)
        self._put(self.reports, report_id, rep)
        return {"report": int(report_id), "state": "pending"}

    @gl.public.write
    def claim(self, report_id: int) -> dict:
        rep = self._get(self.reports, report_id, "report")
        if rep["state"] != "owed":
            bj_fail("nothing is owed on this report")
        p = self._get(self.programs, rep["program"], "program")
        amount = rep["verdict"]["payout"]
        if p["escrow"] < amount:
            bj_fail(f"the escrow holds {p['escrow']}; {amount} is owed. Anyone can fund() the program")
        p["escrow"] -= amount
        p["owed"] -= amount
        p["paid"] += amount
        rep["state"] = "paid"
        self._put(self.programs, rep["program"], p)
        self._put(self.reports, report_id, rep)
        self._pay(rep["reporter"], amount)
        return {"report": int(report_id), "paid": amount}

    # ------------------------------------------------------------ views

    @gl.public.view
    def program(self, program_id: int) -> dict:
        return self._get(self.programs, program_id, "program")

    @gl.public.view
    def terms(self, program_id: int, from_line: int, count: int) -> list:
        lines = json.loads(self.terms_store[str(int(program_id))]) if str(int(program_id)) in self.terms_store else []
        return [x for x in lines if x[0] >= int(from_line)][:max(0, min(int(count), 200))]

    @gl.public.view
    def report(self, report_id: int) -> dict:
        return self._get(self.reports, report_id, "report")

    @gl.public.view
    def preview(self, program_id: int, text: str) -> dict:
        """What the judge would be shown of a report: glshield's sanitised text and its counts."""
        self._get(self.programs, program_id, "program")
        c = bj_untrusted(text)
        return {"text": c["text"], "removed": c["removed"], "flags": c["flags"], "invisible": c["invisible"]}

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "BountyJudge", "bountyjudge": BJ_VERSION, "glshield": GLS_VERSION,
                "programs": int(self.next_program) - 1, "reports": int(self.next_report) - 1}
