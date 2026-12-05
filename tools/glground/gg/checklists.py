"""Element checklists, written from data/blind_questions.json only (question text; no source text, no gold,
no W / R role). One checklist per distinct question; items that share a question share its checklist.

    python -m gg.checklists commit    write data/checklists.json and data/checklists.commit.json (refuses to
                                      overwrite an existing commit)
    python -m gg.checklists check     re-hash and check every checklist is well formed
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import glground as G  # noqa: E402

DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "checklists.json")
COMMIT = os.path.join(DATA, "checklists.commit.json")


def E(i, t):
    return {"id": i, "text": t}


def AND(*a):
    return {"op": "AND", "args": list(a)}


def OR(*a):
    return {"op": "OR", "args": list(a)}


def C(elements, combine, yes_when=True):
    return {"elements": elements, "combine": combine, "yes_when": yes_when}


ONE = "e1"
CHECKLISTS = {
    # ---------------------------------------------------------------- rule (facts + stated rule)
    "Is there hearsay?": C(
        [E("e1", "The evidence is a statement (oral, written or assertive conduct) made outside the current trial or hearing."),
         E("e2", "That statement is offered to prove the truth of the matter it asserts.")],
        AND("e1", "e2")),
    "Is there diversity jurisdiction?": C(
        [E("e1", "No plaintiff is a citizen of the same state as any defendant (complete diversity of citizenship)."),
         E("e2", "The amount in controversy exceeds $75,000.")],
        AND("e1", "e2")),
    "Is there personal jurisdiction?": C(
        [E("e1", "The defendant is domiciled in, or is a citizen or resident of, the forum state."),
         E("e2", "The defendant purposefully established contacts with the forum state (for example did business, "
                 "sold, shipped, travelled or acted there)."),
         E("e3", "The claim arises out of or relates to the defendant's contacts with the forum state.")],
        OR("e1", AND("e2", "e3"))),
    "Is this a violation of the Telemarketing Sales Rule?": C(
        [E("e1", "The seller or caller is a seller or telemarketer subject to the Telemarketing Sales Rule."),
         E("e2", "Before the customer paid or agreed, the seller failed to disclose a required material term "
                 "(total cost, quantity, a material restriction or condition, or the refund policy)."),
         E("e3", "The seller misrepresented a material fact (such as cost, quantity, characteristics, "
                 "restrictions or refund policy).")],
        AND("e1", OR("e2", "e3"))),
    "Is this contract governed by the UCC (Article 2) rather than the common law?": C(
        [E("e1", "The contract's predominant purpose is the sale of goods (movable tangible things) rather than "
                 "services, real estate or intangible rights.")],
        ONE),
    # ---------------------------------------------------------------- merger (definition of Knowledge)
    "Does this merger-agreement definition of Knowledge include constructive knowledge (what the named people "
    "would or should know after reasonable inquiry), rather than only their actual knowledge?": C(
        [E("e1", "The definition counts what the named people would learn after (due, reasonable or diligent) "
                 "inquiry or investigation."),
         E("e2", "The definition counts what the named people should have known or would reasonably be expected "
                 "to know.")],
        OR("e1", "e2")),
    # ---------------------------------------------------------------- nli (contract NLI hypotheses)
    "Is it true that the clause provides that Confidential Information may include verbally conveyed information?": C(
        [E("e1", "Confidential Information can include information disclosed orally or verbally.")], ONE),
    "Is it true that the clause provides that all Confidential Information shall be expressly identified by the "
    "Disclosing Party?": C(
        [E("e1", "Information counts as Confidential Information only if the Disclosing Party marks, designates, "
                 "labels or otherwise expressly identifies it as confidential.")], ONE),
    "Is it true that the clause provides that ome obligations of Agreement may survive termination of Agreement?": C(
        [E("e1", "At least one obligation continues after the Agreement terminates or expires.")], ONE),
    "Is it true that the clause provides that the Receiving Party may acquire information similar to Confidential "
    "Information from a third party?": C(
        [E("e1", "Information the Receiving Party lawfully receives from a third party is excluded from, or "
                 "permitted despite, the confidentiality obligations.")], ONE),
    "Is it true that the clause provides that the Receiving Party may independently develop information similar to "
    "Confidential Information?": C(
        [E("e1", "Information the Receiving Party independently develops is excluded from, or permitted despite, "
                 "the confidentiality obligations.")], ONE),
    "Is it true that the clause provides that the Receiving Party may share some Confidential Information with some "
    "of Receiving Party's employees?": C(
        [E("e1", "The Receiving Party may disclose Confidential Information to its employees, staff or personnel.")],
        ONE),
    "Is it true that the clause provides that the Receiving Party may share some Confidential Information with some "
    "third-parties (including consultants, agents and professional advisors)?": C(
        [E("e1", "The Receiving Party may disclose Confidential Information to consultants, agents, professional "
                 "advisors, contractors or other third parties.")], ONE),
    "Is it true that the clause provides that the Receiving Party shall destroy or return some Confidential "
    "Information upon the termination of Agreement?": C(
        [E("e1", "The Receiving Party must return or destroy Confidential Information."),
         E("e2", "That return or destruction is required on termination or expiration of the Agreement.")],
        AND("e1", "e2")),
    "Is it true that the clause provides that the Receiving Party shall not disclose the fact that Agreement was "
    "agreed or negotiated?": C(
        [E("e1", "The Receiving Party must keep confidential the existence or terms of the Agreement, or the fact "
                 "that discussions or negotiations took place.")], ONE),
    "Is it true that the clause provides that the Receiving Party shall not use any Confidential Information for any "
    "purpose other than the purposes stated in Agreement?": C(
        [E("e1", "The Receiving Party may use Confidential Information only for the purpose stated in the "
                 "Agreement, or must not use it for any other purpose.")], ONE),
    "Is it true that the clause provides that the Receiving Party shall notify Disclosing Party in case Receiving "
    "Party is required by law, regulation or judicial process to disclose any Confidential Information?": C(
        [E("e1", "The text addresses disclosure of Confidential Information required by law, regulation, court "
                 "order or legal process."),
         E("e2", "In that case the Receiving Party must notify or inform the Disclosing Party.")],
        AND("e1", "e2")),
    # ---------------------------------------------------------------- clause (CUAD categories)
    "Does the clause describe a license grant by affiliates of the licensor or that includes intellectual property "
    "of affiliates of the licensor?": C(
        [E("e1", "An affiliate of the licensor grants a license."),
         E("e2", "The licensed rights include intellectual property owned or controlled by an affiliate of the "
                 "licensor.")],
        OR("e1", "e2")),
    "Does the clause limit the ability of a party to transfer the license being granted to a third party?": C(
        [E("e1", "A license granted in the text is restricted from being assigned, transferred or sublicensed "
                 "(for example non-transferable, non-assignable, or only with consent).")], ONE),
    "Does the clause mention exceptions or carveouts to Non-Compete, Exclusivity and No-Solicit of Customers?": C(
        [E("e1", "The text states an exception or carve-out to a non-compete, exclusivity or no-solicitation-of-"
                 "customers restriction.")], ONE),
    "Does the clause place a restriction on the ability of a party to raise or reduce prices of technology, goods, "
    "or services provided?": C(
        [E("e1", "A party's ability to raise or lower prices is restricted (fixed prices, caps or limits on "
                 "increases, minimum prices, or most-favoured pricing).")], ONE),
    "Does the clause provide for joint or shared ownership of intellectual property between the parties to the "
    "contract?": C(
        [E("e1", "Intellectual property is jointly owned or co-owned by the parties.")], ONE),
    "Does the clause require a party to share revenue or profit with the counterparty for any technology, goods, or "
    "services?": C(
        [E("e1", "A party must pay the counterparty a share or percentage of revenue, sales or profit (including "
                 "royalties calculated on sales).")], ONE),
    "Does the clause specify a license grant that is irrevocable or perpetual?": C(
        [E("e1", "The text grants a license."),
         E("e2", "The license is irrevocable."),
         E("e3", "The license is perpetual (no end date).")],
        AND("e1", OR("e2", "e3"))),
    "Does the clause specify exclusive dealing commitment with the counterparty? This includes a commitment to "
    "procure all “requirements” from one party, a prohibition on licensing or selling technology, goods or "
    "services to third parties, or a prohibition on working with other parties, during or after the contract.": C(
        [E("e1", "A party must buy all, or a fixed share, of its requirements from the counterparty."),
         E("e2", "A party is prohibited from licensing or selling the technology, goods or services to third parties."),
         E("e3", "A party is prohibited from working with other parties, or is appointed as the exclusive partner.")],
        OR("e1", "e2", "e3")),
    "Does the clause specify the date upon which the initial term expires?": C(
        [E("e1", "The text states when the initial term ends (a date, or a period counted from a stated start "
                 "such as the Effective Date).")], ONE),
    "Does the clause specify which state/country's law governs the contract?": C(
        [E("e1", "The text names a state or country whose law governs the contract.")], ONE),
    "Is a party restricted from contesting the validity of the counterparty’s ownership of intellectual property "
    "or otherwise bringing a claim against the counterparty for matters unrelated to the contract?": C(
        [E("e1", "A party is restricted from contesting the validity of the counterparty's ownership of "
                 "intellectual property."),
         E("e2", "A party is restricted from bringing claims against the counterparty for matters unrelated to "
                 "the contract.")],
        OR("e1", "e2")),
}


def qsha(q: str) -> str:
    return hashlib.sha256(q.encode("utf-8")).hexdigest()


def build() -> dict:
    blind = json.load(open(os.path.join(DATA, "blind_questions.json"), encoding="utf-8"))
    missing = sorted({r["question"] for r in blind} - set(CHECKLISTS))
    extra = sorted(set(CHECKLISTS) - {r["question"] for r in blind})
    if missing or extra:
        raise SystemExit("checklists do not match the blind questions: missing %r extra %r" % (missing, extra))
    for q, cl in CHECKLISTS.items():
        probs = G.gg_checklist_check(cl)
        assert not probs, (q, probs)
    return {"schema": "glground.checklists.v1",
            "written_from": "data/blind_questions.json (id, type, question only)",
            "blind_sha256": hashlib.sha256(open(os.path.join(DATA, "blind_questions.json"), "rb").read()).hexdigest(),
            "by_question": {qsha(q): {"question": q, "checklist": cl} for q, cl in sorted(CHECKLISTS.items())},
            "items": {r["id"]: qsha(r["question"]) for r in sorted(blind, key=lambda r: r["id"])}}


def load() -> dict:
    return json.load(open(OUT, encoding="utf-8"))


def checklist_for(item_id: str, d=None) -> dict:
    d = d or load()
    return d["by_question"][d["items"][item_id]]["checklist"]


def main(argv):
    cmd = argv[0] if argv else "check"
    if cmd == "commit":
        if os.path.exists(COMMIT):
            print("REFUSING: checklists already committed")
            return 2
        d = build()
        raw = (json.dumps(d, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        open(OUT, "wb").write(raw)
        c = {"file": "data/checklists.json", "sha256": hashlib.sha256(raw).hexdigest(),
             "committed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "n_checklists": len(d["by_question"]), "n_items": len(d["items"]),
             "statement": "written from question text only, before any per-item W/R role, gold label or source "
                          "text was read"}
        json.dump(c, open(COMMIT, "w"), indent=1, sort_keys=True)
        print("committed", c["sha256"], c["committed_utc"])
        return 0
    c = json.load(open(COMMIT))
    got = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    ok = got == c["sha256"] and all(not G.gg_checklist_check(v["checklist"]) for v in load()["by_question"].values())
    print("checklists:", "OK" if ok else "CHANGED", got)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
