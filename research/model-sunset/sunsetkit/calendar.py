"""Calendar of retirements that touch GenLayer configs: CSV rows and an RFC 5545 iCalendar file."""
from __future__ import annotations

import csv
import datetime as dt
import io

from .registry import Model

FETCHED = "2026-12-04"
CAL_FIELDS = ["date", "event", "model_key", "provider", "announced", "replacement", "used_in",
              "on_retirement", "source_id", "source_url", "fetched"]


def events(models: list[Model], used_in: dict[str, list[str]], today: dt.date, horizon: dt.date) -> list[dict]:
    """One row per dated event for every referenced model.

    SHUTDOWN          announced shutdown between today and the horizon
    ALREADY_RETIRED   shutdown date already passed while GenLayer configs still name the model
    EARLIEST_RETIREMENT  provider's 'not sooner than' date between today and the horizon (not an announcement)
    WINDOW_OPEN       that date has passed and nothing is announced yet
    """
    out = []
    for m in models:
        if m.key not in used_in:
            continue
        base = {"model_key": m.key, "provider": m.provider, "replacement": m.replacement,
                "used_in": ";".join(sorted(used_in[m.key])), "on_retirement": m.on_retirement,
                "source_id": m.source_id, "source_url": m.source_url, "fetched": FETCHED,
                "announced": m.announced.isoformat() if m.announced else ""}
        if m.shutdown:
            if m.shutdown <= today:
                out.append({**base, "date": m.shutdown.isoformat(), "event": "ALREADY_RETIRED"})
            elif m.shutdown <= horizon:
                out.append({**base, "date": m.shutdown.isoformat(), "event": "SHUTDOWN"})
        elif m.earliest:
            if m.earliest <= today:
                out.append({**base, "date": m.earliest.isoformat(), "event": "WINDOW_OPEN"})
            elif m.earliest <= horizon:
                out.append({**base, "date": m.earliest.isoformat(), "event": "EARLIEST_RETIREMENT"})
    out.sort(key=lambda r: (r["date"], r["model_key"]))
    return out


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CAL_FIELDS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in CAL_FIELDS})
    return buf.getvalue()


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    """RFC 5545 3.1: lines longer than 75 octets are folded with CRLF + one space."""
    b = line.encode("utf-8")
    if len(b) <= 75:
        return [line]
    parts, cur = [], b""
    limit = 75
    for ch in line:
        cb = ch.encode("utf-8")
        if len(cur) + len(cb) > limit:
            parts.append(cur.decode("utf-8"))
            cur, limit = b"", 74   # continuation lines start with a space
        cur += cb
    parts.append(cur.decode("utf-8"))
    return [parts[0]] + [" " + p for p in parts[1:]]


TITLES = {
    "SHUTDOWN": "{m} shuts down ({p})",
    "ALREADY_RETIRED": "{m} already retired ({p}) but still in GenLayer configs",
    "EARLIEST_RETIREMENT": "{m}: earliest possible retirement, not announced ({p})",
    "WINDOW_OPEN": "{m}: retirement may be announced any time ({p})",
}


def to_ics(rows: list[dict], stamp: str = "20261204T000000Z") -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//clarke-validator-kit//model-sunset//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:GenLayer model sunset calendar"]
    for r in rows:
        d = dt.date.fromisoformat(r["date"])
        desc = (f"Event: {r['event']}. Provider: {r['provider']}. "
                f"Announced: {r['announced'] or 'not announced'}. "
                f"Suggested replacement: {r['replacement'] or 'none listed'}. "
                f"On retirement requests: {r['on_retirement']}. Used in: {r['used_in']}. "
                f"Source {r['source_id']}: {r['source_url']} (read {r['fetched']}).")
        lines += ["BEGIN:VEVENT",
                  f"UID:{r['model_key']}-{r['event'].lower()}-{d:%Y%m%d}@model-sunset.clarke-validator-kit",
                  f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{d + dt.timedelta(days=1):%Y%m%d}",
                  "SUMMARY:" + _esc(TITLES[r["event"]].format(m=r["model_key"], p=r["provider"])),
                  "DESCRIPTION:" + _esc(desc),
                  f"URL:{r['source_url']}",
                  "TRANSP:TRANSPARENT",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    folded = [p for line in lines for p in _fold(line)]
    return "\r\n".join(folded) + "\r\n"
