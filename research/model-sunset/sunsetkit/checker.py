"""Date logic: what a model's retirement status means on a given day, for a given look-ahead."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .registry import Model, Registry

FAIL, WARN, INFO, OK = "FAIL", "WARN", "INFO", "OK"
RANK = {FAIL: 3, WARN: 2, INFO: 1, OK: 0}


@dataclass
class Verdict:
    code: str
    severity: str
    date: dt.date | None
    days: int | None
    message: str


def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return dt.date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def classify(m: Model | None, today: dt.date, horizon_days: int) -> Verdict:
    if m is None:
        return Verdict("UNKNOWN", WARN, None, None,
                       "not in the registry: check the provider's deprecation page yourself")
    limit = today + dt.timedelta(days=horizon_days)
    if m.shutdown is not None:
        days = (m.shutdown - today).days
        if m.shutdown <= today:
            if m.on_retirement == "redirect":
                return Verdict("RETIRED_REDIRECTED", FAIL, m.shutdown, days,
                               f"retired {m.shutdown}; requests are now answered by {m.replacement or 'another model'} "
                               "under the old name, so the receipt and the answer no longer match the config")
            return Verdict("RETIRED", FAIL, m.shutdown, days,
                           f"retired {m.shutdown}; requests fail, so this entry only costs a fallback step")
        if m.shutdown <= limit:
            return Verdict("RETIRING", FAIL, m.shutdown, days,
                           f"shuts down {m.shutdown} ({days} days); announced {m.announced or 'date not stated'}")
        return Verdict("DEPRECATED", WARN, m.shutdown, days,
                       f"deprecated; shuts down {m.shutdown} ({days} days), beyond the {horizon_days}-day window")
    if m.lifecycle == "active_window" and m.earliest is not None:
        days = (m.earliest - today).days
        if m.earliest <= today:
            return Verdict("WINDOW_OPEN", WARN, m.earliest, days,
                           f"provider's earliest retirement date ({m.earliest}) has passed: retirement may be "
                           "announced at any time (provider's minimum notice applies); nothing is announced yet")
        if m.earliest <= limit:
            return Verdict("WINDOW_SOON", INFO, m.earliest, days,
                           f"not announced; the provider lists it as not retired before {m.earliest} ({days} days)")
        return Verdict("OK", OK, m.earliest, days, f"active; not retired before {m.earliest}")
    if m.lifecycle == "floating_alias":
        return Verdict("FLOATING", WARN, None, None,
                       "name always points to the provider's latest model: the answering model can change "
                       "with no config change and no announced date")
    if m.lifecycle == "preview_no_date":
        return Verdict("PREVIEW", WARN, None, None,
                       f"preview model with a listed replacement ({m.replacement}) and no shutdown date")
    if m.lifecycle == "not_listed":
        return Verdict("NOT_LISTED", WARN, None, None, "not found on the provider's pages read; status not verified")
    if m.lifecycle == "no_schedule":
        return Verdict("NO_SCHEDULE", INFO, None, None,
                       "no retirement notice on the pages read; this provider publishes no schedule for it")
    if m.lifecycle == "unchecked":
        return Verdict("UNCHECKED", INFO, None, None, "in the registry but no provider page was checked")
    if m.lifecycle == "local":
        return Verdict("OK", OK, None, None, "runs locally; no provider retirement applies")
    return Verdict("OK", OK, None, None, "active; no retirement announced on the provider's page")


def suggestion(m: Model | None) -> str:
    if m is None or not m.replacement:
        return ""
    return m.replacement if m.replacement_stated else f"{m.replacement} (current model of the same line; not a stated replacement)"


def check_entries(entries, reg: Registry, today: dt.date, horizon_days: int):
    rows = []
    for e in entries:
        m = reg.lookup(e.model_id)
        v = classify(m, today, horizon_days)
        msg = v.message + (f". Note: {m.note}" if m is not None and m.note else "")
        sev = v.severity
        if not e.enabled and sev in (FAIL, WARN):
            sev = INFO   # disabled entries cannot break anything today; still reported
        rows.append({
            "model_id": e.model_id, "backend": e.backend, "enabled": e.enabled, "position": e.position,
            "owner": e.owner, "registry_key": m.key if m else "", "code": v.code, "severity": sev,
            "date": v.date.isoformat() if v.date else "", "days": v.days, "message": msg,
            "replacement": suggestion(m), "source": m.source_url if m else "",
        })
    return rows


def exit_code(rows) -> int:
    worst = max((RANK[r["severity"]] for r in rows), default=0)
    return 2 if worst >= 3 else 1 if worst == 2 else 0
