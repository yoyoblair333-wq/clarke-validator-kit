#!/usr/bin/env python3
"""
Build the labelled item set (data/items.jsonl) from a local clone of LegalBench.

    git clone https://github.com/HazyResearch/legalbench /tmp/lb   # pinned: see LEGALBENCH_COMMIT
    python -I scripts/build_corpus.py /tmp/lb

Run with -I: the clone is downloaded data, and only .tsv/.md files are read from it (no code).
Every task used is licensed CC BY 4.0 by its creator (checked from the task README; the licence
line is re-read and asserted here). Selection is deterministic (fixed seed), balanced yes/no,
and filtered for unambiguous gold labels as described per task type below. Items dropped by
the filters, and why, go to data/excluded.csv.
"""
import csv
import hashlib
import json
import os
import random
import re
import subprocess
import sys

LEGALBENCH_COMMIT = "b46bf4ffae90524b2b72aaa30e7745fe9db64481"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
PER_TYPE = 22
SEED = 20261204
CC_BY = re.compile(r"\*\*License\*\*:\s*\[CC\s*By\s*4\.0\]", re.I)

# Manual review (author, 4 Dec 2026): items whose gold label I could not defend from the text
# alone are dropped before sampling. Keyed by (task, LegalBench index).
MANUAL_DROP = {
    ("cuad_ip_ownership_assignment", "1"): "manual: text is about liabilities, not IP becoming the counterparty's property",
    ("cuad_uncapped_liability", "0"): "manual: an exclusion list 'subject to' other clauses; uncapped only by inference",
    ("cuad_competitive_restriction_exception", "1"): "manual: carve-out from an IP grant, not clearly from a non-compete/exclusivity",
    ("cuad_rofr-rofo-rofn", "1"): "manual: an option to buy on termination, not clearly a first-refusal/offer right",
    ("contract_nli_permissible_post-agreement_possession", "2"): "manual: the deciding sentence (5.2) is cut off",
    ("cuad_uncapped_liability", "1"): "manual: an injunction remedy, not a statement about a liability cap",
    ("cuad_minimum_commitment", "0"): "manual: a minimum shelf life, not a minimum order or purchase commitment",
    ("cuad_governing_law", "2"): "manual: names an arbitration venue, not a governing law",
    ("cuad_rofr-rofo-rofn", "0"): "manual: a notice duty; the first-offer right is only implied by a cross-reference",
    ("cuad_no-solicit_of_employees", "0"): "manual: only the carve-out, not the restriction itself",
    ("contract_nli_sharing_with_employees", "3"): "manual: liability for employees' breaches; permission to share only implied",
    ("contract_nli_permissible_copy", "1"): "manual: the copy permission sits in a parenthetical of a cut-off sentence",
    ("cuad_competitive_restriction_exception", "0"): "manual: the sentence is cut off before the carve-out",
    ("contract_nli_sharing_with_third-parties", "3"): "manual: advisers may join the agreement; permission to share only implied",
    ("cuad_joint_ip_ownership", "2"): "manual: a definition of Joint Work, cut off before any ownership term",
}


