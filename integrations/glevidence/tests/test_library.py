"""glevidence pure functions, outside GenVM."""
import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import gle as G

ROOT = Path(__file__).resolve().parents[1]
JSON_A = b'{"b": 1.10, "a": [1, 2e3, -0.0], "t": "caf\\u00e9", "generationtime_ms": 0.031}'
JSON_B = b'{"generationtime_ms":0.07,"t":"caf\xc3\xa9","a":[1,2e3,-0.0],"b":1.10}'
HTML = (b"<!doctype html><html><head><title>t</title><meta name=x content=y></head><body>"
        b"<p>Status:&nbsp;<b>on   time</b></p><script>var nonce='a1b2';</script>"
        b"<div style='display:none'>hidden 123</div><p>Gate\xe2\x80\x8b 12</p></body></html>")


def fake(status=200, ctype="application/json", body=b"{}"):
    return lambda url, method: (status, ctype, body)


# ------------------------------------------------------------------ addresses

def test_cid_known_vector():
    # CIDv1 (raw, sha2-256, base32) of the 11 bytes "hello world", as `ipfs add --cid-version=1` reports it
    assert G.gle_cid(b"hello world") == "bafkreifzjut3te2nhyekklss27nh3k72ysco7y32koao5eei66wof36n5e"


def test_cid_embeds_sha256():
    b = os.urandom(300)
    raw = base64.b32decode(G.gle_cid(b)[1:].upper() + "=" * (-len(G.gle_cid(b)[1:]) % 8))
    assert raw[:4] == bytes([1, 0x55, 0x12, 0x20]) and raw[4:] == hashlib.sha256(b).digest()


def test_git_blob_equals_git(tmp_path):
    b = "evidence\nline two\n".encode()
    p = tmp_path / "f"
    p.write_bytes(b)
    r = subprocess.run(["git", "hash-object", str(p)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("git not available")
    assert G.gle_git_blob(b) == r.stdout.strip()


# ------------------------------------------------------------------ profiles

def test_profile_normalisation_and_id():
    assert G.gle_profile("auto") == {"profile": "auto"}
    a = G.gle_profile('{"profile":"json","drop":["z","a","z"]}')
    assert a == {"profile": "json", "drop": ["a", "z"]}
    assert G.gle_profile_id(a) == G.gle_profile_id({"drop": ["a", "z"], "profile": "json"})
    assert G.gle_profile_id(a) != G.gle_profile_id(G.gle_profile("json"))


@pytest.mark.parametrize("bad", ["fuzzy", {"profile": "auto", "x": 1}, {"profile": "raw", "drop": ["a"]},
                                 {"profile": "text", "strip": ["("]}, {"profile": "json", "keep": [""]},
                                 {"profile": "json", "drop": ["k"] * 17}, 5])
def test_bad_profiles_raise(bad):
    with pytest.raises(Exception):
        G.gle_profile(bad)


# ------------------------------------------------------------------ canonicalisation

def test_json_canonical_is_order_and_whitespace_free_and_keeps_numbers():
    p = {"profile": "json", "drop": ["generationtime_ms"]}
    fa, a, _ = G.gle_canonical(JSON_A, "application/json", p)
    fb, b, _ = G.gle_canonical(JSON_B, "application/json", p)
    assert fa == fb == "json" and a == b
    assert a == '{"a":[1,2e3,-0.0],"b":1.10,"t":"café"}'.encode()     # 1.10 stays 1.10, 2e3 stays 2e3


def test_json_keep_paths():
    body = b'{"x":{"y":[{"z":5},{"z":6}]},"w":1}'
    _, s, _ = G.gle_canonical(body, "", {"profile": "json", "keep": ["x.y.1.z", "w", "nope"]})
    assert json.loads(s) == {"w": 1, "x.y.1.z": 6}


def test_json_rejects_nan():
    with pytest.raises(ValueError):
        G.gle_canonical(b'{"a": NaN}', "", "json")


def test_auto_detects_formats():
    assert G.gle_canonical(b'[1, 2]', "text/plain")[0] == "json"
    assert G.gle_canonical(HTML, "text/html")[0] == "html"
    assert G.gle_canonical(b"plain words", "")[0] == "text"
    assert G.gle_canonical(b"{not json", "")[0] == "text"


def test_html_snapshot_is_visible_text_only():
    _, s, _ = G.gle_canonical(HTML, "text/html")
    t = s.decode()
    assert t == "Status: on time\nGate 12"
    assert "nonce" not in t and "hidden" not in t and "title" not in t


def test_text_canonical_line_ends_and_spaces():
    _, a, _ = G.gle_canonical(b"a  b\r\n\r\n\tc \n", "text/plain")
    _, b, _ = G.gle_canonical(b"a b\nc", "text/plain")
    assert a == b == b"a b\nc"


def test_strip_rules():
    body = b"fl=29f h=x ts=1733338.123 visit_scheme=https\nuag=Mozilla"
    _, s, _ = G.gle_canonical(body, "text/plain", {"profile": "text", "strip": [r"ts=\S+"]})
    assert b"ts=" not in s and b"fl=29f" in s


def test_raw_is_bytes_unchanged():
    assert G.gle_canonical(JSON_A, "application/json", "raw") == ("raw", JSON_A, False)


def test_truncation_on_character_boundary():
    body = ("é" * 40000).encode()
    fmt, s, cut = G.gle_canonical(body, "text/plain")
    assert cut and len(s) <= G.GLE_MAX_SNAPSHOT and s.decode("utf-8")


def test_canonical_is_deterministic_across_hash_seeds():
    code = ("import sys; sys.path.insert(0, %r); import gle, json; "
            "print(gle.gle_sha256(gle.gle_canonical(%r, 'text/html')[1]), "
            "gle.gle_sha256(gle.gle_canonical(%r, '', {'profile':'json','drop':['generationtime_ms']})[1]))"
            % (str(ROOT), HTML, JSON_A))
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONHASHSEED=str(s))).stdout for s in (0, 1, 7)}
    assert len(outs) == 1 and len(outs.pop().split()) == 2


