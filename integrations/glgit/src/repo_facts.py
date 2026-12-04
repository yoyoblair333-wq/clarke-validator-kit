# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
RepoFacts - example contract built on glgit
===========================================

A shared on-chain record of GitHub facts that other contracts can read without touching the web:

    record_commit("octocat", "Hello-World", "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d")  -> {"found": True}
    record_file("octocat", "Hello-World", "7fd1a6...", "README")   -> {"found": True, "sha256": "...", "size": 13, ...}
    record_pr("octocat", "Hello-World", 6)                         -> {"found": True, "merged": True, "merged_at": "...", ...}
    record_release("genlayerlabs", "genvm", "v0.3.0-rc7")          -> {"found": True, "tag": "...", "published_at": "..."}
    check_latest_release("genlayerlabs", "genvm")                  -> same, with the time it was read
    fact(kind, key)                                                -> the stored reading, {} if none

What is stored and when
  * A fact that can never change (a commit that exists, a file's bytes at a commit, a MERGED pull
    request, a release found by tag) is stored once and then served from storage: no second
    request against GitHub's small unauthenticated budget.
  * A "not found" or "not merged yet" answer is returned but NOT stored, because it can become
    true later.
  * The latest release moves, so it is stored with its read time and refreshed at most every
    10 minutes per repository.
  * An unknown answer (rate limit, outage) reverts the call. Nothing is stored.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

# @@GLGIT@@

LATEST_GAP_MIN = 10
UNKNOWN = "GitHub did not give validators a usable answer (rate limit or outage); nothing stored, try again later"


def _time(raw) -> datetime:
    s = str(raw)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RepoFacts(gl.Contract):
    facts: TreeMap[str, str]           # "<kind>|<key>" -> json reading

    def __init__(self):
        pass

    def _settle(self, key: str, read, keep) -> dict:
        """Serve from storage, else read by consensus; store only when keep(result) is true."""
        if key in self.facts:
            return json.loads(self.facts[key])
        r = read()
        if not r:
            gg_fail(UNKNOWN)
        if keep(r):
            self.facts[key] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.write
    def record_commit(self, owner: str, repo: str, sha: str) -> dict:
        o, r = gg_repo(owner, repo)
        s = gg_sha(sha)
        return self._settle(f"commit|{o}/{r}@{s}", lambda: commit_exists(o, r, s), lambda x: x["found"])

    @gl.public.write
    def record_file(self, owner: str, repo: str, sha: str, path: str) -> dict:
        o, r = gg_repo(owner, repo)
        s, p = gg_sha(sha), gg_path(path)
        return self._settle(f"file|{o}/{r}@{s}:{p}", lambda: file_hash(o, r, s, p), lambda x: x["found"])

    @gl.public.write
    def record_pr(self, owner: str, repo: str, number: int) -> dict:
        o, r = gg_repo(owner, repo)
        return self._settle(f"pr|{o}/{r}#{int(number)}", lambda: pr_merged(o, r, int(number)),
                            lambda x: x["found"] and x["merged"])

    @gl.public.write
    def record_release(self, owner: str, repo: str, tag: str) -> dict:
        o, r = gg_repo(owner, repo)
        t = gg_tag(tag)
        return self._settle(f"release|{o}/{r}@{t}", lambda: release_by_tag(o, r, t), lambda x: x["found"])

    @gl.public.write
    def check_latest_release(self, owner: str, repo: str) -> dict:
        o, r = gg_repo(owner, repo)
        key = f"latest|{o}/{r}"
        now = _time(gl.message_raw["datetime"])
        if key in self.facts:
            last = _time(json.loads(self.facts[key])["read_at"])
            if now < last + timedelta(minutes=LATEST_GAP_MIN):
                gg_fail(f"latest release of {o}/{r} was read less than {LATEST_GAP_MIN} minutes ago")
        rel = latest_release(o, r)
        if not rel:
            gg_fail(UNKNOWN)
        rel = dict(rel)
        rel["read_at"] = _iso(now)
        self.facts[key] = json.dumps(rel, sort_keys=True)
        return rel

    @gl.public.view
    def fact(self, kind: str, key: str) -> dict:
        """kind: commit | file | pr | release | latest.  key: the part after "kind|", e.g.
        "octocat/hello-world@<sha>", "octocat/hello-world@<sha>:README", "octocat/hello-world#6",
        "genlayerlabs/genvm@v0.3.0-rc7", "genlayerlabs/genvm" (owner/repo in lower case)."""
        k = f"{kind}|{key}"
        return json.loads(self.facts[k]) if k in self.facts else {}

    @gl.public.view
    def file_matches(self, owner: str, repo: str, sha: str, path: str, sha256_hex: str) -> bool:
        """True only if that file was recorded and its SHA-256 equals sha256_hex."""
        o, r = gg_repo(owner, repo)
        k = f"file|{o}/{r}@{gg_sha(sha)}:{gg_path(path)}"
        return k in self.facts and json.loads(self.facts[k])["sha256"] == str(sha256_hex).strip().lower()
