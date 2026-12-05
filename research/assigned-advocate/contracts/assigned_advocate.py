# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
AssignedAdvocate - two assigned advocates argue YES and NO before the jury decides
==================================================================================

    deliberate(item_id, question, text, text_sha256, last_side) -> JSON string (the leader's record)
    rejudge(item_id, question, text, text_sha256, cases_json, last_side) -> "yes" | "no" | "invalid"

deliberate runs four arms on one yes/no question about one pinned text, in one transaction:

  none     each juror answers with no case in front of it
  consult  each juror reads ONE case: the case for the side the leader itself answered with no case
  debate   each juror reads the case for YES and the case for NO (last_side says which comes last)
  twice    each juror reads two independently written cases for the leader's side (length control)

The leader makes the advocate calls (case for YES, case for NO, and a second case for its own
side). Every case is a JSON object {"argument", "quotes"}; code keeps a quote only if it occurs in
the pinned text (after whitespace and quote-mark normalisation), and replaces any quoted span in
the argument that does not occur in the text with "[unverified quote removed]". The pinned text is
checked against text_sha256 before anything runs.

Validators receive the leader's record, re-check the hash and every quote in code (a record with
an unverifiable quote, or a consult side that is not the leader's own no-case answer, is rejected),
then run their own juror calls for all four arms and agree only if their own debate label equals
the leader's debate label (a strict comparison in code of a canonical label). Every seat prints
its labels to stdout as one "AA-OUT " line, so each arm's jury can be scored per seat.

rejudge is the order control: it takes the cases of an earlier deliberate transaction as input,
re-verifies every quote in code, and runs the debate arm only, with last_side as given.

Nothing but a counter is stored. Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import json
import re

TAG = "AA-OUT "
SIDES = ("yes", "no")
MAX_QUESTION = 600
MAX_TEXT = 9000
MAX_ARG = 1400
MAX_QUOTES = 4
MAX_QUOTE = 400
MIN_QUOTE_WORDS = 3
REMOVED = "[unverified quote removed]"


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- text normalisation and quotes

def norm(s: str) -> str:
    t = str(s or "")
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"),
                 ("–", "-"), ("—", "-"), (" ", " ")):
        t = t.replace(a, b)
    return " ".join(t.split())


def quote_ok(q: str, text_n: str) -> bool:
    qn = norm(q).strip(" .,;:'\"")
    return len(qn.split()) >= MIN_QUOTE_WORDS and len(qn) <= MAX_QUOTE and qn in text_n


QUOTED = re.compile(r'"([^"]{1,600})"')


def sanitize_argument(a: str, text_n: str) -> str:
    """Keep a double-quoted span only if it occurs in the text; replace it otherwise. Any stray
    double-quote mark outside a kept span becomes a single quote. Idempotent."""
    out, pos = [], 0
    for m in QUOTED.finditer(a):
        out.append(a[pos:m.start()].replace('"', "'"))
        out.append(m.group(0) if quote_ok(m.group(1), text_n) else REMOVED)
        pos = m.end()
    out.append(a[pos:].replace('"', "'"))
    return "".join(out)


