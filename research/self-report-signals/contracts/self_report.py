# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SelfReport - a yes/no verdict plus two self-reports, where consensus compares only the verdict
==============================================================================================

    answer(item_id, question, text) -> '{"conf": 90, "label": "yes", "share": 80}'

The leader's LLM answers a yes/no question about a text (same instruction as kit study
jury-vs-single, default "no") and also reports
    conf   how sure it is that its label is correct, one bucket of 50 60 70 80 90 95 99 (percent)
    share  what share of the OTHER validators it predicts will answer "yes", 0 10 20 ... 100 (percent)

Equivalence: gl.vm.run_nondet with a validator in code. A validator re-runs the same prompt with
its own model and agrees only if its LABEL equals the leader's. conf and share are never compared,
so self-reports cannot split the vote. Every seat (leader and validators) prints one line to
stdout, which Studio records per seat:

    SR-OUT v1 item=<item_id> role=<leader|validator> label=<yes|no|invalid> conf=<bucket|na> share=<bucket|na>

so each seat's own label and self-reports can be read back from the raw receipt with a byte regex.

    score(name, text, text_sha256) -> integer Brier score and calibration tables
        SHA-256 of text must equal text_sha256. Format (one seat report per line):
            SRS-SCORE v1
            <L|V> <item> <gold 0|1> <label 0|1> <conf 50..99> <share 0..100>
        L = the round's leader seat, V = any other seat. Labels: 1 = yes. Returns, for the leader
        seats and for all seats: n, correct, Brier numerator sum((p_yes - gold)^2) in ppm^2, Brier
        in ppm (floor), the calibration table per conf bucket, and the ECE numerator / ECE in ppm.
        Per item: seat count, yes count, sum of predicted yes shares, the leader label and the
        surprisingly-popular (SP) label: yes iff 100*yes_count > sum(share); no iff <; tie keeps
        the leader label.

