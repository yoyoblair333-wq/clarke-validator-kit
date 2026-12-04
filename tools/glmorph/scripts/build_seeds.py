#!/usr/bin/env python3
"""Build seeds/seeds.json: the seed inputs for the three test subjects, read from the kit's own
corpora (never retyped), plus the annotations only an author can give (which units are
independent, which names do not matter).

    python scripts/build_seeds.py

Selection rule (fixed before any live call):
  jury_judge   4 'rule' items of research/jury-vs-single: two the jury decided unanimously in round 0
               (rule-a9070b4e, rule-3626e3fd) and two where at least one validator disagreed
               (rule-8f9bed6a, rule-b08be018), so dissent can be compared with flips. All four
               name people or companies and state amounts.
  eq_bench     all three extraction items (e1-e3) of research/equivalence-benchmark's corpus,
               method extract(text, "strict_canonical").
  proposal_guard  four ENS proposals of integrations/proposalguard, each as the real proposal and
               one tampered twin (same description, different actions): the four shortest
               descriptions among proposals with a tampered twin, EP1.7, EP4.3, EP6.7 and EP6.20.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(ROOT, "seeds", "seeds.json")

JURY = os.path.join(KIT, "research", "jury-vs-single", "data", "items.jsonl")
EQ = os.path.join(KIT, "research", "equivalence-benchmark", "scripts", "corpus.py")
PG = os.path.join(KIT, "integrations", "proposalguard", "data", "dataset.json")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def split_spec(text, units, sep=" "):
    joined = sep.join(units)
    i = text.index(joined)
    return {"prefix": text[:i], "units": units, "sep": sep, "suffix": text[i + len(joined):]}


def jury_seeds():
    items = {json.loads(x)["id"]: json.loads(x) for x in open(JURY)}
    spec = {
        "rule-a9070b4e": {"units": ["Amelia is from Minnesota.", "James is from Michigan.", "Henry is from Delaware.",
                                    "Oliver is from North Dakota."],
                          "names": {"Amelia": "Grace", "James": "Kwame", "Henry": "Mateo", "Oliver": "Lars"},
                          "baseline_r0_disagree": 0},
        "rule-3626e3fd": {"units": ["Charlotte is from Delaware.", "James is from West Virginia.", "Ava is from Pennsylvania.",
                                    "Noah is from West Virginia."],
                          "names": {"Charlotte": "Priya", "James": "Kwame", "Ava": "Aiko", "Noah": "Omar"},
                          "baseline_r0_disagree": 0},
        "rule-8f9bed6a": {"units": ["The UCC (through Article 2) governs the sale of goods, which are defined as moveable "
                                    "tangible things (cars, apples, books, etc.), whereas the common law governs contracts "
                                    "for real estate and services.",
                                    "For the following contracts, determine if they are governed by the UCC or by common law."],
                          "names": {"William": "Tunde", "Sophia": "Elena"}, "baseline_r0_disagree": 3},
        "rule-b08be018": {"units": ["16 C.F.R. § 310.3(a)(1)", "16 C.F.R. § 310.3(a)(2)"], "sep": " and ",
                          "names": {"Acme Toys": "Birchwood Toys"}, "baseline_r0_disagree": 1},
    }
    out = []
    for iid, s in spec.items():
        it = items[iid]
        out.append({"id": iid, "text": it["text"], "question": it["question"], "gold": it["gold"],
                    "ctx": {"reorder": split_spec(it["text"], s["units"], s.get("sep", " ")), "names": s["names"]},
                    "baseline_r0_disagree": s["baseline_r0_disagree"],
                    "source": "research/jury-vs-single/data/items.jsonl#" + iid})
    return out


def eq_seeds():
    ns = {}
    exec(compile(open(EQ).read(), EQ, "exec"), ns)
    units = {
        "e1": ["1. Term. This Agreement begins on the Effective Date and continues month to month.",
               "2. Termination. Either party may terminate this Agreement by giving the other party 30 days' written notice.",
               "3. Fees. Fees are payable monthly in advance."],
        "e2": ["Section 9.2 Termination for Convenience. The Customer may terminate the Services for convenience upon "
               "sixty (60) days prior written notice to the Provider.",
               "Section 9.3 Effect of Termination. Upon termination, all unpaid fees become due within 15 days of the "
               "invoice date."],
        "e3": ["The Supplier shall respond to support tickets within 10 business days and shall issue invoices no later "
               "than 5 days after month end.",
               "Either party may end this agreement for any reason by providing 90 days advance written notice, provided "
               "that no notice may be given during the first 12 months of the term."],
    }
    out = []
    for it in ns["EXTRACT"]:
        out.append({"id": it["id"], "text": it["text"], "gold": str(it["days"]),
                    "ctx": {"reorder": split_spec(it["text"], units[it["id"]])},
                    "source": "research/equivalence-benchmark/scripts/corpus.py#EXTRACT/" + it["id"]})
    return out


def pg_seeds():
    items = {x["id"]: x for x in json.load(open(PG))["items"]}
    pairs = [("real-EP1.7", "tamper-EP1.7-recipient"), ("real-EP6.20", "tamper-EP6.20-amount_x1000"),
             ("real-EP4.3", "tamper-EP4.3-recipient_known"), ("real-EP6.7", "tamper-EP6.7-extra_transfer")]
    names = {"6.7": {"Kred Pty": "Birchwood Pty", "XYZ": "Northwind"}}
    out = []
    for pair in pairs:
        for iid in pair:
            it = items[iid]
            ctx = {}
            if it["ep"] in names:
                ctx["names"] = names[it["ep"]]
            out.append({"id": iid, "text": it["description"], "gold": it["truth"],
                        "actions": [{k: a[k] for k in ("target", "value", "calldata")} for a in it["actions"]],
                        "ctx": ctx, "source": "integrations/proposalguard/data/dataset.json#" + iid})
    return out


def main():
    seeds = {
        "built_by": "tools/glmorph/scripts/build_seeds.py",
        "sources": {"jury_judge": {"path": "research/jury-vs-single/data/items.jsonl", "sha256": sha(JURY)},
                    "eq_bench": {"path": "research/equivalence-benchmark/scripts/corpus.py", "sha256": sha(EQ)},
                    "proposal_guard": {"path": "integrations/proposalguard/data/dataset.json", "sha256": sha(PG)}},
        "subjects": {"jury_judge": jury_seeds(), "eq_bench": eq_seeds(), "proposal_guard": pg_seeds()},
    }
    sys.path.insert(0, ROOT)
    from glmorph.relations import RELATIONS
    for subj, ss in seeds["subjects"].items():           # fail now if any relation breaks on a seed
        for s in ss:
            for r in RELATIONS.values():
                r.apply(s["text"], s["ctx"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(seeds, f, indent=1, ensure_ascii=False)
    print("wrote", OUT, {k: len(v) for k, v in seeds["subjects"].items()})


if __name__ == "__main__":
    main()