def test_digits_view():
    assert G.gle_view(b"ts=17 h=a9", "digits") == b"ts=0 h=a0"
    assert G.gle_view(b"x1", "exact") == b"x1"
    with pytest.raises(ValueError):
        G.gle_view(b"", "loose")


# ------------------------------------------------------------------ capture and agreement

def cap(body=JSON_A, level="exact", profile="auto", status=200):
    return G.gle_capture("https://api.example.org/x", "GET", profile, level, fetch=fake(status, body=body))


def test_capture_is_self_consistent():
    r = cap()
    assert G.gle_consistent(r) and r["ok"] and r["view"] == r["sha256"]
    assert G.gle_snapshot_bytes(r) == G.gle_canonical(JSON_A, "application/json")[1]


def test_raw_capture_carries_base64():
    r = cap(profile="raw")
    assert "snapshot" not in r and base64.b64decode(r["snapshot_b64"]) == JSON_A and G.gle_consistent(r)


def test_agree_same_and_different():
    assert G.gle_agree(cap(), cap())
    assert not G.gle_agree(cap(), cap(b'{"b":1.11}'))


def test_canonicalisation_turns_a_split_into_agreement():
    p = {"profile": "json", "drop": ["generationtime_ms"]}
    assert not G.gle_agree(cap(JSON_A, profile="raw"), cap(JSON_B, profile="raw"))
    assert not G.gle_agree(cap(JSON_A, profile="json"), cap(JSON_B, profile="json"))   # generation time differs
    assert G.gle_agree(cap(JSON_A, profile=p), cap(JSON_B, profile=p))


def test_digits_level_agrees_on_numbers_only():
    a = cap(b"ts=1733338000.1 colo=LHR", "digits", "text")
    b = cap(b"ts=1733338002.9 colo=LHR", "digits", "text")
    c = cap(b"ts=1733338002.9 colo=AMS", "digits", "text")
    assert G.gle_agree(a, b) and not G.gle_agree(a, c)
    assert a["sha256"] != b["sha256"]          # the record still hashes the leader's exact snapshot


def test_lying_leader_is_rejected():
    honest = cap()
    for k, v in (("sha256", "0" * 64), ("cid", "bafkrei"), ("size", 1), ("view", "f" * 64), ("snapshot", "{}"),
                 ("profile_id", "x"), ("v", "other")):
        liar = dict(honest)
        liar[k] = v
        assert not G.gle_agree(liar, honest), k
    assert not G.gle_agree("not a dict", honest)


def test_level_and_profile_must_match():
    assert not G.gle_agree(cap(level="digits"), cap(level="exact"))
    assert not G.gle_agree(cap(profile="json"), cap(profile="auto"))


def test_failed_fetch_agrees_on_status_and_has_no_evidence():
    a, b = cap(status=429), cap(status=429)
    assert a["ok"] is False and a["sha256"] == "" and "snapshot" not in a
    assert G.gle_agree(a, b) and not G.gle_agree(a, cap(status=403)) and not G.gle_agree(a, cap())
    fake_ok = dict(a, snapshot="x")
    assert not G.gle_consistent(fake_ok)


def test_status_from_genvm_error_text():
    assert G.gle_status_of("WebpageLoadFailed {'status': 429, 'body': ...}") == 429
    assert G.gle_status_of("SENDING_REQUEST: connection refused") == 0


@pytest.mark.parametrize("url,method,level", [("http://a.b/", "GET", "exact"), ("https://a b/", "GET", "exact"),
                                              ("https://a.b/", "POST", "exact"), ("https://a.b/", "GET", "fuzzy")])
def test_bad_args(url, method, level):
    with pytest.raises(ValueError):
        G.gle_check_args(url, method, level)


# ------------------------------------------------------------------ records and verification

def test_record_drops_snapshot_and_verifies():
    r = cap()
    rec = G.gle_record(r, "2026-12-04T18:44:04Z")
    assert "snapshot" not in rec and rec["fetched_at"] == "2026-12-04T18:44:04Z"
    snap = G.gle_snapshot_bytes(r)
    assert G.gle_verify(rec, snap)["ok"] and G.gle_verify(rec, snap.decode())["reason"] == "MATCH"
    assert G.gle_verify(rec, snap + b" ")["reason"] == "SIZE_MISMATCH"
    flipped = snap.replace(b"1.10", b"1.11")
    assert G.gle_verify(rec, flipped)["reason"] == "HASH_MISMATCH"


def test_verify_raw_record_with_base64_text():
    r = cap(profile="raw")
    rec = G.gle_record(r, "t")
    assert G.gle_verify(rec, r["snapshot_b64"])["ok"]
    assert G.gle_verify(rec, "!!notbase64")["reason"] == "BAD_BASE64"


def test_verify_no_evidence():
    assert G.gle_verify(G.gle_record(cap(status=500), "t"), b"")["reason"] == "NO_EVIDENCE"


def test_vendored_glshield_matches_sibling():
    sib = ROOT.parent / "glshield" / "glshield.py"
    if not sib.exists():
        pytest.skip("glshield not next to glevidence")
    assert (ROOT / "vendor" / "glshield.py").read_bytes() == sib.read_bytes()
