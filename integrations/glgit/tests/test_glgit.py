"""glgit tests: pure parsers and the HTTP classifier on real GitHub answers (captured 4 Dec 2026
through a studionet contract; the two large API bodies are trimmed to the fields that matter),
and the RepoFacts example contract in genlayer-test direct mode (GenVM v0.2.16 SDK), GitHub mocked."""
import hashlib, json, re, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "repo_facts.py")
NOW = "2026-12-04T02:00:00Z"

O, R = "octocat", "hello-world"
SHA = "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d"
NOSHA = "0000000000000000000000000000000000000001"

# ---- real answers (4 Dec 2026)
COMMIT = json.loads('{"sha":"7fd1a60b01f91b314f59955a4e4d4e80d8edf11d","node_id":"MDY6Q29tbWl0MTI5NjI2OTo3ZmQxYTYwYjAxZjkxYjMxNGY1OTk1NWE0ZTRkNGU4MGQ4ZWRmMTFk",'
                    '"author":{"name":"The Octocat","email":"octocat@nowhere.com","date":"2012-03-06T23:06:50Z"},"committer":{"name":"The Octocat","email":"octocat@nowhere.com","date":"2012-03-06T23:06:50Z"},'
                    '"tree":{"sha":"b4eecafa9be2f2006ce1b709d6857b07069b4608"},"message":"Merge pull request #6 from Spaceghost/patch-1\\n\\nNew line at end of file.",'
                    '"parents":[{"sha":"553c2077f0edc3d5dc5d17262f6aa498e69d6f8e"},{"sha":"762941318ee16e59dabbacb1b4049eec22f0d303"}],"verification":{"verified":false,"reason":"unsigned"}}')
API_404 = '{"message":"Not Found","documentation_url":"https://docs.github.com/rest/git/commits#get-a-commit-object","status":"404"}'
API_LIMIT = ('{"message":"API rate limit exceeded for 203.0.113.7. (But here\'s the good news: Authenticated requests get a higher rate limit. '
             'Check out the documentation for more details.)","documentation_url":"https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting"}')
PATCH = (b"From 762941318ee16e59dabbacb1b4049eec22f0d303 Mon Sep 17 00:00:00 2001\nFrom: Johnneylee Jack Rollins <Johnneylee.rollins@gmail.com>\n"
         b"Date: Tue, 13 Sep 2011 21:42:41 -0700\nSubject: [PATCH] New line at end of file. --Signed off by Spaceghost\n\n---\n README | 2 +-\n")
README = b"Hello World!\n"
RAW_404 = b"404: Not Found"
WEB_404 = b"Not Found"
PR_MERGED = {"number": 6, "state": "closed", "title": "New line at end of file.", "merged": True, "merged_at": "2012-03-06T23:06:50Z",
             "merge_commit_sha": "ca63dc8d9a40887bda7b670c5ce947b84e600de7", "comments": 13, "updated_at": "2025-01-01T00:00:00Z",
             "base": {"ref": "master", "repo": {"full_name": "octocat/Hello-World"}}}
PR_CLOSED = {"number": 1, "state": "closed", "title": "Edited README via GitHub", "merged": False, "merged_at": None,
             "merge_commit_sha": "f13731c44acf96f2e5d6f0080f54e09215e36248", "comments": 30,
             "base": {"ref": "master", "repo": {"full_name": "octocat/Hello-World"}}}
RELEASE = {"tag_name": "v0.3.0-rc7", "name": "v0.3.0-rc7", "draft": False, "prerelease": False, "created_at": "2026-06-18T13:18:35Z",
           "published_at": "2026-06-19T12:26:42Z", "assets": [{"name": "genvm-linux-amd64.tar.xz", "state": "uploaded", "download_count": 412}]}

U_COMMIT = f"https://api.github.com/repos/{O}/{R}/git/commits/"
U_PATCH = f"https://github.com/{O}/{R}/commit/"
U_RAW = f"https://raw.githubusercontent.com/{O}/{R}/{SHA}/"
U_PR = f"https://api.github.com/repos/{O}/{R}/pulls/"
U_REL = "https://api.github.com/repos/genlayerlabs/genvm/releases/"
LIMIT_HEADERS = {"x-ratelimit-limit": "60", "x-ratelimit-remaining": "0", "x-ratelimit-reset": "1796352596"}


