"""Job lifecycle: caller errors, deadline, reveal window, fallback, refunds and who gets paid."""
import pytest

from conftest import DEADLINE, ESCROW, SOURCE_URL, read, sha

ES = "faithful/direct-mode.es.md"


def expect(te, fragment):
    return te.vm.expect_revert(fragment)


# ---- create_job

@pytest.mark.parametrize("kw,fragment", [
    ({"value": 0}, "attach the GEN"),
    ({"lang": "xx"}, "target_lang must be one of"),
    ({"k": 0}, "k must be 1 to 12"),
    ({"k": 13}, "k must be 1 to 12"),
    ({"partial_bps": 4999}, "partial_bps must be 5000 to 10000"),
    ({"reveal_hours": 0}, "reveal_hours must be 1 to 720"),
    ({"deadline": "2026-12-01T00:00:00Z"}, "deadline must be in the future"),
    ({"deadline": "next week"}, "deadline must be an ISO 8601 time"),
])
def test_create_refuses_bad_terms(te, kw, fragment):
    with expect(te, fragment):
        te.create(**kw)


def test_create_refuses_a_bad_salt_hash_url_or_source_hash(te):
    te.as_(te.funder, ESCROW)
    with expect(te, "salt_hash must be a sha256"):
        te.c.create_job(SOURCE_URL, "0" * 64, "es", DEADLINE, 3, 7500, "abc", 48)
    with expect(te, "source_url must be an https URL"):
        te.c.create_job("http://example.org/a.md", "0" * 64, "es", DEADLINE, 3, 7500, "", 48)
    with expect(te, "source_sha256 must be a sha256"):
        te.c.create_job(SOURCE_URL, "abc", "es", DEADLINE, 3, 7500, "", 48)
    te.serve(SOURCE_URL, read("source/direct-mode.en.md"))
    with expect(te, "the source does not match source_sha256"):
        te.c.create_job(SOURCE_URL, "0" * 64, "es", DEADLINE, 3, 7500, "", 48)


def test_create_refuses_an_unreadable_source(te):
    te.serve(SOURCE_URL, "Not Found", status=404)
    te.as_(te.funder, ESCROW)
    with expect(te, "could not read the source (status 404)"):
        te.c.create_job(SOURCE_URL, sha("Not Found"), "es", DEADLINE, 3, 7500, "", 48)


def test_create_refuses_a_source_without_prose_or_with_a_huge_passage(te):
    with expect(te, "1 to 200 prose passages (has 0)"):
        te.create(source="# Only a heading\n")
    with expect(te, "split it below 4000"):
        te.create(source="# T\n\n" + "word " * 900 + "\n")


def test_create_stores_the_terms(te):
    jid = te.create(k=3)
    job = te.c.get_job(jid)
    assert jid == 1 and te.c.get_job_count() == 1
    assert job["status"] == "OPEN" and job["passages"] == 7 and job["k"] == 3 and job["amount"] == ESCROW
    assert job["salt_committed"] is True and job["deadline"] == DEADLINE and job["translator"] == ""


# ---- submit

def test_submit_refuses_wrong_hash_and_keeps_the_job_open(te):
    jid = te.create()
    url = "https://raw.githubusercontent.com/example/docs/1111111111111111111111111111111111111111/t.md"
    te.serve(url, read(ES))
    te.as_(te.translator)
    with expect(te, "the translation does not match translation_sha256"):
        te.c.submit(jid, url, "f" * 64)
    assert te.c.get_job(jid)["status"] == "OPEN"


def test_submit_refuses_an_unreadable_translation(te):
    jid = te.create()
    url = "https://raw.githubusercontent.com/example/docs/1111111111111111111111111111111111111111/missing.md"
    te.serve(url, "Not Found", status=404)
    te.as_(te.translator)
    with expect(te, "could not read the translation (status 404)"):
        te.c.submit(jid, url, sha("Not Found"))


