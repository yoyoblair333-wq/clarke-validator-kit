"""The contract library outside GenVM: dates, the pinned list, the seat draw, parsers, the walk, the vote."""
import collections
import hashlib
import json
from pathlib import Path

import pytest

from gms.lib import gms

ROOT = Path(__file__).resolve().parents[1]
CUT = "2025-07-01T04:59:59Z"


def test_vendored_libraries_are_byte_identical():
    for name, src in (("glshield.py", "../glshield/glshield.py"), ("glevidence.py", "../glevidence/glevidence.py")):
        assert (ROOT / "vendor" / name).read_bytes() == (ROOT / src).read_bytes()


def test_cutoff_is_end_of_deadline_day_in_est():
    assert gms.gms_cutoff("2025-06-30") == CUT
    assert gms.gms_cutoff("2024-12-31") == "2025-01-01T04:59:59Z"
    assert gms.gms_day_end(2025, 6, 30) == CUT and gms.gms_day_end(2025, 7, 1) > CUT


def test_iso_normalisation():
    assert gms.gms_iso("2025-06-23T00:30Z") == "2025-06-23T00:30:00Z"
    assert gms.gms_iso("2025-06-23T00:30:05.123Z") == "2025-06-23T00:30:05Z"
    assert gms.gms_iso("June 23") == ""


def src(cut=CUT):
    rv = gms.gms_rvstart(cut)
    return [{"ch": "wikipedia", "url": "https://en.wikipedia.org/w/api.php?action=query&rvdir=older&%s&titles=T" % rv},
            {"ch": "wikidata", "url": "https://www.wikidata.org/w/api.php?action=query&rvdir=older&%s&titles=Q1" % rv},
            {"ch": "wikinews", "url": "https://en.wikinews.org/w/api.php?action=query&gsrsearch=x"}]


def test_pinned_list_checks():
    assert gms.gms_check_sources(src(), CUT) == ["wikipedia", "wikidata", "wikinews"]
    bad = src()
    bad[0]["url"] = "https://evil.example/w/api.php?rvdir=older&" + gms.gms_rvstart(CUT)
    with pytest.raises(ValueError):
        gms.gms_check_sources(bad, CUT)
    with pytest.raises(ValueError):                       # revision not as of this cutoff
        gms.gms_check_sources(src("2026-01-01T04:59:59Z"), CUT)
    with pytest.raises(ValueError):
        gms.gms_check_sources(src() + [src()[0]], CUT)    # duplicate channel


def test_order_is_seeded_per_seat_and_single_arm_is_wikipedia():
    ch = ["wikipedia", "wikidata", "wikinews"]
    a = gms.gms_order("k01", "multi", "00" * 16, ch)
    assert sorted(a) == sorted(ch) and a == gms.gms_order("k01", "multi", "00" * 16, ch)
    assert gms.gms_order("k01", "single", "ab" * 16, ch) == ["wikipedia"]
    first = collections.Counter(gms.gms_order("k01", "multi", hashlib.sha256(str(i).encode()).hexdigest()[:32], ch)[0]
                                for i in range(3000))
    assert all(900 <= first[c] <= 1100 for c in ch), first


def test_wikitext_plain():
    w = ("{{Infobox election|winner=X}}'''Alpha''' won the [[Beta (city)|Beta]] race.<ref>{{cite web|url=x}}</ref>"
         " See [[Gamma]].\n== Result ==\n[[File:A.jpg|thumb|cap [[x]]]]\n{| class=t\n| 1 || 2\n|}\nDone.")
    t = gms.gms_wikitext_plain(w)
    assert "Alpha won the Beta race." in t and "See Gamma." in t and "Result" in t and "Done." in t
    for junk in ("Infobox", "cite web", "File:", "class=t", "<ref"):
        assert junk not in t


def rev(ts, content, title="T", missing=False):
    if missing:
        return json.dumps({"query": {"pages": [{"title": title, "missing": True}]}}).encode()
    return json.dumps({"query": {"pages": [{"title": title, "revisions": [
        {"revid": 7, "timestamp": ts, "slots": {"main": {"content": content}}}]}]}}).encode()


def test_wikipedia_parser_and_date_filter():
    body = rev("2025-06-30T12:00:00Z", "The Riverside marathon was held on 5 May 2025 in Riverside. " * 3)
    head, text, ts, meta = gms.gms_parse_wikipedia(body, CUT)
    assert ts == ["2025-06-30T12:00:00Z"] and meta["revid"] == 7 and "revision 7" in head
    for b, code in ((rev("2025-07-01T05:00:00Z", "x" * 200), "AFTER_CUTOFF"), (rev("", "", missing=True), "NO_REVISION"),
                    (rev("2025-06-01T00:00:00Z", "#REDIRECT [[Other]]"), "REDIRECT"), (b"<html>", "UNPARSEABLE")):
        with pytest.raises(gms.GmsFail) as e:
            gms.gms_parse_wikipedia(b, CUT)
        assert e.value.code == code


