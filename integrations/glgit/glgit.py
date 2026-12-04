# ======================= glgit v1 (MIT) - begin =======================
# Consensus-safe GitHub facts for GenLayer Intelligent Contracts.
# Inline this block into a contract (build.py does it). Needs: json, re, hashlib and
# `from genlayer import *` already imported by the contract.
#
#   commit_exists(owner, repo, sha)        -> {"found": bool}
#   file_hash(owner, repo, sha, path)      -> {"found": True, "sha256", "git_blob_sha1", "size"} | {"found": False}
#   pr_merged(owner, repo, number)         -> {"found": True, "merged": bool, "merged_at", "merge_commit_sha"} | {"found": False}
#   release_by_tag(owner, repo, tag)       -> {"found": True, "tag", "published_at"} | {"found": False}
#   latest_release(owner, repo)            -> same shape; this one moves when a new release is published
#
# Every function returns {} when the answer is UNKNOWN (rate limit, outage, odd payload).
#
# Design rules
#   * Three outcomes, never two. "GitHub says it does not exist" (a clean 404) is a fact;
#     "I could not find out" (403/429 rate limit, 5xx, timeout, HTML error page) is not.
#     A rate-limited validator must never vote "this commit does not exist".
#   * Only fields that cannot change are in the agreed result: a full 40-hex commit id, bytes
#     at a pinned commit, the merge time and merge commit of a merged pull request, a
#     release's tag and publish time. Counters, titles, bodies, "updated_at", URLs and the
#     test-merge commit of an open pull request are left out.
#   * Validators redo the read and compare the canonical dict with strict equality.
#   * Spend little of the shared 60-requests-per-hour unauthenticated API budget: one request per
#     fact, file bytes come from raw.githubusercontent.com (not the API), commit existence falls
#     back to github.com when the API is limited, and callers store facts so they are read once.

GG_MAX_API_BODY = 1_000_000
GG_MAX_FILE = 1_000_000
GG_UA = "glgit/1"
GG_NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9_])?")
GG_SHA_RE = re.compile(r"[0-9a-f]{40}")
GG_TIME_RE = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ")
GG_TAG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,99}")
GG_PATH_RE = re.compile(r"[A-Za-z0-9._+@-]+(?:/[A-Za-z0-9._+@-]+)*")

GG_OK, GG_MISSING, GG_LIMITED, GG_ERROR = "ok", "missing", "limited", "error"


def gg_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def gg_repo(owner, repo) -> tuple:
    """Validated (owner, repo), lower-cased: GitHub names are case-insensitive."""
    o, r = str(owner or "").strip().lower(), str(repo or "").strip().lower()
    if not GG_NAME_RE.fullmatch(o) or len(o) > 39 or "." in o or "_" in o or "--" in o:
        gg_fail("owner is not a valid GitHub user or organisation name")
    if not GG_NAME_RE.fullmatch(r) or r.endswith(".git") or ".." in r:
        gg_fail("repo is not a valid GitHub repository name")
    return o, r


def gg_sha(sha) -> str:
    s = str(sha or "").strip().lower()
    if not GG_SHA_RE.fullmatch(s):
        gg_fail("sha must be the full 40-character commit id (short ids can become ambiguous)")
    return s


def gg_path(path) -> str:
    p = str(path or "")
    if len(p) > 300 or not GG_PATH_RE.fullmatch(p) or any(seg in (".", "..") for seg in p.split("/")):
        gg_fail("path must be a plain relative file path (letters, digits, . _ + @ - and /)")
    return p


def gg_tag(tag) -> str:
    t = str(tag or "")
    if not GG_TAG_RE.fullmatch(t) or ".." in t:
        gg_fail("tag must be 1-100 letters, digits, . _ + -")
    return t


def gg_header(headers, name: str) -> str:
    try:
        for k, v in dict(headers or {}).items():
            if str(k).lower() == name:
                return v.decode("utf-8", "replace") if isinstance(v, (bytes, bytearray)) else str(v)
    except Exception:
        pass
    return ""


