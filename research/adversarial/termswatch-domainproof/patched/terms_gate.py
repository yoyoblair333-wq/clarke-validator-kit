# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
TermsGate - an example contract that gates on TermsWatch
========================================================

A procurement allowlist for a DAO, marketplace or treasury: "we only pay
vendors whose Terms of Service carry none of these clauses". TermsGate keeps
no model and fetches no page itself. It reads the clause map that TermsWatch
validators already agreed on, and applies a fixed policy to it in plain code.

Policy (set once, at deploy):
  * forbidden   - clauses that must be ABSENT, e.g. ["ARBITRATION", "CLASS_WAIVER"]
  * max_age_h   - how fresh the TermsWatch reading must be (hours since its last check)

Flow:
  add_vendor(name, watch_id)   register a vendor by its TermsWatch watch id
  request_check(vendor_id)     ask TermsWatch to re-read the page now
                               (gl.get_contract_at(tw).emit(on="accepted").check(id),
                                asynchronous: it lands as its own TermsWatch tx)
  review(vendor_id)            synchronous read of TermsWatch state
                               (gl.get_contract_at(tw).view().get_watch(id)) and decide:
        - any forbidden clause PRESENT          -> "rejected"  (or "revoked" if it was approved)
        - any forbidden clause UNCLEAR/UNKNOWN  -> "needs_human"
        - never read                            -> unchanged, reverts with a reason
        - reading older than max_age_h, or last
          read UNREADABLE                       -> "unverified": any earlier approval is
                                                   cleared and the reason is recorded
        - otherwise                             -> "approved", pinned to that TermsWatch version
  is_approved(vendor_id)       the one bool a payment contract checks. It fails closed:
                               it re-reads TermsWatch on every call and returns True only if
                               the stored status is "approved" AND TermsWatch's latest check
                               was READ AND it is no older than max_age_h AND the TermsWatch
                               version is still the one that was approved. Anything else,
                               including an unreachable TermsWatch or an unparseable clock,
                               returns False. So an approval expires by itself; nobody has
                               to call review() for a stale vendor to stop being payable.
  eligibility(vendor_id)       the same check with the reason spelled out, for auditors