def test_submit_refuses_after_the_deadline_and_twice(te):
    jid = te.create()
    te.at("2026-12-20T00:00:01Z")
    with expect(te, "has passed"):
        te.submit(jid, read(ES))
    te.at("2026-12-06T00:00:00Z")
    te.submit(jid, read(ES))
    with expect(te, "is SUBMITTED, not OPEN"):
        te.submit(jid, read(ES))
    with expect(te, "no job 9"):
        te.submit(9, read(ES))


def test_rejected_job_is_final(te):
    jid = te.create()
    te.submit(jid, read("faults/F09-number-changed.es.md"))
    with expect(te, "is REJECTED, not OPEN"):
        te.submit(jid, read(ES))
    with expect(te, "is REJECTED, not SUBMITTED"):
        te.evaluate(jid)


# ---- evaluate: salt, reveal window, fallback

def test_wrong_salt_is_refused(te):
    jid = te.create()
    te.submit(jid, read(ES))
    with expect(te, "salt does not match salt_hash"):
        te.evaluate(jid, salt="guess")


def test_without_the_salt_only_after_the_reveal_window_and_then_more_passages(te):
    jid = te.create(k=3, reveal_hours=48)
    text = read(ES)
    te.submit(jid, text)
    with expect(te, "only the salt can start evaluation before 2026-12-07T12:00:00Z"):
        te.evaluate(jid, salt="", who=te.outsider)
    te.at("2026-12-07T12:00:00Z")
    te.judge(text)
    r = te.evaluate(jid, salt="", who=te.outsider)
    assert r["sampled"] == 7 and r["status"] == "PASS"     # fallback: min(N, 12), not k = 3


def test_funder_reveal_uses_k(te):
    jid = te.create(k=3)
    text = read(ES)
    te.submit(jid, text)
    te.judge(text)
    r = te.evaluate(jid)
    assert r["sampled"] == 3 and len(te.c.get_job(jid)["sample"]) == 3


def test_job_without_salt_commitment(te):
    jid = te.create(salt="", k=2)
    text = read(ES)
    te.submit(jid, text)
    with expect(te, "has no salt_hash"):
        te.evaluate(jid, salt="anything")
    te.judge(text)
    assert te.evaluate(jid, salt="", who=te.outsider)["sampled"] == 2


def test_evaluate_twice_is_refused(te):
    jid = te.create()
    text = read(ES)
    te.submit(jid, text)
    te.judge(text)
    te.evaluate(jid)
    with expect(te, "is PASS, not SUBMITTED"):
        te.evaluate(jid)


# ---- deadline refund

def test_refund_expired(te):
    jid = te.create()
    with expect(te, "has not passed"):
        te.c.refund_expired(jid)
    te.at("2026-12-20T00:00:01Z")
    te.as_(te.outsider)
    assert te.c.refund_expired(jid) == "EXPIRED"
    assert te.payments == [(bytes(te.funder), ESCROW)]
    with expect(te, "is EXPIRED, not OPEN"):
        te.c.refund_expired(jid)


def test_a_submitted_job_does_not_expire(te):
    jid = te.create()
    te.submit(jid, read(ES))
    te.at("2026-12-21T00:00:00Z")
    with expect(te, "is SUBMITTED, not OPEN"):
        te.c.refund_expired(jid)


def test_payment_goes_to_the_address_that_submitted(te):
    jid = te.create()
    text = read(ES)
    te.submit(jid, text)
    te.judge(text)
    te.evaluate(jid, who=te.outsider)        # anyone may carry the salt; the translator is paid
    assert te.payments == [(bytes(te.translator), ESCROW)]
    assert te.c.get_job(jid)["translator"].lower() == "0x" + bytes(te.translator).hex()


def test_jobs_are_independent(te):
    a = te.create()
    b = te.create(lang="ja")
    te.submit(b, read("faithful/direct-mode.ja.md"), "ja.md")
    assert te.c.get_job(a)["status"] == "OPEN" and te.c.get_job(b)["status"] == "SUBMITTED"
    assert te.c.get_job_count() == 2
