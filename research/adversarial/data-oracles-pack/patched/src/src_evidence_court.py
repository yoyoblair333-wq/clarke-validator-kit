# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
EvidenceCourt - example contract for glevidence
================================================

A YES/NO verdict about a web page whose evidence outlives the page. The jury first agrees on WHAT
it saw (a canonical snapshot of the page and its sha256), then judges that agreed snapshot, so
every juror judges the same bytes. The verdict stores the source URL, the transaction time, the
snapshot hash (also as an IPFS CID) and the canonicalisation profile. The snapshot itself is in
the leader's returned value, so it is in the transaction record; tools/archive.py pulls it out,
checks it against the stored hash and files it at a content-addressed location.

    capture(url, method, profile, level)          evidence only: validators agree on the hash
    judge(question, url, method, profile, level)  evidence, then a glshield-guarded model verdict on it
    appeal(verdict_id, snapshot)                  a new jury judges the SAME evidence: the snapshot
                                                  must match the stored hash, then the question is
                                                  asked again on it. Live page not consulted.
    recheck(entry_id)                             fetch the source again now and record whether the
                                                  live page still matches the evidence
    verify_archive(entry_id, archive_url)         fetch an archived copy (e.g. raw.githubusercontent)
                                                  and record whether it matches the stored hash
    check(entry_id, snapshot)                     free view: does this snapshot match?
    canonical(body, content_type, profile)        free view: the snapshot a body would give
    get(id), info()