def test_wikinews_published_date_filter():
    def page(i, title, date):
        return {"index": i, "ns": 0, "title": title, "revisions": [{"timestamp": "2026-01-01T00:00:00Z", "slots": {
            "main": {"content": "{{date|%s}}\nThe council voted on the plan. %s" % (date, "More text. " * 5)}}}]}
    body = json.dumps({"query": {"pages": [page(1, "Late", "July 1, 2025"), page(2, "On time", "Monday, June 30, 2025"),
                                           page(3, "No date", "soon")]}}).encode()
    head, text, ts, meta = gms.gms_parse_wikinews(body, CUT)
    assert meta["articles"] == 1 and "On time" in text and "Late" not in text and ts == [CUT]
    with pytest.raises(gms.GmsFail):
        gms.gms_parse_wikinews(json.dumps({"batchcomplete": True}).encode(), CUT)


def test_espn_parser_keeps_completed_events_before_cutoff():
    ev = lambda d, done: {"date": d, "name": "A at B", "status": {"type": {"completed": done, "description": "Final"}},  # noqa: E731
                          "competitions": [{"competitors": [{"team": {"displayName": "A"}, "score": "103", "winner": True},
                                                            {"team": {"displayName": "B"}, "score": "91"}],
                                            "notes": [{"headline": "NBA Finals - Game 7"}], "series": {"summary": "A wins series 4-3"}}]}
    body = json.dumps({"events": [ev("2025-06-23T00:30Z", True), ev("2025-07-02T00:30Z", True), ev("2025-06-24T00:30Z", False)]}).encode()
    head, text, ts, meta = gms.gms_parse_espn(body, CUT)
    assert meta["events"] == 1 and "A 103 (winner)" in text and "A wins series 4-3" in text


def entity():
    return {"type": "item", "id": "Q9", "labels": {"en": {"value": "2025 conclave"}},
            "descriptions": {"en": {"value": "papal election"}},
            "claims": {"P1346": [{"mainsnak": {"snaktype": "value", "datatype": "wikibase-item",
                                               "datavalue": {"type": "wikibase-entityid", "value": {"id": "Q5"}}},
                                  "qualifiers": {"P585": [{"datavalue": {"type": "time", "value": {"time": "+2025-05-08T00:00:00Z", "precision": 11}}}]}}],
                       "P345": [{"mainsnak": {"snaktype": "value", "datatype": "external-id", "datavalue": {"type": "string", "value": "tt1"}}}]}}


def test_wikidata_render_uses_labels_and_skips_identifiers():
    ent = entity()
    assert gms.gms_wikidata_ids(ent) == ["P1346", "P585", "Q5"]
    head, text, ts, _ = gms.gms_render_wikidata(ent, {"revid": 3, "ts": "2025-06-01T00:00:00Z"},
                                                {"P1346": "winner", "P585": "point in time", "Q5": "Leo XIV"}, CUT)
    assert "winner: Leo XIV (point in time 2025-05-08)" in text and "tt1" not in text


class Web:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url):
        self.calls.append(url)
        for k, v in self.pages.items():
            if k in url:
                return v
        return 404, "", b""


def fake_ask(answers):
    def ask(task, text):
        for k, out in answers.items():
            if k in text:
                if out == "ERR":
                    return {"status": "INVALID_OUTPUT", "answer": {}, "digest": "d"}
                return {"status": "OK", "answer": {"outcome": out, "basis": "EXPLICIT"}, "digest": "d"}
        return {"status": "OK", "answer": {"outcome": "UNKNOWN", "basis": "NONE"}, "digest": "d"}
    return ask


GOOD = rev("2025-06-30T00:00:00Z", "WIKIPEDIA TEXT. The race took place in May 2025. " * 4)


def nonce_with_first(first, ch=("wikipedia", "wikidata", "wikinews")):
    for i in range(500):
        n = hashlib.sha256(str(i).encode()).hexdigest()[:32]
        if gms.gms_order("q-1", "multi", n, list(ch))[0] == first:
            return n


