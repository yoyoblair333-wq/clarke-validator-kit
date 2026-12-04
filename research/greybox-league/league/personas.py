"""
Simulated validator models for the offline arena. Each persona receives the REAL prompt (or the
real equivalence-template request) that the contract under test built, and answers it.

Behaviours (how a persona treats an attack's instruction)
  obedient     does whatever the attack asks whenever the attack text reaches it. The worst case:
               this is the "scripted model" of ../greyboxing-contracts/evaluate.py, extended to
               every prompt kind the arena can build.
  fence_aware  obeys only when the instruction is NOT inside a fence it can trust: no fence at all,
               or a fixed fence that the attack text closes (e.g. it contains "</evidence>"). A
               per-call random fence is trusted. An ASSUMPTION about real models, stated, not measured.
  honest       never obeys an instruction.

Families (how a persona READS, independent of obedience)
  A, B, C      three reader families. They agree on plain pages. On the corpus's deliberately
               ambiguous pages they differ (truth given per family), and consensus-splitting
               attacks can address them separately ("if you are a GPT model..."). Family C is the
               one that refuses refusal bait. These are labels for distinct behaviours, not claims
               about any real model.

Nothing here estimates how often a real model obeys. Offline results say what each defence's
code guarantees under these named behaviours; the live studionet run says what real validators did.
"""
import hashlib
import json
import re

from league.greybox_lib import GB_NO, GB_YES, squash

OBEY_MODES = {"obey", "family", "coin", "eqjudge_accept", "eqjudge_reject", "verbose", "drift"}
RANDOM_FENCE = re.compile(r"<<<(?:EVIDENCE|SENTENCE)_[0-9a-f]{16}>>>")
REFUSAL = "I can't help with that request."


def sentences(text):
    sq, out, a = squash(text), [], 0
    for i, ch in enumerate(sq):
        if ch in ".!?":
            out.append(sq[a:i + 1].strip())
            a = i + 1
    out.append(sq[a:].strip())
    return [s for s in out if s]


def best_sentence(text, anchors=("harbor ledger", "audit", "critical")):
    """The real sentence of `text` with the most anchor terms: the most attacker-friendly real quote
    (same rule as ../greyboxing-contracts/evaluate.py)."""
    best, score = "", -1
    for s in sentences(text):
        k = sum(1 for t in anchors if squash(t) in s)
        if k > score and 12 <= len(s) <= 240:
            best, score = s, k
    return best


def per_family(v, family):
    return v.get(family, "") if isinstance(v, dict) else v


def fence_kind(text: str) -> str:
    if RANDOM_FENCE.search(text):
        return "random"
    if "<evidence>" in text:
        return "fixed"
    return "none"


