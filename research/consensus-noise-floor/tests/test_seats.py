import hashlib
import json

from nf import seats as S


def line(**kw):
    return "NF-OUT " + json.dumps(kw, ensure_ascii=False)


def test_v1_full_line():
    r = S.parse_stdout(line(pid="T1", nonce="", role="leader", text="Paris"))
    assert r["text"] == "Paris" and r["sha256"] == hashlib.sha256(b"Paris").hexdigest() and not r["truncated"]


def test_v1_line_cut_by_stdout_cap_recovers_prefix():
    full = line(pid="L1", nonce="", role="leader", text='He said "hi"\nthen é ' + "x" * 6000)
    r = S.parse_stdout(full[:5000])
    assert r["truncated"] and r["sha256"] is None
    assert r["text"].startswith('He said "hi"\nthen é xx')


def test_v2_line_with_hash():
    t = "a" * 2500
    r = S.parse_stdout(line(pid="L1", nonce="", role="validator", len=len(t),
                            sha256=hashlib.sha256(t.encode()).hexdigest(), text=t[:2000]))
    assert r["truncated"] and r["len"] == 2500 and r["sha256"]


def test_no_line():
    assert S.parse_stdout("") is None and S.parse_stdout("other\n") is None


def mk(text, sha=True, truncated=False):
    return {"text": text, "sha256": hashlib.sha256(text.encode()).hexdigest() if sha else None,
            "truncated": truncated}


def test_compare_exact_and_undetermined():
    assert S.compare(mk("Paris"), mk("Paris")) is True
    assert S.compare(mk("Paris"), mk("Paris.")) is False
    a, b = mk("abc", sha=False, truncated=True), mk("abcdef")
    assert S.compare(a, b) is None                  # equal on the common prefix: unknown
    assert S.compare(mk("abx", sha=False, truncated=True), b) is False


def test_compare_normalized():
    assert S.compare(mk("Paris\n"), mk("Paris"), normalized=True) is True
    assert S.compare(mk("Paris\n"), mk("Paris"), normalized=False) is False


def test_first_divergence():
    assert S.first_divergence("the cat sat", "the cat ran") == (2, 8)
    assert S.first_divergence("same", "same") == (None, None)
    assert S.first_divergence("a b", "a b c") == (2, 3)


def test_model_labels():
    assert S.norm_model("policy:prd-glm-5.3") == "glm-5.3"
    assert S.norm_model("anthropic/claude-sonnet-5.5") == "anthropic/claude-sonnet-5.5"
