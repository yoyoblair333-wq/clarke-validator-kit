# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SealedBench - a contamination-resistant, neutrally graded AI benchmark on GenLayer
==================================================================================

One round, in order (every step is a transaction; times are transaction datetimes):

    create_round(seed_commit, n, enter_secs, commit_secs, reveal_secs, policy)   operator -> round id
    enter(round_id, contribution)        a lab, before the entry deadline: 32 random bytes of its own
    open_round(round_id, seed, rubric_commit)    operator, after entries close: reveals its seed; the
                                         contract mixes it with every contribution, GENERATES the
                                         questions in code and stores them; the operator commits the
                                         rubric hash in the same transaction, before any answer exists
    commit(round_id, answer_hash)        a lab, on or before the commit deadline, once
    reveal(round_id, answers_json, salt) a lab, after the commit deadline. Before it: reverts (EARLY).
                                         After the reveal deadline: recorded LATE. Wrong opening:
                                         recorded MISMATCH. Neither is graded.
    reveal_rubric(round_id, rubric_json, salt)   operator, after the reveal deadline
    grade(round_id, q)                   anyone: validators grade every valid answer to question q
                                         against the rubric (glshield on each answer); code scores
    void_round(round_id)                 anyone, if the operator withholds the seed or the rubric
    get_round(id), questions(id), entry(id, lab), leaderboard(id), info()   views

answer_hash = keccak256("SEALEDBENCH/v1/answers\\0" | round id (8 bytes) | lab address (20) | salt (32)
| the exact UTF-8 bytes of answers_json). answers_json is a JSON list of n strings.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

# @@GLSHIELD@@

# @@SEALEDBENCH@@


def sb_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def _sb_addr(a) -> str:
    return a.as_hex.lower()


