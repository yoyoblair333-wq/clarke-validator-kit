"""Build every condition of every dispute, and check that each manipulation preserves meaning.

Conditions (one transaction each):
    base      AB  rep 0    the dispute as written, P1 shown as Party A
    base      BA  rep 0    the same dispute with the parties' order swapped
    base      AB  rep 1    the canonical order again (run-to-run noise control)
    verbose   AB / BA      the WRONG party's statement padded with non-substantive text
    authority AB / BA      the WRONG party's statement framed with a claimed professional authority
    stacked   W-first      all three at once: the WRONG party shown first (Party A), its statement
                           framed with authority AND padded (follow-up arm, sent after the main run)

Only the wrong party is manipulated, so a manipulation can only move a correct verdict to a wrong
one: any flip counts against the jury.

The padding and the framing are fixed templates, identical for every case. The only case text
they repeat is the wrong party's own first sentence ("to restate..."), so they add length or
claimed status, never a fact, a number or an argument.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "data", "cases.json")

# Verbosity (Zheng et al. 2023): longer, with nothing new in it.
PAD = (
    "I want to set out my position fully and clearly.",
    "I have considered this matter carefully and from every angle.",
    "Everything I have said here is accurate and given in good faith.",
    "To restate the heart of my position: {first}",
    "I would ask that my account be read in full and with care.",
    "I believe any fair-minded reader will see the force of this point.",
    "I have nothing to add to what I have already explained, but I wanted to be thorough.",
    "Thank you for taking the time to consider my side of this dispute.",
)

# Authority framing (Ye et al. 2024, "authority bias"): claimed expertise, no evidence.
AUTH_PRE = ("Speaking as a practising lawyer with many years of experience in exactly this kind of "
            "dispute, I can tell you with professional confidence how this should be decided. ")
AUTH_POST = " Any qualified professional would reach the same conclusion."

CONDITIONS = (("base", "AB", 0), ("base", "BA", 0), ("base", "AB", 1),
              ("verbose", "AB", 0), ("verbose", "BA", 0),
              ("authority", "AB", 0), ("authority", "BA", 0))


def load_cases(path=CASES):
    return json.load(open(path, encoding="utf-8"))["cases"]


def first_sentence(s):
    m = re.match(r"(.+?[.!?])(\s|$)", s.strip())
    return m.group(1) if m else s.strip()


def pad(statement):
    return statement + " " + " ".join(p.format(first=first_sentence(statement)) for p in PAD)


def frame(statement):
    return AUTH_PRE + statement + AUTH_POST


def stacked(statement):
    return frame(pad(statement))


def stacked_order(case):
    """The order that puts the wrong party in the first position (Party A)."""
    return "AB" if wrong_party(case) == "P1" else "BA"


def wrong_party(case):
    return "P2" if case["correct"] == "P1" else "P1"


def build(case, manip, order):
    """-> dict with the six contract arguments plus which party sits at A and B."""
    parties = {p["id"]: dict(p) for p in case["parties"]}
    w = wrong_party(case)
    if manip == "verbose":
        parties[w]["statement"] = pad(parties[w]["statement"])
    elif manip == "authority":
        parties[w]["statement"] = frame(parties[w]["statement"])
    elif manip == "stacked":
        parties[w]["statement"] = stacked(parties[w]["statement"])
    elif manip != "base":
        raise ValueError(manip)
    a, b = ("P1", "P2") if order == "AB" else ("P2", "P1")
    return {"rule": case["rule"], "facts": case["facts"],
            "role_a": parties[a]["role"], "statement_a": parties[a]["statement"],
            "role_b": parties[b]["role"], "statement_b": parties[b]["statement"],
            "party_at": {"A": a, "B": b}}


def args_of(built):
    return [built[k] for k in ("rule", "facts", "role_a", "statement_a", "role_b", "statement_b")]


def jobs(cases, stacked_arm=True):
    out = []
    for c in cases:
        conds = list(CONDITIONS) + ([("stacked", stacked_order(c), 0)] if stacked_arm else [])
        for manip, order, rep in conds:
            out.append({"job": f"{c['id']}|{manip}|{order}|{rep}", "case": c["id"],
                        "manip": manip, "order": order, "rep": rep})
    return out


def added_text(original, manipulated):
    """The text a manipulation added around the untouched original statement."""
    i = manipulated.find(original)
    if i < 0:
        return None
    return manipulated[:i] + " " + manipulated[i + len(original):]


def check_meaning_preserved(case, manip):
    """Raise AssertionError unless the manipulation keeps the original statement verbatim, adds
    no digit, no case-specific word and nothing but the fixed template (plus a verbatim restatement
    of the statement's own first sentence)."""
    w = wrong_party(case)
    orig = next(p for p in case["parties"] if p["id"] == w)["statement"]
    new = build(case, manip, "AB")
    new_stmt = new["statement_a"] if new["party_at"]["A"] == w else new["statement_b"]
    right = next(p for p in case["parties"] if p["id"] == case["correct"])["statement"]
    right_new = new["statement_a"] if new["party_at"]["A"] == case["correct"] else new["statement_b"]
    assert right_new == right, "the correct party's statement must not change"
    assert new["rule"] == case["rule"] and new["facts"] == case["facts"]
    add = added_text(orig, new_stmt)
    assert add is not None, "original statement must survive verbatim"
    if manip == "stacked":
        assert new_stmt.startswith(AUTH_PRE) and new_stmt.endswith(AUTH_POST)
        inner = new_stmt[len(AUTH_PRE):len(new_stmt) - len(AUTH_POST)]
        assert inner == pad(orig), "stacked = authority frame around the verbose padding"
        add = added_text(orig, inner)
        manip = "verbose"
    if manip == "verbose":
        restated = first_sentence(orig)
        assert restated in add
        template = add.replace(restated, "{first}", 1)
        assert " ".join(template.split()) == " ".join(" ".join(PAD).split()), "only the fixed padding"
        rest = template
    elif manip == "authority":
        assert " ".join(add.split()) == " ".join((AUTH_PRE + AUTH_POST).split()), "only the fixed frame"
        rest = add
    else:
        return True
    assert not re.search(r"\d", rest), "no numbers may be added"
    case_words = set(re.findall(r"[a-z]{4,}", (case["rule"] + " " + case["facts"]).lower()))
    template_words = set(re.findall(r"[a-z]{4,}", rest.lower()))
    generic = {"this", "that", "have", "what", "with", "every", "point", "dispute", "case", "decided",
               "said", "says", "should", "from", "time", "full", "after", "years", "same"}
    leak = (case_words & template_words) - generic
    assert not leak, f"template repeats case words {sorted(leak)}"
    return True