def gg_classify(status: int, headers, body: bytes, api: bool) -> str:
    """ok / missing / limited / error for one HTTP answer. Only a clean 404 counts as missing."""
    if status == 200:
        return GG_OK
    text = body[:2000].decode("utf-8", "replace").lower()
    if status == 429 or (status == 403 and (gg_header(headers, "x-ratelimit-remaining") == "0"
                                            or gg_header(headers, "retry-after") != ""
                                            or "rate limit" in text or "abuse" in text)):
        return GG_LIMITED
    if status == 404:
        if api:
            try:
                return GG_MISSING if json.loads(body.decode("utf-8", "replace")).get("message") == "Not Found" else GG_ERROR
            except Exception:
                return GG_ERROR                       # a 404 that is not GitHub's own JSON answer
        return GG_MISSING if len(body) < 200 and b"<" not in body else GG_ERROR
    return GG_ERROR


def gg_get(url: str, api: bool, max_body: int) -> tuple:
    """Non-deterministic GET -> (kind, body bytes). Never raises."""
    try:
        h = {"User-Agent": GG_UA}
        if api:
            h.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        r = gl.nondet.web.get(url, headers=h)
        body = r.body or b""
        if len(body) > max_body:
            return GG_ERROR, b""
        return gg_classify(int(r.status), r.headers, body, api), body
    except Exception:
        return GG_ERROR, b""


def gg_api_json(path: str):
    """(kind, parsed JSON or None) for https://api.github.com/<path>."""
    kind, body = gg_get("https://api.github.com/" + path, True, GG_MAX_API_BODY)
    if kind != GG_OK:
        return kind, None
    try:
        return GG_OK, json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return GG_ERROR, None


def gg_same(read):
    """Validator rule: run the same read again and require the identical canonical dict."""
    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return validator_fn


# ---------------------------------------------------------------- commit exists

def gg_parse_commit(data, sha: str):
    """True when the Git-database answer is the commit we asked for, else None."""
    try:
        return True if data["sha"] == sha and GG_SHA_RE.fullmatch(data["tree"]["sha"]) else None
    except (KeyError, TypeError):
        return None


def gg_read_commit(o: str, r: str, sha: str) -> dict:
    kind, data = gg_api_json(f"repos/{o}/{r}/git/commits/{sha}")
    if kind == GG_OK:
        return {"found": True} if gg_parse_commit(data, sha) else {}
    if kind == GG_MISSING:
        return {"found": False}
    # API limited or failing: github.com serves every commit as a patch and is not on the API budget
    kind, body = gg_get(f"https://github.com/{o}/{r}/commit/{sha}.patch", False, GG_MAX_API_BODY)
    if kind == GG_OK:
        return {"found": True} if body.startswith(b"From ") else {}
    if kind == GG_MISSING:
        return {"found": False}
    return {}


def commit_exists(owner, repo, sha) -> dict:
    """Is this full commit id reachable in the public repository? {"found": bool}, or {} if
    unknown. Note: GitHub also serves commits that live only in a fork of the repository."""
    o, r = gg_repo(owner, repo)
    s = gg_sha(sha)
    def read():
        return gg_read_commit(o, r, s)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))


# ---------------------------------------------------------------- file content at a pinned commit

def gg_hash_bytes(body: bytes) -> dict:
    return {"found": True, "size": len(body), "sha256": hashlib.sha256(body).hexdigest(),
            "git_blob_sha1": hashlib.sha1(b"blob " + str(len(body)).encode() + b"\x00" + body).hexdigest()}


def gg_read_file(o: str, r: str, sha: str, path: str) -> dict:
    kind, body = gg_get(f"https://raw.githubusercontent.com/{o}/{r}/{sha}/{path}", False, GG_MAX_FILE)
    if kind == GG_OK:
        return gg_hash_bytes(body)
    if kind == GG_MISSING:
        return {"found": False}
    return {}