def rows(lb, task, split="train.tsv"):
    with open(os.path.join(lb, "tasks", task, split), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def readme(lb, task):
    return open(os.path.join(lb, "tasks", task, "README.md")).read()


def licence_ok(lb, task):
    return bool(CC_BY.search(readme(lb, task)))


def task_question(lb, task):
    """The '### ...' line of the task README: the task creator's own question wording."""
    m = re.search(r"^###\s*(.+)$", readme(lb, task), re.M)
    return m.group(1).strip() if m else rule_paragraph(lb, task)


def rule_paragraph(lb, task):
    return open(os.path.join(lb, "tasks", task, "base_prompt.txt")).read().split("\n\n")[0].strip()


# The contract accepts questions of at most 400 characters. One CUAD question (exclusivity, 410
# characters) is longer; its second sentence is shortened here, keeping every element. This was
# found after the first live pass, whose two exclusivity calls were rejected by the contract's
# input check (see docs/LIVE_EVIDENCE.md); those items were then re-sent with this wording.
SHORTER = {
    "cuad_exclusivity": "Does the clause specify exclusive dealing commitment with the counterparty? This includes "
                        "a commitment to procure all \u201crequirements\u201d from one party, a prohibition on licensing or "
                        "selling technology, goods or services to third parties, or a prohibition on working with "
                        "other parties, during or after the contract.",
}


def clean(s):
    return " ".join(str(s).split())


def to_yes_no_question(q):
    """'Classify if the clause gives ...' -> 'Does the clause give ...?' style, kept close to the
    creator's wording."""
    q = q.rstrip(".")
    for pre in ("Classify if ", "Identify if ", "Classify whether ", "Identify whether "):
        if q.startswith(pre):
            return "Is it true that " + q[len(pre):] + "?"
    return q + "?"


def item(type_, task, idx, question, text, gold, extra=None):
    d = {"type": type_, "source_task": task, "source_index": str(idx), "licence": "CC BY 4.0",
         "question": clean(question), "text": clean(text), "gold": gold}
    d.update(extra or {})
    d["id"] = type_ + "-" + hashlib.sha256((task + "|" + str(idx)).encode()).hexdigest()[:8]
    return d


def order_key(c):
    """Stable pseudo-random order: dropping one item replaces it with the next, nothing else moves."""
    return hashlib.sha256(f"{SEED}|{c['id']}".encode()).hexdigest()


def balanced(cands, n, rnd):
    yes = sorted((c for c in cands if c["gold"] == "yes"), key=order_key)
    no = sorted((c for c in cands if c["gold"] == "no"), key=order_key)
    k = n // 2
    return yes[:k] + no[:n - k]


def spread(cands, n, rnd):
    """Balanced yes/no and spread over as many source tasks as possible (round-robin)."""
    by = {}
    for c in cands:
        by.setdefault((c["gold"], c["source_task"]), []).append(c)
    for v in by.values():
        v.sort(key=order_key, reverse=True)          # pop() takes the smallest key first
    out = []
    for gold, k in (("yes", n // 2), ("no", n - n // 2)):
        keys = sorted((t for g, t in by if g == gold),
                      key=lambda t: hashlib.sha256(f"{SEED}|{t}".encode()).hexdigest())
        picked, i = [], 0
        while len(picked) < k and any(by[(gold, t)] for t in keys):
            t = keys[i % len(keys)]
            if by[(gold, t)]:
                picked.append(by[(gold, t)].pop())
            i += 1
        out += picked
    return out


def main():
    lb = sys.argv[1]
    head = subprocess.run(["git", "-C", lb, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != LEGALBENCH_COMMIT:
        print(f"warning: LegalBench clone is at {head}, corpus was built from {LEGALBENCH_COMMIT}")
    rnd = random.Random(SEED)
    excluded = []
    tasks = sorted(os.listdir(os.path.join(lb, "tasks")))

    def keep(task, idx, reason=None):
        r = MANUAL_DROP.get((task, str(idx))) or reason
        if r:
            excluded.append({"source_task": task, "source_index": str(idx), "reason": r})
            return False
        return True

    # 1. clause: CUAD clause classification (Atticus Project), expert-annotated
    clause = []
    for t in tasks:
        if t.startswith("cuad_") and licence_ok(lb, t):
            q = SHORTER.get(t) or rule_paragraph(lb, t)   # CUAD's base prompt opens with the yes/no question
            for r in rows(lb, t):
                if keep(t, r["index"]):
                    clause.append(item("clause", t, r["index"], q, r["text"], r["answer"].strip().lower()))
    # 2. nli: ContractNLI (Koreeda & Manning 2021), hypothesis vs NDA excerpt
    nli = []
    for t in tasks:
        if t.startswith("contract_nli_") and licence_ok(lb, t):
            q = to_yes_no_question(task_question(lb, t))
            for r in rows(lb, t):
                if keep(t, r["index"]):
                    nli.append(item("nli", t, r["index"], q, r["text"], r["answer"].strip().lower()))
    # 3. merger: MAUD "what counts as Knowledge" (actual = no, constructive = yes). Kept only when
    #    the gold label agrees with an explicit textual cue, so the label is not a judgement call.
    merger = []
    t = "maud_knowledge_definition"
    assert licence_ok(lb, t)
    cue = re.compile(r"reasonable (inquiry|investigation|due inquiry)|due inquiry|should (have|reasonably)|"
                     r"would reasonably|reasonably (be )?expected to (have )?know|constructive", re.I)
    q = ("Does this merger-agreement definition of Knowledge include constructive knowledge (what the "
         "named people would or should know after reasonable inquiry), rather than only their actual knowledge?")
    for r in rows(lb, t, "test.tsv"):
        txt = clean(r["text"])
        gold = {"A": "no", "B": "yes"}.get(r["answer"].strip())
        why = None
        if gold is None:
            why = "answer is not A or B"
        elif "knowledge" not in txt[:60].lower() and "know" not in txt[:60].lower():
            why = "segment does not start with the Knowledge definition"
        elif len(txt) > 900:
            why = "segment longer than 900 characters"
        elif (gold == "yes") != bool(cue.search(txt)):
            why = "gold label does not match an explicit inquiry/constructive cue"
        if keep(t, r["index"], why):
            merger.append(item("merger", t, r["index"], q, txt, gold))
    # 4. rule: short rule-application questions with a stated rule and invented facts
    rule = []
    specs = {
        "hearsay": ("Is there hearsay?", lambda r: r["text"], lambda a: a),
        "personal_jurisdiction": ("Is there personal jurisdiction?", lambda r: r["text"], lambda a: a),
        "telemarketing_sales_rule": ("Is this a violation of the Telemarketing Sales Rule?", lambda r: r["text"], lambda a: a),
        "diversity_6": ("Is there diversity jurisdiction?", lambda r: r["text"], lambda a: a),
        "ucc_v_common_law": ("Is this contract governed by the UCC (Article 2) rather than the common law?",
                             lambda r: r["contract"], lambda a: "yes" if a.strip() == "UCC" else "no"),
    }
    for t, (q, get_text, lab) in specs.items():
        assert licence_ok(lb, t), t
        rp = rule_paragraph(lb, t)
        for r in rows(lb, t):
            facts = re.sub(r"\s*(Is there [a-z ]+\?|Is this (a violation of the Telemarketing Sales Rule|contract governed by the UCC or the common law)\?)\s*$",
                           "", clean(get_text(r)).strip('"'))
            ans = lab(r["answer"]).strip().lower()
            if keep(t, r["index"]):
                rule.append(item("rule", t, r["index"], q, "Rule: " + rp + " Facts: " + facts, ans))

    items = (spread(clause, PER_TYPE, rnd) + spread(nli, PER_TYPE, rnd) + balanced(merger, PER_TYPE, rnd)
             + spread(rule, PER_TYPE, rnd))
    assert len({i["id"] for i in items}) == len(items)
    items.sort(key=order_key)
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "items.jsonl"), "w") as f:
        for i in items:
            f.write(json.dumps(i) + "\n")
    with open(os.path.join(DATA, "excluded.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["source_task", "source_index", "reason"])
        w.writeheader()
        w.writerows(excluded)
    pools = {"clause": clause, "nli": nli, "merger": merger, "rule": rule}
    for k, v in pools.items():
        sel = [i for i in items if i["type"] == k]
        print(f"{k:7s} pool {len(v):4d}  selected {len(sel)}  yes {sum(i['gold']=='yes' for i in sel)}  "
              f"tasks {len({i['source_task'] for i in sel})}  max chars {max(len(i['text']) for i in sel)}")
    print(len(items), "items;", len(excluded), "excluded")


if __name__ == "__main__":
    main()
