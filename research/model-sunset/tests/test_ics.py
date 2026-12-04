import datetime as dt
import os
import re

from sunsetkit import calendar as cal
from sunsetkit.registry import Registry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICS = os.path.join(ROOT, "out", "calendar.ics")


def unfold(raw: str) -> list[str]:
    out = []
    for line in raw.split("\r\n"):
        if line.startswith(" ") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return [l for l in out if l]


def test_crlf_and_line_length():
    raw = open(ICS, "rb").read()
    assert raw.endswith(b"\r\n")
    assert b"\n" not in raw.replace(b"\r\n", b"")
    for line in raw.split(b"\r\n"):
        assert len(line) <= 75


def test_structure_and_required_props():
    lines = unfold(open(ICS, encoding="utf-8", newline="").read())
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert "VERSION:2.0" in lines and any(l.startswith("PRODID:") for l in lines)
    depth, uids, cur = 0, set(), None
    for l in lines:
        if l == "BEGIN:VEVENT":
            depth += 1
            cur = {}
        elif l == "END:VEVENT":
            depth -= 1
            for req in ("UID", "DTSTAMP", "DTSTART;VALUE=DATE", "DTEND;VALUE=DATE", "SUMMARY"):
                assert req in cur, req
            s = dt.datetime.strptime(cur["DTSTART;VALUE=DATE"], "%Y%m%d").date()
            e = dt.datetime.strptime(cur["DTEND;VALUE=DATE"], "%Y%m%d").date()
            assert e - s == dt.timedelta(days=1)
            assert re.fullmatch(r"\d{8}T\d{6}Z", cur["DTSTAMP"])
            assert cur["UID"] not in uids
            uids.add(cur["UID"])
            cur = None
        elif cur is not None:
            k, _, v = l.partition(":")
            cur[k] = v
        assert depth in (0, 1)
    assert depth == 0 and len(uids) == 9


def test_fold_roundtrip_and_escape():
    rows = [{"date": "2027-04-30", "event": "SHUTDOWN", "model_key": "m", "provider": "P; Q, R",
             "announced": "", "replacement": "é" * 60, "used_in": "a;b", "on_retirement": "reject",
             "source_id": "S01", "source_url": "https://x", "fetched": "2026-12-04"}]
    raw = cal.to_ics(rows)
    for line in raw.encode("utf-8").split(b"\r\n"):
        assert len(line) <= 75
    desc = [l for l in unfold(raw) if l.startswith("DESCRIPTION:")][0]
    assert r"P\; Q\, R" in desc and "é" * 60 in desc


def test_events_logic():
    reg = Registry()
    used = {"grok-3": {"x"}, "gpt-4o": {"x"}, "claude-haiku-4-5": {"x"}, "claude-sonnet-5-5": {"x"},
            "gpt-6.1-sol": {"x"}}
    today = dt.date(2026, 12, 4)
    ev = cal.events(reg.models, used, today, dt.date(2027, 6, 4))
    assert [(e["model_key"], e["event"]) for e in ev] == [
        ("grok-3", "ALREADY_RETIRED"), ("claude-haiku-4-5", "WINDOW_OPEN"), ("gpt-4o", "SHUTDOWN")]
    ev = cal.events(reg.models, used, today, dt.date(2028, 6, 4))
    assert ("claude-sonnet-5-5", "EARLIEST_RETIREMENT") in [(e["model_key"], e["event"]) for e in ev]
    assert cal.events(reg.models, {}, today, dt.date(2028, 6, 4)) == []