On revocation the gate also records WHICH forbidden clauses appeared since the
approved version, using TermsWatch.changed_since(watch_id, approved_version),
so an auditor sees exactly why a vendor lost approval.
"""

from genlayer import *

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

ERR = "[EXPECTED]"
CLAUSES = ("ARBITRATION", "CLASS_WAIVER", "AUTO_RENEWAL", "DATA_SALE", "AI_TRAINING",
           "UNILATERAL_CHANGE", "LIABILITY_CAP", "TERMINATION_AT_WILL")
MAX_NAME = 80
MAX_AGE_H = 24 * 30


@allow_storage
@dataclass
class Vendor:
    id: u256
    name: str
    watch_id: u256
    added_by: Address
    status: str             # "pending" | "approved" | "rejected" | "needs_human" | "revoked" | "unverified"
    approved_version: u256  # TermsWatch version the approval is pinned to (0 = never approved)
    reviewed_at: str        # tx time of the last review
    reading_at: str         # TermsWatch last_check the last review used
    reasons_json: str       # JSON list of clauses behind the current status
    expected_host: str      # F8: host the vendor's terms must live on ("" = not pinned)
    terms_url: str          # F8: TermsWatch URL seen at the first review; later reviews must match


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _now() -> datetime:
    try:
        return _parse(gl.message_raw["datetime"])
    except Exception:
        _fail("unparseable transaction datetime")


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def decide(clauses: dict, forbidden: list) -> tuple:
    """Pure policy: (status, reasons). Kept free of storage so it is easy to audit."""
    present = [c for c in forbidden if clauses.get(c) == "PRESENT"]
    if present:
        return "rejected", present
    unsure = [c for c in forbidden if clauses.get(c) not in ("ABSENT", "PRESENT")]
    if unsure:
        return "needs_human", unsure
    return "approved", []


class TermsGate(gl.Contract):
    owner: Address
    terms_watch: Address
    forbidden_json: str
    max_age_h: u32
    next_id: u256
    vendors: TreeMap[u256, Vendor]

    def __init__(self, terms_watch: str, forbidden: list[str], max_age_h: int = 168):
        if not isinstance(forbidden, list) or not forbidden:
            _fail("forbidden must list at least one clause")
        fb = []
        for c in forbidden:
            c = str(c).strip().upper()
            if c not in CLAUSES:
                _fail("unknown clause " + c + "; one of " + ", ".join(CLAUSES))
            if c not in fb:
                fb.append(c)
        if isinstance(max_age_h, bool) or not isinstance(max_age_h, int) or not (1 <= max_age_h <= MAX_AGE_H):
            _fail(f"max_age_h must be 1..{MAX_AGE_H}")
        self.owner = gl.message.sender_address
        self.terms_watch = Address(terms_watch)
        self.forbidden_json = json.dumps(fb)
        self.max_age_h = u32(max_age_h)
        self.next_id = u256(1)

    # -- helpers ---------------------------------------------------------

    def _get(self, vendor_id: int) -> Vendor:
        if isinstance(vendor_id, bool) or int(vendor_id) < 1 or u256(int(vendor_id)) not in self.vendors:
            _fail("vendor not found")
        return self.vendors[u256(int(vendor_id))]

    def _dict(self, v: Vendor) -> dict:
        return {"id": int(v.id), "name": v.name, "watch_id": int(v.watch_id), "added_by": v.added_by.as_hex,
                "status": v.status, "approved_version": int(v.approved_version), "reviewed_at": v.reviewed_at,
                "reading_at": v.reading_at, "reasons": json.loads(v.reasons_json),
                "expected_host": v.expected_host, "terms_url": v.terms_url}

    def _tw(self):
        return gl.get_contract_at(self.terms_watch)

    def _bad_reading(self, w: dict, now: datetime) -> str:
        """'' if TermsWatch's latest check can be relied on, else the reason it cannot."""
        if w.get("last_status") != "READ":
            return "UNREADABLE"
        if now - _parse(w["last_check"]) > timedelta(hours=int(self.max_age_h)):
            return "STALE_READING"
        return ""

    def _eligibility(self, vendor_id: int) -> tuple:
        v = self._get(vendor_id)
        if v.status != "approved":
            return False, "status is " + v.status
        try:
            w = self._tw().view().get_watch(int(v.watch_id))
            if not isinstance(w, dict) or int(w.get("versions", 0)) < 1:
                return False, "TermsWatch has no reading"
            now = _parse(gl.message_raw["datetime"])
            bad = self._bad_reading(w, now)
            if bad == "UNREADABLE":
                return False, "TermsWatch's latest check was UNREADABLE"
            if bad:
                return False, f"TermsWatch reading is older than {int(self.max_age_h)} h"
            if int(w["versions"]) != int(v.approved_version):
                return False, "terms changed since approval; review again"
        except Exception:
            return False, "TermsWatch reading unavailable"
        return True, "approved and current"

    # -- writes ----------------------------------------------------------

    @gl.public.write
    def add_vendor(self, name: str, watch_id: int, expected_host: str = "") -> int:
        """F8: owner only. Anyone could otherwise list "Acme Hosting" against an unrelated,
        clean TermsWatch page and get it approved. expected_host pins the vendor to the
        host its terms must be served from; review() checks it against TermsWatch's URL."""
        if gl.message.sender_address != self.owner:
            _fail("only the gate owner can add vendors")
        h = str(expected_host or "").strip().lower().rstrip(".")
        if len(h) > 253 or any(ch in h for ch in "/:@?# "):
            _fail("expected_host must be a bare host name like legal.acme.com")
        if not isinstance(name, str) or not (1 <= len(name.strip()) <= MAX_NAME):
            _fail(f"name must be 1..{MAX_NAME} characters")
        if isinstance(watch_id, bool) or not isinstance(watch_id, int) or watch_id < 1:
            _fail("watch_id must be a TermsWatch watch id (>= 1)")
        vid = int(self.next_id)
        self.vendors[u256(vid)] = Vendor(id=u256(vid), name=name.strip(), watch_id=u256(watch_id),
                                         added_by=gl.message.sender_address, status="pending",
                                         approved_version=u256(0), reviewed_at="", reading_at="", reasons_json="[]",
                                         expected_host=h, terms_url="")
        self.next_id = u256(vid + 1)
        return vid

    @gl.public.write
    def request_check(self, vendor_id: int) -> None:
        """Ask TermsWatch for a fresh reading (async emitted message; review() afterwards)."""
        v = self._get(vendor_id)
        self._tw().emit(on="accepted").check(int(v.watch_id))

    @gl.public.write
    def review(self, vendor_id: int) -> dict:
        v = self._get(vendor_id)
        w = self._tw().view().get_watch(int(v.watch_id))
        if not isinstance(w, dict) or int(w.get("versions", 0)) < 1:
            _fail("TermsWatch has not read this page yet; call request_check first")
        now = _now()
        url = str(w.get("url", ""))
        host = url.split("://", 1)[-1].split("/", 1)[0].lower() if url else ""
        mismatch = (v.expected_host and host != v.expected_host) or (v.terms_url and url != v.terms_url)
        if mismatch:
            # F8: the watch is not the vendor's own terms page: never approve on it.
            v.status = "needs_human"
            v.reasons_json = json.dumps(["URL_MISMATCH"])
            v.reviewed_at = _iso(now)
            v.reading_at = str(w.get("last_check", ""))
            return self._dict(v)
        if url and not v.terms_url:
            v.terms_url = url
        bad = self._bad_reading(w, now)
        if bad:
            # Fail closed: a reading we cannot rely on clears any approval instead of
            # reverting, because a revert would leave the old "approved" in storage.
            v.status = "unverified"
            v.reasons_json = json.dumps([bad])
            v.reviewed_at = _iso(now)
            v.reading_at = str(w.get("last_check", ""))
            return self._dict(v)
        status, reasons = decide(w.get("clauses", {}), json.loads(self.forbidden_json))
        version = int(w["versions"])
        was_approved = v.status in ("approved", "unverified") and int(v.approved_version) > 0
        if status == "approved":
            v.approved_version = u256(version)
        elif status == "rejected" and was_approved:
            status = "revoked"
            changed = self._tw().view().changed_since(int(v.watch_id), int(v.approved_version))
            reasons = [c for c in reasons if c in changed] or reasons
        v.status = status
        v.reasons_json = json.dumps(reasons)
        v.reviewed_at = _iso(now)
        v.reading_at = str(w["last_check"])
        return self._dict(v)

    # -- views -----------------------------------------------------------

    @gl.public.view
    def is_approved(self, vendor_id: int) -> bool:
        """The call a payment contract gates on. Fails closed; see the module docstring."""
        return self._eligibility(vendor_id)[0]

    @gl.public.view
    def eligibility(self, vendor_id: int) -> dict:
        ok, reason = self._eligibility(vendor_id)
        return {"eligible": ok, "reason": reason}

    @gl.public.view
    def get_vendor(self, vendor_id: int) -> dict:
        return self._dict(self._get(vendor_id))

    @gl.public.view
    def list_vendors(self) -> list:
        return [self._dict(self.vendors[u256(i)]) for i in range(1, int(self.next_id))]

    @gl.public.view
    def get_policy(self) -> dict:
        return {"terms_watch": self.terms_watch.as_hex, "forbidden": json.loads(self.forbidden_json),
                "max_age_h": int(self.max_age_h), "owner": self.owner.as_hex, "vendors": int(self.next_id) - 1}