Build: python build.py (inlines glshield.py and glevidence.py at the marker below).
"""

from genlayer import *

# @@GLEVIDENCE@@

ERR = "[EXPECTED]"
SCHEMA = {"answer": ("YES", "NO")}


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _question(q) -> str:
    q = gls_canon(q)
    if not (10 <= len(q) <= 300) or gls_scan(q):
        _fail("question must be 10-300 characters of plain text")
    return q


def _args(url: str, method: str, profile: str, level: str) -> dict:
    try:
        gle_check_args(url, method, level)
        return gle_profile(profile)
    except (ValueError, TypeError) as e:
        _fail(str(e)[:200])


def _now() -> str:
    return str(gl.message_raw["datetime"])[:19] + "Z"


def _too_long(text: str, truncated: bool) -> bool:
    """F-E4: glshield shows the model at most GLS_MAX_CHARS characters (head and tail); evidence
    longer than that, or cut at 64 KiB, was not judged whole."""
    return bool(truncated) or len(gls_canon(text)) > GLS_MAX_CHARS


def _text_of(res: dict) -> str:
    return res.get("snapshot", "") if res["fmt"] != "raw" else gle_snapshot_bytes(res).decode("utf-8", "replace")


class EvidenceCourt(gl.Contract):
    entries: TreeMap[u256, str]
    next_id: u256

    def __init__(self):
        self.next_id = u256(0)

    def _store(self, entry: dict) -> int:
        self.next_id = u256(int(self.next_id) + 1)
        entry["id"] = int(self.next_id)
        self.entries[self.next_id] = json.dumps(entry, sort_keys=True)
        return entry["id"]

    def _entry(self, entry_id: int) -> dict:
        k = u256(int(entry_id))
        if k not in self.entries:
            _fail("no such entry")
        return json.loads(self.entries[k])

    @gl.public.write
    def capture(self, url: str, method: str, profile: str, level: str) -> dict:
        p = _args(url, method, profile, level)
        res = gle_capture_consensus(url, method, p, level)
        rec = gle_record(res, _now())
        i = self._store({"kind": "evidence", "evidence": rec})
        return {"id": i, "evidence": rec, "snapshot": res.get("snapshot"), "snapshot_b64": res.get("snapshot_b64")}

    @gl.public.write
    def judge(self, question: str, url: str, method: str, profile: str, level: str) -> dict:
        q = _question(question)
        p = _args(url, method, profile, level)
        if level != "exact":
            _fail("judge needs level exact: under digits the numbers the model reads are the leader's (F-E1)")
        res = gle_capture_consensus(url, method, p, level)
        rec = gle_record(res, _now())
        if not rec["ok"]:
            # A failed fetch is not evidence. Record UNKNOWN; never turn "could not fetch" into NO.
            v = {"status": "UNAVAILABLE", "answer": "UNKNOWN", "digest": "", "flags": []}
        elif _too_long(_text_of(res), rec["truncated"]):
            v = {"status": "EVIDENCE_TOO_LONG", "answer": "UNKNOWN", "digest": "", "flags": []}
        else:
            r = gls_run(q, _text_of(res), SCHEMA, html=False)    # every juror judges the agreed snapshot
            v = {"status": r["status"], "answer": r["answer"].get("answer", "UNKNOWN"), "digest": r["digest"],
                 "flags": r["flags"]}
        entry = {"kind": "verdict", "question": q, "evidence": rec}
        entry.update(v)
        i = self._store(entry)
        return {"id": i, "answer": v["answer"], "status": v["status"], "evidence": rec,
                "snapshot": res.get("snapshot"), "snapshot_b64": res.get("snapshot_b64")}

    @gl.public.write
    def appeal(self, verdict_id: int, snapshot: str) -> dict:
        orig = self._entry(verdict_id)
        if orig.get("kind") != "verdict":
            _fail("not a verdict")
        if orig.get("appeal_id"):
            _fail("this verdict was already appealed on verified evidence: entry %d (F-E6)" % orig["appeal_id"])
        chk = gle_verify(orig["evidence"], snapshot)            # deterministic: no web, no model
        entry = {"kind": "appeal", "of": int(verdict_id), "evidence_verified": chk["ok"], "check": chk["reason"],
                 "presented_sha256": chk.get("sha256", ""), "original_answer": orig["answer"],
                 "at": _now()}
        if chk["ok"]:
            text = snapshot if orig["evidence"]["fmt"] != "raw" else \
                gle_snapshot_bytes({"snapshot_b64": snapshot}).decode("utf-8", "replace")
            r = gls_run(orig["question"], text, SCHEMA, html=False)
            entry.update({"status": r["status"], "answer": r["answer"].get("answer", "UNKNOWN"),
                          "digest": r["digest"], "same_digest": r["digest"] == orig.get("digest")})
            entry["upheld"] = entry["answer"] == orig["answer"]
        else:
            entry.update({"status": "EVIDENCE_REJECTED", "answer": "UNKNOWN", "upheld": None})
        i = self._store(entry)
        entry["id"] = i
        if chk["ok"]:
            orig["appeal_id"] = i                                  # F-E6: one verified appeal per verdict
            self.entries[u256(int(verdict_id))] = json.dumps(orig, sort_keys=True)
        return entry

    @gl.public.write
    def recheck(self, entry_id: int) -> dict:
        orig = self._entry(entry_id)
        ev = orig["evidence"]
        res = gle_capture_consensus(ev["url"], ev["method"], ev["profile"], ev["level"])
        live = gle_record(res, _now())
        entry = {"kind": "recheck", "of": int(entry_id), "live": live,
                 "same_snapshot": bool(live["ok"] and live["sha256"] == ev["sha256"]),
                 "same_view": bool(live["ok"] and live["view"] == ev["view"])}
        i = self._store(entry)
        entry["id"] = i
        return entry

    @gl.public.write
    def verify_archive(self, entry_id: int, archive_url: str) -> dict:
        orig = self._entry(entry_id)
        ev = orig["evidence"]
        try:
            gle_check_args(archive_url, "GET", "exact")
        except ValueError as e:
            _fail(str(e))

        def leader() -> dict:
            status, _ct, body = gle_fetch(archive_url, "GET")
            if not 200 <= status < 300:
                return {"status": status, "ok": False, "reason": "UNAVAILABLE"}
            chk = gle_verify(ev, body)                          # the archive holds the snapshot bytes
            return {"status": status, "ok": chk["ok"], "reason": chk["reason"], "sha256": chk["sha256"]}

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and res.calldata == leader()

        r = gl.vm.run_nondet_unsafe(leader, validator)
        entry = {"kind": "archive_check", "of": int(entry_id), "archive_url": archive_url, "at": _now()}
        entry.update(r)
        i = self._store(entry)
        entry["id"] = i
        return entry

    @gl.public.view
    def check(self, entry_id: int, snapshot: str) -> dict:
        return gle_verify(self._entry(entry_id)["evidence"], snapshot)

    @gl.public.view
    def canonical(self, body: str, content_type: str, profile: str) -> dict:
        try:
            fmt, snap, cut = gle_canonical(body.encode("utf-8"), content_type, profile)
        except (ValueError, TypeError) as e:
            _fail(str(e)[:200])
        return {"fmt": fmt, "size": len(snap), "truncated": cut, "sha256": gle_sha256(snap), "cid": gle_cid(snap),
                "snapshot": snap.decode("utf-8", "replace")}

    @gl.public.view
    def get(self, entry_id: int) -> dict:
        return self._entry(entry_id)

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "EvidenceCourt", "glevidence": GLE_VERSION, "glshield": GLS_VERSION,
                "entries": int(self.next_id)}