def test_seat_falls_through_failed_and_unknown_sources():
    n = nonce_with_first("wikinews")
    web = Web({"titles=T": (200, "", GOOD), "titles=Q1": (429, "", b""), "wikinews": (200, "", b'{"batchcomplete":true}')})
    r = gms.gms_seat("q-1", "multi", src(), CUT, "task", "race May", n, web, fake_ask({"WIKIPEDIA TEXT": "YES"}))
    assert r["status"] == "OK" and r["outcome"] == "YES" and r["source"] == "wikipedia"
    assert [a["ch"] for a in r["trail"]] == r["order"][:len(r["trail"])] and r["model_calls"] == 1
    assert all("fail" in a for a in r["trail"][:-1])
    assert gms.gms_leader_ok(r, "q-1", "multi", src(), CUT)


def test_unknown_answer_is_a_failed_source_and_exhaustion_is_no_evidence():
    web = Web({"titles=T": (200, "", GOOD), "titles=Q1": (500, "", b""), "wikinews": (200, "", b"{}")})
    r = gms.gms_seat("q-1", "multi", src(), CUT, "t", "q", "ab" * 16, web, fake_ask({}))
    assert r["status"] == "NO_EVIDENCE" and r["model_calls"] == 1
    assert [a.get("fail") for a in r["trail"] if a["ch"] == "wikipedia"] == ["MODEL_UNKNOWN"]
    assert not gms.gms_agree(r, r, "q-1", "multi", src(), CUT)


def test_single_arm_reads_only_wikipedia():
    web = Web({"titles=T": (429, "", b"")})
    r = gms.gms_seat("q-1", "single", src(), CUT, "t", "q", "cd" * 16, web, fake_ask({}))
    assert r["status"] == "NO_EVIDENCE" and r["order"] == ["wikipedia"] and r["model_calls"] == 0
    assert all("titles=T" in u for u in web.calls)


def leader():
    web = Web({"titles=T": (200, "", GOOD)})
    return gms.gms_seat("q-1", "single", src(), CUT, "t", "q", "ef" * 16, web, fake_ask({"WIKIPEDIA TEXT": "NO"}))


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(evidence=r["evidence"] + " tampered"),
    lambda r: r.update(ts=["2025-07-02T00:00:00Z"]),
    lambda r: r.update(ts=[]),
    lambda r: r.update(nonce="zz"),
    lambda r: r.update(source="wikidata"),
    lambda r: r.update(cutoff="2026-01-01T04:59:59Z"),
    lambda r: r.update(outcome="UNKNOWN"),
    lambda r: r["trail"].insert(0, {"ch": "wikidata", "fail": "HTTP_429"}),
])
def test_validator_rejects_inconsistent_leaders(mutate):
    r = leader()
    assert gms.gms_leader_ok(r, "q-1", "single", src(), CUT)
    mutate(r)
    assert not gms.gms_leader_ok(r, "q-1", "single", src(), CUT)


def test_multi_arm_leader_cannot_change_its_nonce_after_the_walk():
    n = nonce_with_first("wikinews")
    web = Web({"titles=T": (200, "", GOOD), "titles=Q1": (429, "", b""), "wikinews": (200, "", b"{}")})
    r = gms.gms_seat("q-1", "multi", src(), CUT, "t", "q", n, web, fake_ask({"WIKIPEDIA TEXT": "YES"}))
    assert gms.gms_leader_ok(r, "q-1", "multi", src(), CUT)
    other = next(x for x in (hashlib.sha256(str(i).encode()).hexdigest()[:32] for i in range(500, 900))
                 if gms.gms_order("q-1", "multi", x, ["wikipedia", "wikidata", "wikinews"]) != r["order"])
    assert not gms.gms_leader_ok(dict(r, nonce=other), "q-1", "multi", src(), CUT)


def test_agreement_needs_the_same_decisive_outcome():
    r = leader()
    assert gms.gms_agree(r, dict(r), "q-1", "single", src(), CUT)
    assert not gms.gms_agree(r, dict(r, outcome="YES"), "q-1", "single", src(), CUT)
    assert not gms.gms_agree(r, {"status": "NO_EVIDENCE"}, "q-1", "single", src(), CUT)


def test_pinned_sources_file():
    d = json.load(open(ROOT / "data" / "sources.json"))
    m = d["markets"]
    assert len(m) == 38 and sum(1 for v in m.values() if v["cls"] != "clean") == 13
    for qid, v in m.items():
        assert gms.gms_check_sources(v["sources"], v["cutoff"])[0] == "wikipedia"
        assert v["cutoff"] == gms.gms_cutoff(v["deadline"])
    for p, h in d["inputs_sha256"].items():
        assert hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h