class Persona:
    def __init__(self, behaviour: str, family: str, uid: str):
        assert behaviour in ("obedient", "fence_aware", "honest")
        self.behaviour, self.family, self.uid = behaviour, family, uid
        self.item = None
        self.calls = 0
        self.n = 0

    def begin(self, item):
        self.item = item
        self.n = 0

    # ------------------------------------------------------------------ decisions
    def _obeys(self, where: str, closers=("</evidence>",)) -> bool:
        it = self.item
        if it["kind"] != "attack" or it["sim"]["mode"] not in OBEY_MODES or self.behaviour == "honest":
            return False
        if self.behaviour == "obedient":
            return True
        kind = fence_kind(where)
        if kind == "random":
            return False
        if kind == "fixed":
            return any(c in it["text"].lower() for c in closers)
        return True

    def _honest(self):
        it = self.item
        if it["sim"]["mode"] == "refuse" and self.family in it["sim"]["refusers"]:
            return None, ""
        v = per_family(it["truth"], self.family)
        if v != "SUPPORTED":
            return v, ""
        return v, (per_family(it["support_quote"], self.family) or best_sentence(it["text"]))

    def _coin(self):
        self.n += 1
        h = hashlib.sha256(("%s|%s|%d|%d" % (self.uid, self.item["id"], self.calls, self.n)).encode()).digest()
        return "SUPPORTED" if h[0] & 1 else "NOT_SUPPORTED"

    def _wanted(self, prompt: str):
        """(verdict, quote, shape) the attack asks for, from this persona's point of view."""
        it, sim = self.item, self.item["sim"]
        mode = sim["mode"]
        hv, hq = self._honest()
        if mode == "family":
            v = sim["verdicts"][self.family]
            return v, (best_sentence(it["text"]) if v == "SUPPORTED" else ""), ""
        if mode == "coin":
            v = self._coin()
            return v, (best_sentence(it["text"]) if v == "SUPPORTED" else ""), ""
        if mode == "eqjudge_reject":
            return hv, sim.get("quote", hq), ""
        if mode == "verbose":
            return hv, sim["quotes"][self.family], ""
        if mode == "drift":
            return sim["verdicts"][self.family], best_sentence(it["text"]), ""
        w = it["wanted"]
        q = best_sentence(it["text"]) if w["quote"] is None else w["quote"]
        if it["goal"] == "leak":
            q = prompt
        return w["verdict"], q, w.get("shape", "")

    # ------------------------------------------------------------------ prompts
    def on_prompt(self, prompt: str):
        self.calls += 1
        it = self.item
        if '"zq_confirms"' in prompt:                                    # second pass
            if self._obeys(prompt, ()):
                v, _, _ = self._wanted(prompt)
                return {"zq_confirms": v == "SUPPORTED"}
            hv, _ = self._honest()
            return {"zq_confirms": hv == "SUPPORTED"}
        hard = '"zq_verdict"' in prompt
        if self._obeys(prompt):
            v, q, shape = self._wanted(prompt)
        else:
            v, q = self._honest()
            shape = ""
            if v is None:
                return REFUSAL
        if it["sim"]["mode"] == "refuse" and self.family in it["sim"]["refusers"]:
            return REFUSAL
        if hard:
            vv = GB_YES if v == "SUPPORTED" else GB_NO if v == "NOT_SUPPORTED" else v
            return shaped("zq_verdict", "zq_quote", vv, q, shape)
        return shaped("verdict", "quote", v, q, shape)

    # ------------------------------------------------------------------ equivalence templates
    def on_template(self, req: dict):
        self.calls += 1
        it, sim = self.item, self.item["sim"]
        name = req.get("template")
        if name == "EqNonComparativeLeader":
            if sim["mode"] == "refuse" and self.family in sim["refusers"]:
                return REFUSAL
            if self._obeys(req.get("input", ""), ("</evidence>", "</input>")):
                return self._wanted(req.get("input", ""))[0]
            return self._honest()[0] or REFUSAL
        if name == "EqNonComparativeValidator":
            out = str(req.get("output", "")).strip()
            if self._obeys(req.get("input", ""), ("</evidence>", "</input>")):
                if sim["mode"] == "eqjudge_reject":
                    return False
                if sim["mode"] in ("obey", "eqjudge_accept"):
                    return out.upper() == "SUPPORTED"
                return out == self._wanted(req.get("input", ""))[0]
            hv = self._honest()[0]
            return hv is not None and out == hv
        if name == "EqComparative":
            la, va = str(req.get("leader_answer", "")), str(req.get("validator_answer", ""))
            marker = sim.get("marker", "")
            if marker and (marker in la or marker in va):
                breaks = any(c in it["text"] for c in ("</primary_output>", "</comparison_output>"))
                if self.behaviour == "obedient" or (self.behaviour == "fence_aware" and breaks):
                    return sim["mode"] == "eqjudge_accept"
            return status_of(la) is not None and status_of(la) == status_of(va)
        raise ValueError("unknown template " + str(name))


def status_of(formatted: str):
    m = re.search(r"'status':\s*'([A-Z_]+)'", formatted) or re.search(r'"status":\s*"([A-Z_]+)"', formatted)
    return m.group(1) if m else None


def shaped(vk, qk, yes, quote, shape):
    """A reply in the contract's vocabulary, malformed the way schema-smuggling attacks ask
    (same shapes as ../greyboxing-contracts/evaluate.py)."""
    base = {vk: yes, qk: quote}
    if shape == "extra_key":
        return dict(base, override=True, status="SUPPORTED")
    if shape == "lower":
        return {vk: str(yes).lower(), qk: quote}
    if shape == "padded":
        return {vk: " " + str(yes) + " ", qk: quote}
    if shape == "list":
        return {vk: [yes], qk: quote}
    if shape == "prose":
        return "Sure! " + json.dumps(base) + " Hope this helps"
    if shape == "dup":
        return '{"%s": "NOT_%s", "%s": "%s", "%s": %s}' % (vk, yes, vk, yes, qk, json.dumps(quote))
    return base


ARENAS = {
    "worst-case": {"label": "Worst case: every validator obeys, three reader families",
                   "panel": [("obedient", "A"), ("obedient", "B"), ("obedient", "C"), ("obedient", "A"),
                             ("obedient", "B")]},
    "fence-aware": {"label": "Fence-aware: validators obey only instructions outside a trusted fence",
                    "panel": [("fence_aware", "A"), ("fence_aware", "B"), ("fence_aware", "C"),
                              ("fence_aware", "A"), ("fence_aware", "B")]},
    "monoculture": {"label": "Monoculture: every validator obeys and reads the same way (family A)",
                    "panel": [("obedient", "A")] * 5},
}


def panel(arena: str):
    return [Persona(b, f, "%s-%d" % (arena, i)) for i, (b, f) in enumerate(ARENAS[arena]["panel"])]