def _module():
    src = (ROOT / "contracts" / "repo_facts.py").read_text()
    head = src.split("class RepoFacts(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("gg")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "glgit", "exec"), m.__dict__)
    return m


M = _module()


def mock(vm, url, body, status=200, headers=None):
    if isinstance(body, (dict, list)):
        body = json.dumps(body)
    h = {"content-type": b"application/json"}
    h.update({k: v.encode() for k, v in (headers or {}).items()})
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": h, "body": body if isinstance(body, bytes) else body.encode()}})


def limited(vm, url):
    mock(vm, url, API_LIMIT, status=403, headers=LIMIT_HEADERS)


@pytest.fixture
def rf(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


# ------------------------------------------------------------------ pure helpers

class TestClassify:
    def test_ok_and_clean_404(self):
        assert M.gg_classify(200, {}, b"{}", True) == "ok"
        assert M.gg_classify(404, {}, API_404.encode(), True) == "missing"
        assert M.gg_classify(404, {}, RAW_404, False) == "missing"
        assert M.gg_classify(404, {}, WEB_404, False) == "missing"

    @pytest.mark.parametrize("status,headers,body", [
        (403, LIMIT_HEADERS, API_LIMIT), (403, {}, API_LIMIT), (429, {}, "Too Many Requests"),
        (403, {"Retry-After": "60"}, '{"message":"You have exceeded a secondary rate limit."}'),
        (403, {"X-RateLimit-Remaining": b"0"}, "{}"),            # header case and bytes values
    ])
    def test_rate_limits_are_limited_never_missing(self, status, headers, body):
        assert M.gg_classify(status, headers, body.encode(), True) == "limited"

    @pytest.mark.parametrize("status,body,api", [
        (404, b"<html><body>404 page from a proxy</body></html>", True),      # not GitHub's JSON
        (404, b'{"message":"Something else"}', True),
        (404, b"<!DOCTYPE html><title>Page not found</title>" + b"x" * 300, False),
        (500, b"oops", True), (502, b"", False), (301, b"", True), (403, b'{"message":"Repository access blocked"}', True),
        (451, b"{}", True), (204, b"", True),
    ])
    def test_everything_else_is_error(self, status, body, api):
        assert M.gg_classify(status, {}, body, api) == "error"


class TestParsers:
    def test_real_commit(self):
        assert M.gg_parse_commit(COMMIT, SHA) is True

    @pytest.mark.parametrize("data", [None, {}, [], "x", {"sha": SHA}, {"sha": SHA, "tree": {"sha": "short"}},
                                      {"sha": NOSHA, "tree": {"sha": "b4eecafa9be2f2006ce1b709d6857b07069b4608"}}])
    def test_bad_commit_payloads(self, data):
        assert M.gg_parse_commit(data, SHA) is None

    def test_file_hashes_match_git(self):
        h = M.gg_hash_bytes(README)
        assert h == {"found": True, "size": 13,
                     "sha256": "03ba204e50d126e4674c005e04d82e84c21366780af1f43bd54a37816b6ab340",
                     "git_blob_sha1": "980a0d5f19a64b4b30a87d4206aade58726b60e3"}   # the blob id in the real patch: "index c57eff55e..980a0d5f1"
        assert M.gg_hash_bytes(b"")["git_blob_sha1"] == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"   # git's well-known empty blob

    def test_real_merged_pr(self):
        assert M.gg_parse_pr(PR_MERGED, O, R, 6) == {"found": True, "merged": True, "merged_at": "2012-03-06T23:06:50Z",
                                                     "merge_commit_sha": "ca63dc8d9a40887bda7b670c5ce947b84e600de7"}

    def test_unmerged_pr_drops_the_moving_test_merge_commit(self):
        assert M.gg_parse_pr(PR_CLOSED, O, R, 1) == {"found": True, "merged": False, "merged_at": "", "merge_commit_sha": ""}
        again = dict(PR_CLOSED, merge_commit_sha="1111111111111111111111111111111111111111", state="open", comments=31)
        assert M.gg_parse_pr(again, O, R, 1) == M.gg_parse_pr(PR_CLOSED, O, R, 1)

    def test_volatile_pr_fields_do_not_change_the_result(self):
        later = dict(PR_MERGED, comments=99, updated_at="2027-01-01T00:00:00Z", title="renamed")
        assert M.gg_parse_pr(later, O, R, 6) == M.gg_parse_pr(PR_MERGED, O, R, 6)

    @pytest.mark.parametrize("change", [
        {"number": 7}, {"base": {"repo": {"full_name": "someone/else"}}}, {"merged": "true"}, {"merged": None},
        {"merged_at": None}, {"merged_at": "yesterday"}, {"merge_commit_sha": None}, {"merge_commit_sha": "abc"},
        {"merged": False},                                   # merged false but a merge time present: inconsistent
    ])
    def test_inconsistent_pr_payloads(self, change):
        assert M.gg_parse_pr(dict(PR_MERGED, **change), O, R, 6) is None

    def test_pr_garbage(self):
        for junk in (None, [], "x", {}, {"number": 6}):
            assert M.gg_parse_pr(junk, O, R, 6) is None

    def test_real_release(self):
        want = {"found": True, "tag": "v0.3.0-rc7", "published_at": "2026-06-19T12:26:42Z", "prerelease": False}
        assert M.gg_parse_release(RELEASE, "v0.3.0-rc7") == want
        assert M.gg_parse_release(RELEASE, None) == want
        more_downloads = json.loads(json.dumps(RELEASE)); more_downloads["assets"][0]["download_count"] = 9999
        assert M.gg_parse_release(more_downloads, None) == want

    @pytest.mark.parametrize("change", [{"draft": True}, {"draft": None}, {"published_at": None}, {"published_at": "soon"},
                                        {"tag_name": "v9"}, {"tag_name": None}, {"prerelease": "no"}])
    def test_bad_release_payloads(self, change):
        assert M.gg_parse_release(dict(RELEASE, **change), "v0.3.0-rc7") is None

    def test_release_garbage(self):
        for junk in (None, [], "x", {}):
            assert M.gg_parse_release(junk, None) is None

    def test_names_are_case_insensitive(self):
        assert M.gg_repo("OctoCat", "Hello-World") == (O, R)
        assert M.gg_sha(SHA.upper()) == SHA


# ------------------------------------------------------------------ contract: commits

class TestCommit:
    def test_found_and_stored(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + SHA, COMMIT)
        assert rf.record_commit("octocat", "Hello-World", SHA) == {"found": True}
        assert rf.fact("commit", f"{O}/{R}@{SHA}") == {"found": True}
        assert direct_vm.run_validator() is True

    def test_clean_404_is_not_found_and_not_stored(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + NOSHA, API_404, status=404)
        assert rf.record_commit(O, R, NOSHA) == {"found": False}
        assert rf.fact("commit", f"{O}/{R}@{NOSHA}") == {}
        assert direct_vm.run_validator() is True

    def test_api_rate_limited_falls_back_to_github_com(self, rf, direct_vm):
        limited(direct_vm, U_COMMIT + SHA)
        mock(direct_vm, U_PATCH + SHA + ".patch", PATCH)
        assert rf.record_commit(O, R, SHA) == {"found": True}

    def test_fallback_can_also_say_not_found(self, rf, direct_vm):
        limited(direct_vm, U_COMMIT + NOSHA)
        mock(direct_vm, U_PATCH + NOSHA + ".patch", WEB_404, status=404)
        assert rf.record_commit(O, R, NOSHA) == {"found": False}

    def test_validator_on_the_fallback_agrees_with_leader_on_the_api(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + SHA, COMMIT)
        rf.record_commit(O, R, SHA)
        direct_vm.clear_mocks()
        limited(direct_vm, U_COMMIT + SHA)
        mock(direct_vm, U_PATCH + SHA + ".patch", PATCH)
        assert direct_vm.run_validator() is True

    def test_everything_rate_limited_is_unknown_never_not_found(self, rf, direct_vm):
        limited(direct_vm, U_COMMIT + SHA)
        mock(direct_vm, U_PATCH + SHA + ".patch", "Too many requests", status=429)
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_commit(O, R, SHA)
        assert rf.fact("commit", f"{O}/{R}@{SHA}") == {}

    def test_rate_limited_validator_does_not_confirm_a_not_found(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + NOSHA, API_404, status=404)
        rf.record_commit(O, R, NOSHA)
        direct_vm.clear_mocks()
        limited(direct_vm, U_COMMIT + NOSHA)
        mock(direct_vm, U_PATCH + NOSHA + ".patch", "", status=503)
        assert direct_vm.run_validator() is False

    def test_validator_that_sees_the_commit_rejects_a_not_found(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + SHA, API_404, status=404)        # a leader claiming it is missing
        rf.record_commit(O, R, SHA)
        direct_vm.clear_mocks()
        mock(direct_vm, U_COMMIT + SHA, COMMIT)
        assert direct_vm.run_validator() is False

    def test_wrong_commit_in_answer_is_unknown(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + NOSHA, COMMIT)                   # API answers with a different commit
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_commit(O, R, NOSHA)

    def test_html_404_from_a_proxy_is_unknown(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + SHA, "<html>404</html>", status=404)
        mock(direct_vm, U_PATCH + SHA + ".patch", "<html>" + "x" * 500 + "</html>", status=404)
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_commit(O, R, SHA)

    def test_stored_commit_needs_no_web(self, rf, direct_vm):
        mock(direct_vm, U_COMMIT + SHA, COMMIT)
        rf.record_commit(O, R, SHA)
        direct_vm.clear_mocks()
        assert rf.record_commit("OCTOCAT", "HELLO-WORLD", SHA.upper()) == {"found": True}

    @pytest.mark.parametrize("o,r,s,msg", [(O, R, "7fd1a60", "full 40-character"), (O, R, "g" * 40, "full 40-character"),
                                           ("octo/cat", R, SHA, "owner is not"), ("-octocat", R, SHA, "owner is not"),
                                           (O, "hello world", SHA, "repo is not"), (O, "../x", SHA, "repo is not"), (O, "", SHA, "repo is not")])
    def test_bad_inputs(self, rf, direct_vm, o, r, s, msg):
        with direct_vm.expect_revert(msg):
            rf.record_commit(o, r, s)


# ------------------------------------------------------------------ contract: file hash

class TestFile:
    def test_hash_recorded(self, rf, direct_vm):
        mock(direct_vm, U_RAW + "README", README)
        f = rf.record_file(O, R, SHA, "README")
        assert f["sha256"] == hashlib.sha256(README).hexdigest() and f["size"] == 13
        assert f["git_blob_sha1"] == "980a0d5f19a64b4b30a87d4206aade58726b60e3"
        assert rf.file_matches(O, R, SHA, "README", f["sha256"].upper()) is True
        assert rf.file_matches(O, R, SHA, "README", "00" * 32) is False
        assert direct_vm.run_validator() is True

    def test_binary_file(self, rf, direct_vm):
        blob = bytes(range(256)) * 4
        mock(direct_vm, U_RAW + "bin/data.bin", blob)
        assert rf.record_file(O, R, SHA, "bin/data.bin")["sha256"] == hashlib.sha256(blob).hexdigest()

    def test_missing_file_is_not_found_and_not_stored(self, rf, direct_vm):
        mock(direct_vm, U_RAW + "NOPE", RAW_404, status=404)
        assert rf.record_file(O, R, SHA, "NOPE") == {"found": False}
        assert rf.file_matches(O, R, SHA, "NOPE", "00" * 32) is False

    def test_validator_seeing_other_bytes_rejects(self, rf, direct_vm):
        mock(direct_vm, U_RAW + "README", README)
        rf.record_file(O, R, SHA, "README")
        direct_vm.clear_mocks()
        mock(direct_vm, U_RAW + "README", b"Hello World!")           # one byte shorter
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("status,body", [(429, b"rate limited"), (503, b""), (200, b"x" * 1_000_001)])
    def test_outage_or_oversize_is_unknown(self, rf, direct_vm, status, body):
        mock(direct_vm, U_RAW + "README", body, status=status)
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_file(O, R, SHA, "README")

    @pytest.mark.parametrize("p", ["../secrets", "/etc/passwd", "a//b", "a/./b", "a b", "x?y=1", "x#frag", "", "a/"])
    def test_bad_paths(self, rf, direct_vm, p):
        with direct_vm.expect_revert("plain relative file path"):
            rf.record_file(O, R, SHA, p)


# ------------------------------------------------------------------ contract: pull requests

class TestPullRequest:
    def test_merged_pr_stored_once(self, rf, direct_vm):
        mock(direct_vm, U_PR + "6", PR_MERGED)
        p = rf.record_pr(O, R, 6)
        assert p["merged"] is True and p["merged_at"] == "2012-03-06T23:06:50Z"
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        assert rf.record_pr(O, R, 6) == p                             # storage, no web
        assert rf.fact("pr", f"{O}/{R}#6") == p

    def test_unmerged_pr_is_answered_but_not_stored(self, rf, direct_vm):
        mock(direct_vm, U_PR + "1", PR_CLOSED)
        assert rf.record_pr(O, R, 1)["merged"] is False
        assert rf.fact("pr", f"{O}/{R}#1") == {}
        direct_vm.clear_mocks()
        mock(direct_vm, U_PR + "1", dict(PR_CLOSED, merged=True, merged_at="2026-12-04T01:00:00Z"))
        assert rf.record_pr(O, R, 1)["merged"] is True                # read again, now merged
        assert rf.fact("pr", f"{O}/{R}#1")["merged_at"] == "2026-12-04T01:00:00Z"

    def test_validators_agree_despite_volatile_fields(self, rf, direct_vm):
        mock(direct_vm, U_PR + "1", PR_CLOSED)
        rf.record_pr(O, R, 1)
        direct_vm.clear_mocks()
        mock(direct_vm, U_PR + "1", dict(PR_CLOSED, comments=31, merge_commit_sha="2" * 40))
        assert direct_vm.run_validator() is True

    def test_validator_seeing_merge_rejects_not_merged(self, rf, direct_vm):
        mock(direct_vm, U_PR + "6", dict(PR_MERGED, merged=False, merged_at=None))
        rf.record_pr(O, R, 6)
        direct_vm.clear_mocks()
        mock(direct_vm, U_PR + "6", PR_MERGED)
        assert direct_vm.run_validator() is False

    def test_missing_pr(self, rf, direct_vm):
        mock(direct_vm, U_PR + "999999999", API_404, status=404)
        assert rf.record_pr(O, R, 999999999) == {"found": False}

    def test_rate_limited_is_unknown(self, rf, direct_vm):
        limited(direct_vm, U_PR + "6")
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_pr(O, R, 6)

    def test_pr_of_another_repo_is_unknown(self, rf, direct_vm):
        mock(direct_vm, U_PR + "6", dict(PR_MERGED, base={"repo": {"full_name": "evil/fork"}}))
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_pr(O, R, 6)

    @pytest.mark.parametrize("n", [0, -3])
    def test_bad_numbers(self, rf, direct_vm, n):
        with direct_vm.expect_revert("positive integer"):
            rf.record_pr(O, R, n)


# ------------------------------------------------------------------ contract: releases

class TestRelease:
    def test_release_by_tag(self, rf, direct_vm):
        mock(direct_vm, U_REL + "tags/v0.3.0-rc7", RELEASE)
        r = rf.record_release("genlayerlabs", "genvm", "v0.3.0-rc7")
        assert r == {"found": True, "tag": "v0.3.0-rc7", "published_at": "2026-06-19T12:26:42Z", "prerelease": False}
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        assert rf.record_release("genlayerlabs", "genvm", "v0.3.0-rc7") == r

    def test_unknown_tag(self, rf, direct_vm):
        mock(direct_vm, U_REL + "tags/v9.9.9", API_404, status=404)
        assert rf.record_release("genlayerlabs", "genvm", "v9.9.9") == {"found": False}
        assert rf.fact("release", "genlayerlabs/genvm@v9.9.9") == {}

    def test_draft_is_unknown(self, rf, direct_vm):
        mock(direct_vm, U_REL + "tags/v0.3.0-rc7", dict(RELEASE, draft=True, published_at=None))
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.record_release("genlayerlabs", "genvm", "v0.3.0-rc7")

    def test_latest_release_with_read_time_and_gap(self, rf, direct_vm):
        mock(direct_vm, U_REL + "latest", RELEASE)
        r = rf.check_latest_release("GenLayerLabs", "genvm")
        assert (r["tag"], r["read_at"]) == ("v0.3.0-rc7", NOW)
        assert rf.fact("latest", "genlayerlabs/genvm") == r
        set_tx_time(direct_vm, "2026-12-04T02:05:00Z")
        with direct_vm.expect_revert("less than 10 minutes ago"):
            rf.check_latest_release("genlayerlabs", "genvm")
        direct_vm.clear_mocks()
        mock(direct_vm, U_REL + "latest", dict(RELEASE, tag_name="v0.3.0", published_at="2026-12-04T02:08:00Z"))
        set_tx_time(direct_vm, "2026-12-04T02:11:00Z")
        assert rf.check_latest_release("genlayerlabs", "genvm")["tag"] == "v0.3.0"

    def test_new_release_between_leader_and_validator_is_a_disagreement(self, rf, direct_vm):
        mock(direct_vm, U_REL + "latest", RELEASE)
        rf.check_latest_release("genlayerlabs", "genvm")
        direct_vm.clear_mocks()
        mock(direct_vm, U_REL + "latest", dict(RELEASE, tag_name="v0.3.0", published_at="2026-12-04T01:59:30Z"))
        assert direct_vm.run_validator() is False

    def test_repo_without_releases(self, rf, direct_vm):
        mock(direct_vm, f"https://api.github.com/repos/{O}/{R}/releases/latest", API_404, status=404)
        assert rf.check_latest_release(O, R)["found"] is False

    def test_latest_rate_limited_is_unknown(self, rf, direct_vm):
        limited(direct_vm, U_REL + "latest")
        with direct_vm.expect_revert("did not give validators a usable answer"):
            rf.check_latest_release("genlayerlabs", "genvm")

    @pytest.mark.parametrize("t", ["", "v1/../../x", "a b", "v1?x", "-v1"])
    def test_bad_tags(self, rf, direct_vm, t):
        with direct_vm.expect_revert("tag must be"):
            rf.record_release("genlayerlabs", "genvm", t)