def file_hash(owner, repo, sha, path) -> dict:
    """Hash of one file's bytes at a pinned commit (files up to 1 MB). `git_blob_sha1` is the
    id git itself gives the file, so it can be checked against any clone. {"found": False}
    means no such public file at that commit; {} means unknown."""
    o, r = gg_repo(owner, repo)
    s, p = gg_sha(sha), gg_path(path)
    def read():
        return gg_read_file(o, r, s, p)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))


# ---------------------------------------------------------------- pull request merged

def gg_parse_pr(data, o: str, r: str, number: int):
    """Canonical pull-request fact, or None when the payload is not the PR we asked for."""
    try:
        if data["number"] != number or str(data["base"]["repo"]["full_name"]).lower() != f"{o}/{r}":
            return None
        merged, at, msha = data["merged"], data["merged_at"], data["merge_commit_sha"]
        if merged is True:
            if not (isinstance(at, str) and GG_TIME_RE.fullmatch(at) and isinstance(msha, str) and GG_SHA_RE.fullmatch(msha)):
                return None
            return {"found": True, "merged": True, "merged_at": at, "merge_commit_sha": msha}
        if merged is False and at is None:
            # open or closed-unmerged: GitHub's merge_commit_sha here is a moving test merge, so it is dropped
            return {"found": True, "merged": False, "merged_at": "", "merge_commit_sha": ""}
        return None
    except (KeyError, TypeError):
        return None


def gg_read_pr(o: str, r: str, number: int) -> dict:
    kind, data = gg_api_json(f"repos/{o}/{r}/pulls/{number}")
    if kind == GG_OK:
        return gg_parse_pr(data, o, r, number) or {}
    return {"found": False} if kind == GG_MISSING else {}


def pr_merged(owner, repo, number) -> dict:
    """Has this pull request been merged? Once merged, the answer never changes."""
    o, r = gg_repo(owner, repo)
    if isinstance(number, bool) or not isinstance(number, int) or not (1 <= number <= 10 ** 9):
        gg_fail("pull request number must be a positive integer")
    def read():
        return gg_read_pr(o, r, number)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))


# ---------------------------------------------------------------- releases

def gg_parse_release(data, tag):
    """Canonical release fact. tag=None accepts whatever tag GitHub calls the latest."""
    try:
        t, at = data["tag_name"], data["published_at"]
        if data["draft"] is not False or not isinstance(data["prerelease"], bool):
            return None
        if not isinstance(t, str) or not GG_TAG_RE.fullmatch(t) or (tag is not None and t != tag):
            return None
        if not isinstance(at, str) or not GG_TIME_RE.fullmatch(at):
            return None
        return {"found": True, "tag": t, "published_at": at, "prerelease": data["prerelease"]}
    except (KeyError, TypeError):
        return None


def gg_read_release(o: str, r: str, tag) -> dict:
    kind, data = gg_api_json(f"repos/{o}/{r}/releases/" + ("latest" if tag is None else f"tags/{tag}"))
    if kind == GG_OK:
        return gg_parse_release(data, tag) or {}
    return {"found": False} if kind == GG_MISSING else {}


def release_by_tag(owner, repo, tag) -> dict:
    """A published release pinned by its tag: {"found": True, "tag", "published_at", "prerelease"}."""
    o, r = gg_repo(owner, repo)
    t = gg_tag(tag)
    def read():
        return gg_read_release(o, r, t)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))


def latest_release(owner, repo) -> dict:
    """The release GitHub currently marks as latest (not a draft, not a pre-release). This is the
    one live value in the library: if a release is published while validators are reading, they
    disagree and the transaction is retried. Store the result with the time it was read."""
    o, r = gg_repo(owner, repo)
    def read():
        return gg_read_release(o, r, None)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))
# ======================= glgit v1 - end =======================