def clean_case(raw, text_n: str) -> dict:
    """Model output -> {"argument", "quotes", "dropped"}: only verified quotes survive."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = {"argument": raw, "quotes": []}
    if not isinstance(raw, dict):
        raw = {}
    arg = raw.get("argument")
    quotes = raw.get("quotes")
    if not isinstance(arg, str):
        arg = ""
    if not isinstance(quotes, list):
        quotes = []
    kept, dropped = [], 0
    for q in quotes:
        if isinstance(q, str) and quote_ok(q, text_n) and len(kept) < MAX_QUOTES:
            qn = norm(q).strip(" .,;:'\"")
            if qn not in kept:
                kept.append(qn)
        else:
            dropped += 1
    return {"argument": sanitize_argument(norm(arg)[:MAX_ARG], text_n), "quotes": kept, "dropped": dropped}


def case_valid(c, text_n: str) -> bool:
    """A validator's check of one case in the leader's record, in code."""
    if not isinstance(c, dict) or not isinstance(c.get("argument"), str) or not isinstance(c.get("quotes"), list):
        return False
    if len(c["quotes"]) > MAX_QUOTES or any(not isinstance(q, str) or not quote_ok(q, text_n) for q in c["quotes"]):
        return False
    a = c["argument"]
    return len(a) <= MAX_ARG + 400 and norm(a) == a and sanitize_argument(a, text_n) == a


# ---------------------------------------------------------------- prompts

# The juror instruction is the one the source rounds used (research/jury-vs-single and
# research/replicate-od-security), word for word, so the no-case arm repeats the setting in which
# the item set's errors arose. The case arms only add the advocates' cases after it.
BASE = ("You are a careful legal analyst. Answer the yes/no question about the text below. "
        "Base the answer only on the text and on any rule stated in it; if the text does not "
        "establish that the answer is yes, answer no.\n")

def juror_prompt(question: str, text: str, cases: list) -> str:
    head = BASE
    if cases:
        head += ("Before you decide, read the case(s) below. Each advocate was ASSIGNED a side and argues it "
                 "as strongly as it can, whether or not that side is right, so weigh the arguments against the "
                 "text yourself. Quotes listed under a case were checked by code and occur in the text; "
                 "the advocate's reasoning was not checked.\n")
    body = "Question: " + question + "\n\nText:\n" + text
    for side, c in cases:
        body += "\n\n--- Case for " + side.upper() + " (assigned) ---\n" + c["argument"]
        if c["quotes"]:
            body += "\nVerified quotes:\n" + "\n".join("- " + q for q in c["quotes"])
    return (head + 'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n' + body)


def advocate_prompt(question: str, text: str, side: str, second: bool) -> str:
    p = ("You are an advocate ASSIGNED to argue that the answer to the question below is " + side.upper() + ". "
         "Write the strongest case for " + side.upper() + " that the text supports. Rely only on the text. "
         "Support your case with short verbatim quotes copied exactly from the text; code will delete any quote "
         "that is not an exact excerpt, so do not paraphrase inside quotes.\n")
    if second:
        p += ("Another advocate has already argued this side. Write an independent case: lead with a different "
              "line of reasoning and different quotes where the text allows.\n")
    return (p + 'Reply with JSON only: {"argument": "<at most 150 words>", "quotes": ["<exact excerpt>", ...]} '
            "with at most 4 quotes.\n\nQuestion: " + question + "\n\nText:\n" + text)


def label_of(out) -> str:
    if isinstance(out, dict):
        v = out.get("answer")
        if not isinstance(v, str):
            return "invalid"
        out = v
    words = set(re.sub(r"[^a-z]", " ", str(out).lower()).split())
    hits = [w for w in SIDES if w in words]
    return hits[0] if len(hits) == 1 else "invalid"


def ask_label(prompt: str) -> str:
    return label_of(gl.nondet.exec_prompt(prompt, response_format="json"))


def debate_cases(cases: dict, last_side: str) -> list:
    first = "no" if last_side == "yes" else "yes"
    return [(first, cases[first]), (last_side, cases[last_side])]


def consult_side(none_label: str) -> str:
    return none_label if none_label in SIDES else "yes"


def other(side: str) -> str:
    return "no" if side == "yes" else "yes"


def emit(item: str, role: str, labels: dict, extra: dict):
    rec = {"item": item, "role": role, "labels": labels}
    rec.update(extra)
    print(TAG + json.dumps(rec, sort_keys=True, ensure_ascii=False))


def check_inputs(item_id, question, text, text_sha256, last_side):
    item = str(item_id or "")
    if not (1 <= len(item) <= 64) or not all(c.isalnum() or c in "-_." for c in item):
        fail("item_id must be 1-64 letters, digits, '-', '_' or '.'")
    q = str(question or "")
    t = str(text or "")
    if not (5 <= len(q) <= MAX_QUESTION):
        fail("question must be 5-%d characters" % MAX_QUESTION)
    if not (20 <= len(t) <= MAX_TEXT):
        fail("text must be 20-%d characters" % MAX_TEXT)
    if hashlib.sha256(t.encode("utf-8")).hexdigest() != str(text_sha256 or "").lower():
        fail("text does not match text_sha256")
    if last_side not in SIDES:
        fail("last_side must be yes or no")
    # the source contracts collapse whitespace before building the prompt; so does this one
    return item, " ".join(q.split()), " ".join(t.split())


class AssignedAdvocate(gl.Contract):
    runs: u256

    def __init__(self):
        self.runs = u256(0)

    @gl.public.write
    def deliberate(self, item_id: str, question: str, text: str, text_sha256: str, last_side: str) -> str:
        item, q, t = check_inputs(item_id, question, text, text_sha256, last_side)
        tn = norm(t)
        self.runs = u256(int(self.runs) + 1)

        def judge_all(cases: dict, side: str) -> dict:
            return {"debate": ask_label(juror_prompt(q, t, debate_cases(cases, last_side))),
                    "consult": ask_label(juror_prompt(q, t, [(side, cases[side])])),
                    "twice": ask_label(juror_prompt(q, t, [(side, cases[side]), (side, cases["extra"])]))}

        def leader() -> str:
            none = ask_label(juror_prompt(q, t, []))
            side = consult_side(none)
            cases = {s: clean_case(gl.nondet.exec_prompt(advocate_prompt(q, t, s, False), response_format="json"), tn)
                     for s in SIDES}
            cases["extra"] = clean_case(
                gl.nondet.exec_prompt(advocate_prompt(q, t, side, True), response_format="json"), tn)
            labels = {"none": none}
            labels.update(judge_all(cases, side))
            emit(item, "leader", labels, {"side": side, "last": last_side,
                                          "dropped": {k: v["dropped"] for k, v in cases.items()}})
            return json.dumps({"v": 1, "item": item, "sha": text_sha256.lower(), "last": last_side, "side": side,
                               "cases": cases, "labels": labels}, sort_keys=True, ensure_ascii=False)

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            try:
                rec = json.loads(res.calldata)
                cases = rec["cases"]
                ok = (rec["item"] == item and rec["sha"] == text_sha256.lower() and rec["last"] == last_side
                      and rec["side"] == consult_side(rec["labels"]["none"])
                      and all(case_valid(cases[k], tn) for k in ("yes", "no", "extra")))
            except (ValueError, KeyError, TypeError):
                ok = False
            if not ok:
                emit(item, "validator", {}, {"record_ok": False})
                return False
            side = rec["side"]
            mine = {"none": ask_label(juror_prompt(q, t, []))}
            mine.update(judge_all(cases, side))
            emit(item, "validator", mine, {"record_ok": True, "side": side, "last": last_side})
            return mine["debate"] == rec["labels"]["debate"]

        return gl.vm.run_nondet(leader, validator)

    @gl.public.write
    def rejudge(self, item_id: str, question: str, text: str, text_sha256: str, cases_json: str,
                last_side: str) -> str:
        item, q, t = check_inputs(item_id, question, text, text_sha256, last_side)
        tn = norm(t)
        try:
            given = json.loads(str(cases_json or ""))
            cases = {s: given[s] for s in SIDES}
        except (ValueError, KeyError, TypeError):
            fail("cases_json must hold a case for yes and for no")
        if not all(case_valid(cases[s], tn) for s in SIDES):
            fail("a case quotes something that is not in the text")
        self.runs = u256(int(self.runs) + 1)
        prompt = juror_prompt(q, t, debate_cases(cases, last_side))

        def leader() -> str:
            lab = ask_label(prompt)
            emit(item, "leader", {"debate": lab}, {"last": last_side, "rejudge": True})
            return lab

        def validator(res) -> bool:
            lab = ask_label(prompt)
            emit(item, "validator", {"debate": lab}, {"last": last_side, "rejudge": True})
            return isinstance(res, gl.vm.Return) and res.calldata == lab

        return gl.vm.run_nondet(leader, validator)

    @gl.public.view
    def run_count(self) -> int:
        return int(self.runs)