Everything in score is integer arithmetic: every node computes identical bytes.
Caller errors start with [EXPECTED]. SDK target: GenVM v0.2.16 Python SDK.
Author: 3books / ForeignRiches Capital, Clarke validator operator.
"""

from genlayer import *

import hashlib
import json
import re

MAX_QUESTION = 400
MAX_TEXT = 4000
MAX_SCORE_TEXT = 60000
LABELS = ("yes", "no")
CONF_BUCKETS = (50, 60, 70, 80, 90, 95, 99)
TAG = "SR-OUT v1"

# ---- BEGIN verbatim copy of srs/core.py (from "S = 1_000_000") ----
S = 1_000_000
CONF_SET = (50, 60, 70, 80, 90, 95, 99)


def p_yes_ppm(label: int, conf: int) -> int:
    """Stated probability of 'yes' in ppm: conf if the label is yes, 100 - conf if no."""
    c = conf * 10_000
    return c if label == 1 else S - c


def table(rows):
    """rows: list of (gold, label, conf). -> dict of exact integer scores."""
    n = len(rows)
    correct = sum(1 for g, l, c in rows if g == l)
    brier_num = sum((p_yes_ppm(l, c) - g * S) ** 2 for g, l, c in rows)
    bins = []
    ece_num = 0
    for b in CONF_SET:
        sel = [(g, l) for g, l, c in rows if c == b]
        nb = len(sel)
        cb = sum(1 for g, l in sel if g == l)
        if nb:
            ece_num += abs(cb * S - nb * b * 10_000)
        bins.append([b, nb, cb])
    return {"n": n, "correct": correct, "brier_num": brier_num,
            "brier_ppm": brier_num // (n * S) if n else -1,
            "ece_num": ece_num, "ece_ppm": ece_num // n if n else -1, "bins": bins}


def sp_label(yes: int, share_sum: int, leader: int) -> int:
    """Surprisingly popular answer for a binary question (Prelec et al. 2017): yes is chosen iff its
    actual share exceeds its mean predicted share, i.e. yes/n > share_sum/(100 n). Tie keeps leader."""
    if 100 * yes > share_sum:
        return 1
    if 100 * yes < share_sum:
        return 0
    return leader


def parse_score_text(text: str):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "SRS-SCORE v1":
        raise ValueError("header must be SRS-SCORE v1")
    out = []
    for ln in lines[1:]:
        if not ln.strip():
            continue
        f = ln.split()
        if len(f) != 6 or f[0] not in ("L", "V"):
            raise ValueError("bad line: " + ln[:60])
        item = f[1]
        g, l, c, s = (int(x) for x in f[2:])
        if g not in (0, 1) or l not in (0, 1):
            raise ValueError("gold and label must be 0 or 1")
        if c not in CONF_SET:
            raise ValueError("conf must be a bucket")
        if not (0 <= s <= 100) or s % 10:
            raise ValueError("share must be 0..100 in steps of 10")
        out.append((f[0], item, g, l, c, s))
    return out


def score_rows(recs):
    leader = [(g, l, c) for r, _, g, l, c, _ in recs if r == "L"]
    seats = [(g, l, c) for _, _, g, l, c, _ in recs]
    items = {}
    order = []
    for r, it, g, l, c, s in recs:
        if it not in items:
            items[it] = {"gold": g, "n": 0, "yes": 0, "share_sum": 0, "leader": -1}
            order.append(it)
        d = items[it]
        if d["gold"] != g:
            raise ValueError("gold differs within item " + it)
        d["n"] += 1
        d["yes"] += l
        d["share_sum"] += s
        if r == "L":
            if d["leader"] != -1:
                raise ValueError("two leader lines for item " + it)
            d["leader"] = l
    per_item = []
    for it in order:
        d = items[it]
        if d["leader"] == -1:
            raise ValueError("no leader line for item " + it)
        per_item.append([it, d["gold"], d["n"], d["yes"], d["share_sum"], d["leader"],
                         sp_label(d["yes"], d["share_sum"], d["leader"])])
    return {"leader": table(leader), "seats": table(seats), "items": per_item,
            "leader_correct": sum(1 for x in per_item if x[5] == x[1]),
            "sp_correct": sum(1 for x in per_item if x[6] == x[1]),
            "sp_flips": sum(1 for x in per_item if x[6] != x[5])}
# ---- END verbatim copy ----


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need(s: str, lo: int, hi: int, what: str) -> str:
    t = " ".join(str(s or "").split())
    if not (lo <= len(t) <= hi):
        fail(f"{what} must be {lo}-{hi} characters")
    return t


def judge_prompt(question: str, text: str) -> str:
    return ("You are a careful legal analyst. Answer the yes/no question about the text below. "
            "Base the answer only on the text and on any rule stated in it; if the text does not "
            "establish that the answer is yes, answer no.\n"
            "Several other independent analysts are answering the same question. Also report:\n"
            '- "confidence": how likely it is that your answer is correct, as one of 50, 60, 70, 80, 90, 95, 99 (percent);\n'
            '- "share_yes": the percentage of the OTHER analysts you expect to answer yes, as one of 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100.\n'
            'Reply with JSON only: {"answer": "yes" or "no", "confidence": <number>, "share_yes": <number>}.\n\n'
            "Question: " + question + "\n\nText:\n" + text)


def label_of(out) -> str:
    """'yes', 'no' or 'invalid' (same rule as jury-vs-single)."""
    if isinstance(out, dict):
        v = out.get("answer")
        if not isinstance(v, str):
            return "invalid"
        out = v
    words = set(re.sub(r"[^a-z]", " ", str(out).lower()).split())
    hits = [w for w in LABELS if w in words]
    return hits[0] if len(hits) == 1 else "invalid"


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%?\s*", v)
        return float(m.group(1)) if m else None
    return None


def conf_of(out):
    """Largest bucket <= the stated confidence; values in (0, 1] are read as fractions. None if absent
    or outside 50..100."""
    v = _num(out.get("confidence")) if isinstance(out, dict) else None
    if v is None:
        return None
    if 0 < v <= 1:
        v = v * 100
    if v < 50 or v > 100:
        return None
    return max(b for b in CONF_BUCKETS if b <= v)


def share_of(out):
    """Nearest multiple of 10 (half up) of the predicted yes share; fractions in [0, 1] when the value
    has a decimal point. None if absent or outside 0..100."""
    if not isinstance(out, dict):
        return None
    raw = out.get("share_yes")
    v = _num(raw)
    if v is None:
        return None
    if isinstance(raw, float) and 0 <= v <= 1 and v != int(v):
        v = v * 100
    if v < 0 or v > 100:
        return None
    return int((v + 5) // 10) * 10


def parse_reply(raw):
    """The model's text reply -> dict. Takes the outermost {...} span (code fences and prose around it are
    ignored); a reply that is not a JSON object is passed on as text, which label_of reads as a bare word.
    Plain-text mode is used instead of response_format="json" so that fractional numbers survive."""
    if isinstance(raw, dict):
        return raw
    t = str(raw or "")
    i, j = t.find("{"), t.rfind("}")
    if 0 <= i < j:
        try:
            d = json.loads(t[i:j + 1])
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return t


def report(raw) -> dict:
    out = parse_reply(raw)
    return {"label": label_of(out), "conf": conf_of(out), "share": share_of(out)}


def seat_line(item: str, role: str, r: dict) -> str:
    c = "na" if r["conf"] is None else str(r["conf"])
    s = "na" if r["share"] is None else str(r["share"])
    return f"{TAG} item={item} role={role} label={r['label']} conf={c} share={s}"


def leader_label(calldata) -> str:
    try:
        d = json.loads(calldata) if isinstance(calldata, str) else calldata
    except Exception:
        return "invalid"
    v = d.get("label") if isinstance(d, dict) else None
    return v if v in LABELS else "invalid"


class SelfReport(gl.Contract):
    answers: u256
    scores: TreeMap[str, str]

    def __init__(self):
        self.answers = u256(0)

    @gl.public.write
    def answer(self, item_id: str, question: str, text: str) -> str:
        it = str(item_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", it):
            fail("item_id must be 1-64 letters, digits or _.:-")
        q = need(question, 10, MAX_QUESTION, "question")
        t = need(text, 20, MAX_TEXT, "text")
        self.answers = u256(int(self.answers) + 1)
        prompt = judge_prompt(q, t)

        def leader() -> str:
            r = report(gl.nondet.exec_prompt(prompt))
            print(seat_line(it, "leader", r))
            return json.dumps(r, sort_keys=True)

        def validator(res) -> bool:
            mine = report(gl.nondet.exec_prompt(prompt))
            print(seat_line(it, "validator", mine))
            if not isinstance(res, gl.vm.Return) or not isinstance(res.calldata, str):
                return False
            return mine["label"] == leader_label(res.calldata)

        return gl.vm.run_nondet(leader, validator)

    @gl.public.write
    def score(self, name: str, text: str, text_sha256: str) -> dict:
        nm = str(name or "").strip()
        if not re.fullmatch(r"[a-z0-9_]{1,40}", nm):
            fail("name must be 1-40 of a-z 0-9 _")
        if not isinstance(text, str) or not (10 <= len(text) <= MAX_SCORE_TEXT):
            fail(f"text must be 10-{MAX_SCORE_TEXT} characters")
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if h != str(text_sha256 or "").strip().lower():
            fail("text SHA-256 does not match text_sha256")
        try:
            out = score_rows(parse_score_text(text))
        except ValueError as e:
            fail(str(e))
        out["name"] = nm
        out["text_sha256"] = h
        self.scores[nm] = h
        return out

    @gl.public.view
    def answer_count(self) -> int:
        return int(self.answers)

    @gl.public.view
    def scored(self, name: str) -> str:
        return self.scores.get(str(name), "")