class SealedBench(gl.Contract):
    rounds: TreeMap[str, str]        # id -> json round
    entries: TreeMap[str, str]       # "id:lab" -> json entry
    used_seeds: TreeMap[str, str]    # seed commit -> round id (a seed commitment is single-use)
    round_count: u256

    def __init__(self):
        self.round_count = u256(0)

    # ------------------------------------------------------------ helpers

    def _now(self) -> int:
        return sb_epoch(gl.message_raw["datetime"])

    def _sender(self) -> str:
        return _sb_addr(gl.message.sender_address)

    def _round(self, rid) -> dict:
        k = str(int(rid))
        if k not in self.rounds:
            sb_fail("no such round")
        return json.loads(self.rounds[k])

    def _save(self, rid, rnd: dict) -> None:
        self.rounds[str(int(rid))] = json.dumps(rnd, sort_keys=True)

    def _entry(self, rid, lab: str) -> dict:
        k = "%d:%s" % (int(rid), lab)
        return json.loads(self.entries[k]) if k in self.entries else {}

    def _save_entry(self, rid, lab: str, e: dict) -> None:
        self.entries["%d:%s" % (int(rid), lab)] = json.dumps(e, sort_keys=True)

    def _wrap(self, fn, *a):
        try:
            return fn(*a)
        except SbError as e:
            sb_fail(str(e))

    # ------------------------------------------------------------ operator: create and open

    @gl.public.write
    def create_round(self, seed_commit: str, n_questions: int, enter_secs: int, commit_secs: int,
                     reveal_secs: int, policy: str) -> int:
        sc = "0x" + self._wrap(sb_hex32, seed_commit, "seed commitment").hex()
        if sc in self.used_seeds:
            sb_fail("this seed commitment was already used; commit a fresh seed")
        if policy not in SB_POLICIES:
            sb_fail("policy must be one of " + ", ".join(SB_POLICIES))
        n = int(n_questions)
        if not 1 <= n <= SB_MAX_QUESTIONS:
            sb_fail("number of questions must be 1 to %d" % SB_MAX_QUESTIONS)
        now = self._now()
        rid = int(self.round_count) + 1
        rnd = {"id": rid, "operator": self._sender(), "seed_commit": sc, "n": n, "policy": policy,
               "generator": SB_GENERATOR, "state": "ENTRY", "created": now,
               "enter_deadline": now + self._wrap(sb_window, enter_secs, "entry window"),
               "commit_secs": self._wrap(sb_window, commit_secs, "commit window"),
               "reveal_secs": self._wrap(sb_window, reveal_secs, "reveal window"),
               "labs": [], "contributions": [], "commits": 0, "reveals": {}, "grades": {}}
        rnd["open_by"] = rnd["enter_deadline"] + SB_OPEN_GRACE
        self.round_count = u256(rid)
        self.used_seeds[sc] = str(rid)
        self._save(rid, rnd)
        return rid

    @gl.public.write
    def enter(self, round_id: int, contribution: str) -> dict:
        rnd = self._round(round_id)
        lab = self._sender()
        if rnd["state"] != "ENTRY" or self._now() > rnd["enter_deadline"]:
            sb_fail("entries are closed")
        if lab == rnd["operator"]:
            sb_fail("the operator cannot enter its own round")
        if lab in rnd["labs"]:
            sb_fail("already entered")
        if len(rnd["labs"]) >= SB_MAX_LABS:
            sb_fail("round is full")
        c = "0x" + self._wrap(sb_hex32, contribution, "contribution").hex()
        rnd["labs"] = rnd["labs"] + [lab]
        rnd["contributions"] = rnd["contributions"] + [c]
        self._save(round_id, rnd)
        self._save_entry(round_id, lab, {"status": "ENTERED", "entered": self._now(), "contribution": c})
        return {"round": int(round_id), "lab": lab, "position": len(rnd["labs"])}

    @gl.public.write
    def open_round(self, round_id: int, seed: str, rubric_commit: str) -> dict:
        rnd = self._round(round_id)
        now = self._now()
        if self._sender() != rnd["operator"]:
            sb_fail("only the round's operator can open it")
        if rnd["state"] != "ENTRY":
            sb_fail("round is not waiting to open")
        if now <= rnd["enter_deadline"]:
            sb_fail("entries are still open")
        if now > rnd["open_by"]:
            sb_fail("too late to open; anyone can void this round")
        if not rnd["labs"]:
            sb_fail("no lab entered")
        if self._wrap(sb_seed_commit, seed) != rnd["seed_commit"]:
            sb_fail("seed does not match the seed commitment")
        rc = "0x" + self._wrap(sb_hex32, rubric_commit, "rubric commitment").hex()
        final = sb_final_seed(int(round_id), seed, rnd["contributions"])
        qs = sb_questions(final, rnd["n"])
        rnd.update({"state": "OPEN", "seed": "0x" + sb_hex32(seed).hex(), "final_seed": final,
                    "questions": [{"family": q["family"], "text": q["text"]} for q in qs],
                    "questions_digest": sb_questions_digest(qs), "rubric_commit": rc, "opened": now,
                    "commit_deadline": now + rnd["commit_secs"]})
        rnd["reveal_deadline"] = rnd["commit_deadline"] + rnd["reveal_secs"]
        rnd["rubric_by"] = rnd["reveal_deadline"] + SB_RUBRIC_GRACE
        self._save(round_id, rnd)
        return {"round": int(round_id), "final_seed": final, "questions_digest": rnd["questions_digest"],
                "commit_deadline": rnd["commit_deadline"], "reveal_deadline": rnd["reveal_deadline"]}

    # ------------------------------------------------------------ labs: commit and reveal

    @gl.public.write
    def commit(self, round_id: int, answer_hash: str) -> dict:
        rnd = self._round(round_id)
        lab = self._sender()
        self._wrap(sb_commit_allowed, self._now(), rnd)
        e = self._entry(round_id, lab)
        if not e:
            sb_fail("not entered in this round")
        if e["status"] != "ENTERED":
            sb_fail("already committed")
        e.update({"status": "COMMITTED", "commit": "0x" + self._wrap(sb_hex32, answer_hash, "answer hash").hex(),
                  "committed": self._now()})
        rnd["commits"] = rnd["commits"] + 1
        self._save_entry(round_id, lab, e)
        self._save(round_id, rnd)
        return {"round": int(round_id), "lab": lab, "commit": e["commit"]}

    @gl.public.write
    def reveal(self, round_id: int, answers_json: str, salt: str) -> dict:
        rnd = self._round(round_id)
        lab = self._sender()
        e = self._entry(round_id, lab)
        if not e or e["status"] == "ENTERED":
            sb_fail("no commitment from this lab in this round")
        if e["status"] != "COMMITTED":
            sb_fail("already revealed (%s); the first reveal is final" % e["status"])
        now = self._now()
        out = self._wrap(sb_reveal_outcome, now, rnd, e["commit"], int(round_id), lab, salt, answers_json)
        e.update({"status": out["status"], "hash_ok": out["hash_ok"], "revealed": now})
        if out["status"] == "REVEALED":
            e["answers"] = out["answers"]
            e["salt"] = "0x" + sb_hex32(salt).hex()
        rnd["reveals"] = dict(rnd["reveals"], **{lab: out["status"]})
        self._save_entry(round_id, lab, e)
        self._save(round_id, rnd)
        return {"round": int(round_id), "lab": lab, "status": out["status"], "hash_ok": out["hash_ok"],
                "at": now, "reveal_deadline": rnd["reveal_deadline"]}

    # ------------------------------------------------------------ operator: rubric; anyone: grade, void

    @gl.public.write
    def reveal_rubric(self, round_id: int, rubric_json: str, salt: str) -> dict:
        rnd = self._round(round_id)
        now = self._now()
        if self._sender() != rnd["operator"]:
            sb_fail("only the round's operator can reveal the rubric")
        if rnd["state"] != "OPEN":
            sb_fail("round is not waiting for its rubric")
        if now <= rnd["reveal_deadline"]:
            sb_fail("reveals are still open")
        if now > rnd["rubric_by"]:
            sb_fail("too late; anyone can void this round")
        if self._wrap(sb_rubric_commit, int(round_id), salt, rubric_json) != rnd["rubric_commit"]:
            sb_fail("rubric does not match the rubric commitment")
        rnd["rubric"] = self._wrap(sb_check_rubric, rubric_json, rnd["n"])
        rnd["state"] = "RUBRIC"
        rnd["rubric_revealed"] = now
        self._save(round_id, rnd)
        return {"round": int(round_id), "state": "RUBRIC", "graded_labs": self._valid_labs(round_id, rnd)}

    def _valid_labs(self, round_id, rnd) -> list:
        return [lab for lab in rnd["labs"] if self._entry(round_id, lab).get("status") == "REVEALED"]

    @gl.public.write
    def grade(self, round_id: int, q: int) -> dict:
        rnd = self._round(round_id)
        qi = int(q)
        if rnd["state"] != "RUBRIC":
            sb_fail("grading starts after the rubric is revealed")
        if not 0 <= qi < rnd["n"]:
            sb_fail("no such question")
        if str(qi) in rnd["grades"]:
            sb_fail("question already graded")
        labs = self._valid_labs(round_id, rnd)
        answers = [self._entry(round_id, lab)["answers"][qi] for lab in labs]
        task = sb_task(rnd["questions"][qi]["text"], rnd["rubric"][qi])

        def run() -> dict:
            return {"q": qi, "results": [dict(sb_grade_one(task, a), lab=lab) for lab, a in zip(labs, answers)]}

        def validator(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            return sb_agree(leader_res.calldata, run())

        res = gl.vm.run_nondet_unsafe(run, validator) if labs else {"q": qi, "results": []}
        res["graded_at"] = self._now()
        rnd["grades"] = dict(rnd["grades"], **{str(qi): res})
        if len(rnd["grades"]) == rnd["n"]:
            rnd["state"] = "GRADED"
        self._save(round_id, rnd)
        scored = []
        for r in res["results"]:
            g, pts = sb_points(r, rnd["policy"])
            scored.append({"lab": r["lab"], "grade": g, "points": pts, "status": r["status"],
                           "removed": r["removed"], "hidden": r.get("hidden", 0), "flags": r["flags"],
                           "digest": r["digest"]})
        return {"round": int(round_id), "q": qi, "results": scored}

    @gl.public.write
    def void_round(self, round_id: int) -> dict:
        rnd = self._round(round_id)
        now = self._now()
        if rnd["state"] == "ENTRY" and now > rnd["open_by"]:
            rnd["state"], rnd["void_reason"] = "VOID", "OPERATOR_WITHHELD_SEED"
        elif rnd["state"] == "OPEN" and now > rnd["rubric_by"]:
            rnd["state"], rnd["void_reason"] = "VOID", "OPERATOR_WITHHELD_RUBRIC"
        else:
            sb_fail("round cannot be voided now")
        self._save(round_id, rnd)
        return {"round": int(round_id), "state": "VOID", "reason": rnd["void_reason"]}

    # ------------------------------------------------------------ views

    @gl.public.view
    def get_round(self, round_id: int) -> dict:
        rnd = self._round(round_id)
        rnd.pop("questions", None)
        return rnd

    @gl.public.view
    def questions(self, round_id: int) -> list:
        return self._round(round_id).get("questions") or []

    @gl.public.view
    def entry(self, round_id: int, lab: str) -> dict:
        return self._entry(round_id, str(lab).lower())

    @gl.public.view
    def leaderboard(self, round_id: int) -> list:
        rnd = self._round(round_id)
        return sb_leaderboard(rnd, {lab: self._entry(round_id, lab) for lab in rnd["labs"]})

    @gl.public.view
    def info(self) -> dict:
        return {"rounds": int(self.round_count), "version": SB_VERSION, "generator": SB_GENERATOR,
                "glshield": GLS_VERSION, "max_answer_chars": SB_MAX_ANSWER, "policies": list(SB_POLICIES)}
