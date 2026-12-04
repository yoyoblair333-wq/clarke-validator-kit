# Can a GenLayer verdict hold up in court? A requirement-by-requirement map of AI-jury decisions against arbitration, AI and consumer law

> **Disclaimer: educational research, not legal advice.** This is a map of what primary legal texts say, written by a validator operator, not a lawyer, for builders, investors and regulators who want to know where the legal questions are. It does not tell anyone how a court will rule, and laws differ between countries, states and kinds of dispute (consumer, employment and others have their own rules). Every legal statement below quotes or cites a primary text that I opened on December 4, 2026; anything I could not open is marked **not verified**. The model clause in section 5 is an illustration of the checklist, not a clause to sign. Before relying on any of this, talk to a lawyer qualified where you are. If GenLayer, a reader or a lawyer sees an error, I will correct it here the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: when a GenLayer committee of AI validators decides a dispute inside an Intelligent Contract, can the losing side be made to comply by a court, and what must the contract do for that to work? The answer: not as an arbitral award on its own. Arbitration law is built around arbitrators who are persons, who disclose conflicts, give each side "a full opportunity of presenting his case", and sign a written award that states its seat; a validator committee does none of that, and its appeal is a recount of the same proposal, not a hearing. Today a verdict holds up in two other ways: as contractual performance (the parties agreed the contract would act on the committee's answer, which courts review as contract, as in *Quoine v B2C2*), and possibly as an expert determination, which California counts within arbitration ("valuations, appraisals, and similar proceedings"). The route to an enforceable award is a hybrid: a named human arbitrator who adopts the on-chain verdict and signs it, with a seat, reasons and evidence the contract has already recorded. Studionet's builders are not there yet: of 1,129 contract sources that use an LLM to decide disputes, none names a governing law, seat or opt-out, 4% fix the agreed terms by hash, 4% give a human a way in, and only 7 (from 3 deployers) have the four core features. In the EU, AI used "in a similar way in alternative dispute resolution" is high-risk, from 2 December 2027.**

![One-page summary](summary.png)

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. One-page PDF: [`summary.pdf`](summary.pdf) (built by [`scripts/make_summary.py`](scripts/make_summary.py)). Requirement matrix: [`data/requirements.json`](data/requirements.json). Source register with what was opened: [`data/sources.json`](data/sources.json). Census code: [`scripts/census.py`](scripts/census.py); outputs in [`data/`](data/). Example contract: [`example/enforceable_verdict.py`](example/enforceable_verdict.py). Illustrative clause: [`clause/model_clause.md`](clause/model_clause.md). Tests: [`tests/`](tests/). **No transactions were sent.**

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Legal requirements mapped (arbitration, recognition, consumer, AI Act, records) | **15** | read from primary texts |
| ...that a stock GenLayer flow meets on its own | **0** fully; 6 in part | assessed |
| ...that a contract built to the checklist can meet, or meet in part | **15** (8 fully, 7 in part) | assessed |
| Primary legal sources opened and quoted / reported decisions that could not be verified | 33 / 1 (the Mexican Kleros case) | verified |
| Studionet contract sources that call an LLM | 4,177 of 5,219 | observed (source code) |
| ...that also decide disputes (mention dispute, arbitration or adjudication in code) | **1,129** (896 deployed, by 214 deployers) | inferred (static match) |
| ...that name a governing law, seat, forum or opt-out | **0** | inferred |
| ...that fix the agreed terms on chain by hash, or record acceptance | 48 (4.3%), 12 deployers | inferred; hand check 9 of 10 |
| ...that have a method for a party to file evidence or a response | 292 (25.9%) | inferred; 9 of 10 real, **5 of 10 open to both sides** |
| ...that store reasons with the verdict | 780 (69.1%) | inferred; 9 of 10 |
| ...that fix evidence by a hash or snapshot | 266 (23.6%) | inferred; 9 of 10 |
| ...that add their own appeal or review step | 219 (19.4%) | inferred; 9 of 10 |
| ...that give a human a way to decide or take over | 43 (3.8%) | inferred; 7 of 10, and in at least 4 of the 7 the human is the owner or platform |
| ...with all four core features (terms, filing, reasons, evidence) | **7**, from 3 deployers | inferred |
| ...with all eight checklist features | **0** (the example contract in this folder has 8) | inferred |
| EU AI Act high-risk rules for Annex III systems (incl. ADR, point 8(a)) apply from | **2 December 2027** (was 2 August 2026) | Regulation 2026/1744, recital 40 |

"Read from primary texts" means statutes, treaties, regulations and judgments, listed with links in [Sources](#sources). "Assessed" is my reading of those texts against GenLayer's documentation; it is the part most open to disagreement. "Inferred" means a static text match on contract code with comments and docstrings removed, checked by hand on random samples ([`data/census_handcheck.json`](data/census_handcheck.json)).

## In plain language

A GenLayer Intelligent Contract can ask a question no ordinary smart contract can ("was the work delivered as described?"), and a randomly drawn committee of validators, each running its own AI model, votes on the answer. Builders already use this to settle escrow, insurance claims and freelance disputes. The legal question is what that answer *is* if one side refuses to accept it and goes to court. There are three possibilities, and they lead to very different places:

- **Contractual performance.** The parties agreed that the contract would pay out according to the committee's answer, the way a contract can say "the bank pays when the inspector signs off". The answer is not a judgment; it is how the contract was performed. A court asked to intervene applies ordinary contract law: was there a contract, what did it mean, was there a mistake. Nothing has to be "recognised", but nothing stops the loser suing either.
- **Expert determination.** The parties agreed that a third party would decide one question (a value, a technical fact) finally. Some laws treat that as a contract; California's arbitration statute expressly includes "valuations, appraisals, and similar proceedings"; US federal courts ask how closely the procedure "resembles classic arbitration".
- **Arbitral award.** The strongest outcome: a decision courts must enforce, at home and in the States party to the New York Convention, with only narrow grounds to refuse. It is also the one with the most requirements, and those requirements assume people: an arbitrator who discloses conflicts, hears both sides, gives reasons and signs.

Terms: **seat** is the legal home of an arbitration, whose courts can set the award aside; **recognition** is a court accepting a foreign award as binding; **set aside / vacate** is cancelling an award; **public policy** is the narrow ground on which a court can refuse to enforce something that offends its basic values; **reasons** are the written explanation of why the decision went the way it did.

## How this differs from existing kit work

The kit's other studies measure how GenLayer behaves; this one asks what that behaviour is worth in a courtroom. The closest pieces and the concrete difference:

- **[`tools/ai-audit-trail`](../../tools/ai-audit-trail/)** covers the EU AI Act's record-keeping side: what an AI deployer must log. This study touches the AI Act only for one question, whether AI decision-making in alternative dispute resolution is high-risk and from when (Annex III 8(a), recital 61, the 2026 Omnibus), and maps it next to arbitration, recognition and consumer law in four legal systems. Where logs matter (checklist item C4), this study defers to that tool rather than re-deriving the AI Act's logging duties.
- **[appeal-economics](../appeal-economics/) and [appeal-window](../appeal-window/)** measured appeal bonds, payouts and timing on chain. Here appeals are assessed as *legal review*: whether a fresh committee rechecking the same proposal counts as a hearing or an appeal on law (it does not), and how it maps to 9 U.S.C. § 10, *Hall Street*, *Cable Connection* and s.69 of the Arbitration Act 1996.
- **[jury-fairness](../jury-fairness/) and [ai-monoculture](../ai-monoculture/)** measured how independent the validators really are; this study uses that only as evidence on the "impartiality" requirement.
- **Transaction Autopsy** ([clarke-network-dashboard](https://yoyoblair333-wq.github.io/clarke-network-dashboard/autopsy.html)) replays one transaction; here it is mapped as the evidence-replay tool a party would use to show a court what happened.

Nothing else in the kit reads legal texts, and no other study surveys studionet's dispute contracts for legal features. The census code reuses the private studionet source corpus built for [web-dependencies](../web-dependencies/); no number is shared with that study.

## 1. Which kind of decision is it?

The label the parties use does not decide this. The US First Circuit said whether a process is arbitration under the Federal Arbitration Act "does not depend on the nomenclature used in the agreement", and asked whether it has the "common incidents" of arbitration: "an independent adjudicator", "substantive standards", and "an opportunity for each side to present its case" (*Fit Tech v. Bally*, 2004). An accountant's binding determination there was "arbitration in everything but name".

| Route | What it needs | What a court does with it | Where a GenLayer verdict stands |
|---|---|---|---|
| **Contractual performance** | A valid contract in which the parties agreed the code would act on the committee's answer | Applies contract law. In *Quoine v B2C2* (Singapore, 2020) the court judged a deterministic trading algorithm's contracts by "the state of mind of the programmers ... at the time of the programming" [97], and held the trades binding | **Works today**, if there is a real agreement (section 2, row 1). It gives the winner the money the contract already holds; it does not stop the loser suing. Whose "state of mind" counts for an AI jury, which is not deterministic, is untested |
| **Expert determination** | Agreement that a named third party decides a defined question finally | California: falls within the arbitration statute's "agreement", which "includes ... valuations, appraisals, and similar proceedings" (CCP § 1280(a)). Federal: arbitration if it has the "common incidents" (*Fit Tech*) | **Plausible** for narrow factual questions (was it delivered, does it match the spec). Then the arbitration requirements in section 2 start to apply too |
| **Arbitral award** | Written agreement, arbitrator(s), equal treatment and a hearing, a written, signed, reasoned award with a seat | Must be confirmed or recognised, with narrow defences (9 U.S.C. § 9, § 10; NYC art. V; ML arts. 34, 36) | **Not alone.** Works as a **hybrid**: a named human arbitrator, seated somewhere, who receives the on-chain record and adopts (or departs from) the verdict in a signed award |

The hybrid is not hypothetical. A 2021 report by Kleros (a blockchain jury project) describes a Mexican lease clause under which a human arbitrator sent a procedural order to Kleros, used its verdict as the main basis for the award, signed it, and a local court recognised and enforced it. **Not verified:** I could not find the judgment, the court's name, its date or file number; the only account I read is Kleros's own. England's UK Jurisdiction Taskforce took the same idea further in its *Digital Dispute Resolution Rules* (2021): "The outcome of any automatic dispute resolution process shall be legally binding on interested parties" (r.4), with any other dispute going to arbitration seated in "England and Wales" (r.16), and a tribunal that may "operate, modify, sign or cancel any digital asset" (r.11). The Law Commission describes these rules as a way for a tribunal to "enforce an award directly onto the smart legal contract using a private key" (Smart legal contracts advice, para 5.156).

## 2. Requirement by requirement

Status for a **stock** flow (a contract that calls an LLM through the Equivalence Principle and pays out on the result) and for a contract **built to the checklist** in section 3. Legend: **MET**; **DESIGN** = met only if the contract is built for it; **PARTLY**; **MISSED** = needs a human or off-chain step; **OPEN** = the law has not answered it. The same table, with longer reasons, is in [`data/requirements.json`](data/requirements.json).

| # | Requirement | Primary source | Stock flow | With checklist | Why |
|---|---|---|---|---|---|
| 1 | Agreement to the procedure, in writing | NYC II(1)-(2); ML 7; 9 U.S.C. § 2; CCP § 1281; E-SIGN § 7001 | PARTLY | MET (C1) | A transaction is "accessible so as to be useable for subsequent reference" (ML 7(4)) and cannot be denied effect "solely because it is in electronic form" (E-SIGN). But calling a method is not consent to a dispute process: online assent needs "reasonably conspicuous notice" and an act that "unambiguously manifests" assent (*Berman*, 9th Cir. 2022). Both parties must sign the *same* terms |
| 2 | Decision-maker is a person | ML 11(1), 31(1); French CPC art. 1450; AA 1996 s.52(3) | MISSED | PARTLY (C6) | Arbitrators disclose, sign and can be challenged. French domestic law: "La mission d'arbitre ne peut être exercée que par une personne physique" (art. 1450; not applied to international arbitration by art. 1506). A committee of staked addresses is not one |
| 3 | Impartiality, disclosure | ML 12(1); 9 U.S.C. § 10(a)(2); CCP § 1286.2(a)(6); AA 2025 s.2 | PARTLY | PARTLY (C6) | Committees are drawn with ECVRF randomness and appeal committees are "entirely fresh" (GenLayer docs). But validators are pseudonymous and cannot disclose "justifiable doubts as to his impartiality"; a party can stake and be drawn; many validators can share one model (see [ai-monoculture](../ai-monoculture/)) |
| 4 | Equal treatment, right to be heard | ML 18; NYC V(1)(b); AA 1996 s.33, s.68(2)(a); CCP § 1286.2(a)(5) | MISSED | DESIGN (C2, C7) | ML 18: each party "shall be given a full opportunity of presenting his case". Consensus has no hearing; the jury sees what the calling transaction puts in the prompt. In *Heckman* (9th Cir. 2024) rules binding claimants to rulings where they "have no right to participate" failed basic due process |
| 5 | Reasons | ML 31(2); AA 1996 s.52(4); *Armendariz*; AI Act art. 86(1) | PARTLY | DESIGN (C3) | Receipts keep the leader's output and each vote, not validators' reasoning. Reasons exist only if the contract asks for and stores them. Parties may agree "that no reasons are to be given" (ML 31(2)), but in England that also excludes the appeal on law (s.69(1)) |
| 6 | Written, signed, dated award stating the seat | ML 31(1),(3); AA 1996 s.52(3),(5); CCP § 1283.4 | MISSED | PARTLY (C6, C8) | "The award shall be made in writing and shall be signed by the arbitrator or arbitrators" (ML 31(1)). A receipt is written and dated; nobody signs it. A human's award adopting it does |
| 7 | A seat | ML 1(2), 20(1); NYC V(1)(e); UKJT r.16 | MISSED | DESIGN (C8) | The seat picks the courts that can set an award aside. The Law Commission calls wholly decentralised DLT "particularly problematic" for private international law (2025 consultation) |
| 8 | Binding and final | NYC III, V(1)(e); 9 U.S.C. § 9 | PARTLY | PARTLY (C5) | "Accepted is not final" (GenLayer finality docs): a successful appeal recomputes. The clause must say which on-chain state is the decision (Finalized) |
| 9 | Review | 9 U.S.C. § 10; *Hall Street*; *Cable Connection*; AA 1996 ss.68-69 | PARTLY | DESIGN (C5) | A validator appeal "rechecks the existing proposal" with N+2 fresh validators: a recount, not a review on law. Federal: §§ 10-11 are "exclusive" (*Hall Street*). California: merits review is allowed "by express agreement" (*Cable Connection*) |
| 10 | Recognition abroad | NYC I(1), III, V | MISSED | PARTLY (C6, C8) | Contracting States "shall recognize arbitral awards as binding" (art. III), but there must be an award made somewhere. The hybrid produces one |
| 11 | Public policy, arbitrability | NYC V(2); ML 34(2)(b)(ii), 36(1)(b)(ii); *Payward v Chechetkin* | OPEN | PARTLY (C8) | An English court refused a foreign award against a UK consumer as "contrary to UK public policy": the questions "should have been answered under the Consumer Rights Act 2015" (2023) |
| 12 | Consumer limits | Dir. 93/13 Annex 1(q); Dir. 2013/11 arts. 9-11; AA 1996 s.91; SI 1999/2167 | MISSED | DESIGN (C8) | EU: a pre-dispute ADR clause does not bind a consumer if it removes the right to court; an imposed solution binds only if the consumer was told in advance and specifically accepted it (art. 10). England: unfair for consumer claims up to £5,000 |
| 13 | Excluded subjects | 9 U.S.C. § 402; *Armendariz* | MISSED | DESIGN (C8) | Pre-dispute arbitration of sexual harassment or assault claims is unenforceable "at the election of the person alleging" it. California employment claims need neutral arbitrators, "more than minimal discovery", a written award, full relief, no "unreasonable costs" |
| 14 | EU AI Act | AI Act Annex III 8(a), art. 6, recital 61; Reg. 2026/1744 recital 40 | OPEN | PARTLY (C3, C4, C6) | High-risk: AI "to be used in a similar way in alternative dispute resolution", where proceedings "produce legal effects"; recital 61: "the final decision-making must remain a human-driven activity". Applies from 2 December 2027. Who is the "provider" and "deployer" of a jury of independent validators is unanswered |
| 15 | Records a court can check | AI Act arts. 12(1), 26(6); ML 7(4) | PARTLY | DESIGN (C4) | Receipts keep calldata, the leader's output, votes and timestamps, not fetched pages or prompts. AI Act deployers keep logs "of at least six months" (art. 26(6)) |

**Reading the table.** Rows 2, 6, 7 and 10 are the reason a verdict is not an award by itself: they need a person and a place. Rows 1, 4, 5, 12 and 13 are the ones builders can fix in code, and they are also the ones most likely to sink a verdict even as contractual performance, because a court asked to enforce a contract still asks whether there was real consent and whether the process was fair. Rows 11 and 14 are open: no court or regulator has yet applied them to a decentralised AI jury. Two US rules cut both ways: under the FAA a state can strike an arbitration clause only through "generally applicable contract defenses" (*Concepcion*), and when a platform's terms and an on-chain clause point to different forums, "a court must decide which contract governs" (*Coinbase v. Suski*), which is one more reason to put the whole clause in the hashed terms (C1).

## 3. Design checklist for Intelligent Contracts that want to be enforceable

Each item says why it matters, what GenLayer already gives you, what the contract must add, and which tool in this kit helps. [`example/enforceable_verdict.py`](example/enforceable_verdict.py) implements all eight (it passes `genvm-lint check`; it has not been deployed).

| # | Item | Why (rows in section 2) | GenLayer feature it builds on | Contract must add | Kit tool |
|---|---|---|---|---|---|
| C1 | **Explicit consent clause** | 1, 12 | Transactions are signed, timestamped records | Both parties accept the *same* `terms_hash` (the clause text, its version, law, seat, reviewer) before anything is decided; show the clause before the accept button | Transaction Autopsy shows who called what, when |
| C2 | **Both sides heard** | 4 | none (consensus has no hearing) | A filing method open to *each* party, and the prompt includes both sides' filings | ai-audit-trail (what the model was shown) |
| C3 | **Reasons in the output** | 5, 14 | Equivalence Principle: compare the decision fields, let the wording of reasons differ; receipts keep the leader's output | Ask for `findings` and `reasons`; store them with the outcome; make validators reject an empty reason | Transaction Autopsy shows the leader's output and every vote |
| C4 | **Evidence retention** | 15, 14 | Receipts: calldata, `eqBlocksOutputs`, votes, timestamps, `resultHash` | sha256 of every fetched page, every filing and the prompt, stored in state; keep the originals off chain for the retention period | ai-audit-trail (retention, AI Act logs); Transaction Autopsy (replay) |
| C5 | **Appeal as review** | 8, 9 | Validator appeal: fresh committee of N+2, bond returned 2.5× if it succeeds; finality only after the window | Say in the clause that the *Finalized* result is the decision; if you want review on the merits, add a second tier (C6) and, in California, say so "explicitly and unambiguously" | [appeal-economics](../appeal-economics/), [appeal-window](../appeal-window/) for costs and timing |
| C6 | **Human escalation path** | 2, 3, 6, 10, 14 | none | A named, neutral reviewer or arbitrator (not the platform or one party) in the hashed terms, who can confirm or replace the verdict with written reasons, and who signs the award | none |
| C7 | **Deadlines and notice** | 4 | Appeal windows are protocol parameters | A filing deadline fixed when the case opens, and no decision before it passes | none |
| C8 | **Forum, seat and opt-out** | 7, 11, 12, 13 | none | Governing law and seat in the hashed terms; an opt-out for consumers before the verdict; a carve-out for claims the law excludes | none |

**What GenLayer could add at protocol level** (suggestions, not findings): an optional field in the receipt for each validator's short reason, so reasons are not only the leader's; a standard "dispute receipt" format (terms hash, filings, evidence hashes, outcome, reasons) that tools and arbitrators can read; and documentation that names who plays the AI Act's "provider" and "deployer" roles for a given contract.

## 4. What studionet's dispute contracts look like today

**Method.** I scanned 5,219 distinct contract sources from the studionet crawl the kit built for [determinism-replay](../determinism-replay/) and [web-dependencies](../web-dependencies/) (the corpus stays outside the repository; only counts are published). After removing comments and docstrings, a source is in the cohort if it calls an LLM (`exec_prompt`, `prompt_comparative`, `prompt_non_comparative`) and mentions dispute, arbitration or adjudication: **1,129 sources, 896 of them deployed, by 214 deployers**. Each checklist item is a pattern on code or on the names of public write methods ([`scripts/census.py`](scripts/census.py), patterns listed next to each feature). I then read random samples by hand; results in [`data/census_handcheck.json`](data/census_handcheck.json).

| Item | Sources | Share | Deployers | Hand check (random 10) |
|---|---:|---:|---:|---|
| C1 terms fixed by hash or acceptance recorded | 48 | 4.3% | 12 | 9 real |
| C2 a filing method for evidence or a response | 292 | 25.9% | 74 | 9 real; **only 5 let the other side file** |
| C3 reasons stored with the verdict | 780 | 69.1% | 159 | 9 real |
| C4 evidence fixed by hash or snapshot | 266 | 23.6% | 50 | 9 real |
| C5 the contract's own appeal or review step | 219 | 19.4% | 51 | 9 real |
| C6 a human can decide, review or take over | 43 | 3.8% | 16 | 7 real; in at least 4 the human is the owner or platform |
| C7 a deadline or time window | 559 | 49.5% | 125 | 10 real; only 4 are a window for the other side |
| C8 governing law, seat, forum or opt-out | **0** | 0.0% | 0 | none to check |

Median features per source: 2 of 8. Sources with the four core features (C1-C4): **7, from 3 deployers**. With all eight: **0**. The hand check of the cohort itself: 8 of 12 sampled sources decide a money or status question between identifiable parties (escrow, claims, task delivery, a dispute court); the other 4 are AI "adjudicators" of a game, an advisory, a permission and a prediction market.

What this says: studionet builders already ask the model for reasons (69%), which is the cheapest item and the one the Equivalence Principle docs show by example. The items that need thinking about the *other* party (a filing method open to both sides, a neutral human, consent to the same terms) and about the law (a seat, an opt-out) are rare or absent. Where a human path exists, it is often the contract owner, which helps liveness but is the opposite of an independent adjudicator (row 3).

## 5. Model clause (illustrative only)

**ILLUSTRATIVE TEMPLATE. NOT LEGAL ADVICE. NOT FOR USE WITHOUT A LAWYER.** It shows how the checklist turns into words; it is not drafted for any jurisdiction, and several bracketed choices change its legal character. The full text with drafting notes is in [`clause/model_clause.md`](clause/model_clause.md).

> **1. AI panel decision.** The parties agree that any dispute about [defined question, e.g. whether the Deliverable meets the Specification] ("Covered Dispute") will first be decided by a panel of validators of the GenLayer network executing the Intelligent Contract at [address] under terms whose SHA-256 hash is [terms_hash] (the "Panel Decision"). Each party confirms it has read those terms and accepts them by calling `accept_case` with that hash.
>
> **2. Hearing.** Each party may file statements and evidence through the contract until the filing deadline set when the case opens, and the Panel Decision will be made only after that deadline on the filings of both parties.
>
> **3. Effect.** The Panel Decision becomes binding between the parties, as [a contractual determination] / [an expert determination], when the transaction that records it is Finalized on the GenLayer network, and the contract may then perform it.
>
> **4. Review by a human arbitrator.** Either party may, within [14] days after the Panel Decision, refer the Covered Dispute to arbitration before [named arbitrator / appointing institution] under [rules]. The arbitrator will receive the on-chain record, may adopt the Panel Decision or decide differently, and will give a written, signed and reasoned award. The seat of arbitration is [city, country]. [Judgment on the award may be entered in any court having jurisdiction.]
>
> **5. Records.** The parties consent to the contract storing hashes of their filings, the evidence the panel read and the prompt it was given, and each party will keep its original evidence for [period].
>
> **6. Consumers and excluded claims.** If a party is a consumer, that party may leave this procedure at any time before the Panel Decision by calling `opt_out`, and nothing in this clause removes any right that party has to go to court or any protection of mandatory law. This clause does not apply to [claims the applicable law excludes from pre-dispute arbitration].
>
> **7. AI disclosure.** The parties are aware that the Panel Decision is made with AI models run by independent validators who are not identified to them.
>
> **8. Law.** This clause is governed by the law of [jurisdiction].

## Reproduce

```bash
cd research/legal-enforceability
pip install reportlab matplotlib pytest     # genvm-linter for the example contract (optional)
# private input: the studionet corpus built by ../web-dependencies/scripts/build_corpus.py into $WEBDEPS_RAW
python scripts/census.py                    # writes data/census_summary.json and data/census_features.csv
python scripts/census.py --sample 10        # prints random matches per feature for a hand check
python scripts/make_summary.py              # writes summary.pdf and summary.png from data/*.json
genvm-lint check example/enforceable_verdict.py
python -m pytest                            # offline tests
```

## Limits

- **Not legal advice, and not a forecast.** Section 2's statuses are my reading of the texts; a court may read them differently, and none has ruled on a GenLayer verdict.
- **Four legal systems, not the world.** International (New York Convention, Model Law), US federal and California, the EU, and England and Wales, with one French provision. Other States implement the Model Law with changes. Consumer, employment and financial-services rules have many more provisions than the ones quoted.
- **Some official sites refused automated access**, so several texts were read in faithful copies (Cornell LII, Justia, public.law, a UN-published PDF hosted on commerce.gov, an ANU repository copy of the Law Commission advice). Each is marked `copy` in [`data/sources.json`](data/sources.json), with the official address where I had one.
- **Read in parts.** For the Digital Omnibus I read the recitals that state the new dates (recital 40), not the operative amendment of art. 113. For the Arbitration Act 2025 I read the section headings only. The New York Convention text is a scanned certified copy.
- **One reported case is not verified**: the Mexican Kleros recognition. I could not find the judgment.
- **The census is a text match.** Patterns over- and under-count; the hand-check precisions are from 10 samples each, so treat each share as approximate. Contracts that keep terms or a seat off chain (in a web page the parties signed) are counted as missing them. Studionet is a development network; testnet and mainnet contracts may differ.

## Sources

Every source was opened on December 4, 2026 and the quoted phrases were read in it, except where marked. Full register with articles read: [`data/sources.json`](data/sources.json).

**Treaties and model law**
- [New York Convention 1958](https://treaties.un.org/doc/Treaties/1959/06/19590607%2009-35%20PM/Ch_XXII_01p.pdf), UN Treaty Series certified text: arts. I(1), II, III, V.
- [UNCITRAL Model Law on International Commercial Arbitration (1985, amended 2006)](https://www.commerce.gov/sites/default/files/19-09955_e_ebook.pdf), United Nations 2008 publication (copy; [UNCITRAL page](https://uncitral.un.org/en/texts/arbitration/modellaw/commercial_arbitration)): arts. 1, 2A, 7, 10-12, 18-20, 24, 31, 34-36.

**United States**
- Federal Arbitration Act: [9 U.S.C. § 2](https://www.law.cornell.edu/uscode/text/9/2), [§ 9](https://www.law.cornell.edu/uscode/text/9/9), [§ 10](https://www.law.cornell.edu/uscode/text/9/10), [§ 402](https://www.law.cornell.edu/uscode/text/9/402); E-SIGN, [15 U.S.C. § 7001](https://www.law.cornell.edu/uscode/text/15/7001).
- California Code of Civil Procedure: [§ 1280](https://california.public.law/codes/ca_civ_proc_code_section_1280), [§ 1281](https://california.public.law/codes/ca_civ_proc_code_section_1281), [§ 1283.4](https://california.public.law/codes/ca_civ_proc_code_section_1283.4), [§ 1286.2](https://law.justia.com/codes/california/code-ccp/part-3/title-9/chapter-4/article-1/section-1286-2/).
- [*Hall Street Associates v. Mattel*, 552 U.S. 576 (2008)](https://www.law.cornell.edu/supremecourt/text/06-989); [*AT&T Mobility v. Concepcion*, 563 U.S. 333 (2011)](https://www.law.cornell.edu/supremecourt/text/09-893); [*Coinbase v. Suski* (U.S. 2024)](https://www.law.cornell.edu/supremecourt/text/23-3), on which court decides when two contracts conflict ("Arbitration is a matter of contract and consent").
- [*Fit Tech v. Bally Total Fitness*, 374 F.3d 1 (1st Cir. 2004)](https://www.ca1.uscourts.gov/sites/ca1/files/opnfiles/03-2622-01A.pdf); [*Berman v. Freedom Financial Network*, 30 F.4th 849 (9th Cir. 2022)](https://www.govinfo.gov/content/pkg/USCOURTS-ca9-20-16900/pdf/USCOURTS-ca9-20-16900-0.pdf); [*Heckman v. Live Nation*, No. 23-55770 (9th Cir. 2024)](https://cdn.ca9.uscourts.gov/datastore/opinions/2024/10/28/23-55770.pdf).
- [*Cable Connection v. DIRECTV* (2008) 44 Cal.4th 1334](https://scocal.stanford.edu/opinion/cable-connection-inc-v-directv-inc-33121); [*Armendariz v. Foundation Health* (2000) 24 Cal.4th 83](https://scocal.stanford.edu/opinion/armendariz-v-foundation-health-psychcare-services-inc-32092).

**European Union**
- [Regulation (EU) 2024/1689 (AI Act)](https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng): recital 61; arts. 6, 12, 13, 14, 26, 50, 85, 86, 113; Annex III point 8(a).
- [Regulation (EU) 2026/1744 (Digital Omnibus on AI)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202601744): recitals 1, 40, 46.
- [Directive 93/13/EEC (unfair terms)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:31993L0013): art. 3(1), Annex 1(q); [Directive 2013/11/EU (consumer ADR)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32013L0011): recital 43, arts. 9-11.

**England and Wales, France, Singapore**
- Arbitration Act 1996: [s.33](https://www.legislation.gov.uk/ukpga/1996/23/section/33), [s.52](https://www.legislation.gov.uk/ukpga/1996/23/section/52), [s.68](https://www.legislation.gov.uk/ukpga/1996/23/section/68), [s.69](https://www.legislation.gov.uk/ukpga/1996/23/section/69), [s.91](https://www.legislation.gov.uk/ukpga/1996/23/section/91); [SI 1999/2167 art. 3](https://www.legislation.gov.uk/uksi/1999/2167/article/3/made); [Arbitration Act 2025, contents](https://www.legislation.gov.uk/ukpga/2025/4/contents) (headings only).
- Law Commission: [Smart legal contracts: Advice to Government, Law Com No 401 (2021)](https://openresearch-repository.anu.edu.au/bitstreams/bf1d8c23-253f-4c86-ba7f-487d8aad65c0/download) (copy; [project page](https://lawcom.gov.uk/project/smart-contracts/)), paras 2.49, 2.54, 4.93, 5.145-5.156; [Digital assets project](https://lawcom.gov.uk/project/digital-assets/) (final report 28 June 2023; page read, report not); [Digital assets and ETDs in private international law](https://lawcom.gov.uk/project/digital-assets-and-electronic-trade-documents-in-private-international-law/) (consultation 5 June 2025; page read).
- [UK Jurisdiction Taskforce, Digital Dispute Resolution Rules (2021)](https://www.crowdfundinsider.com/wp-content/uploads/2021/04/Lawtech_DDRR_Final-April-2021.pdf) (copy): rr. 2, 4, 10-13, 16.
- [*Payward v Chechetkin* [2023] EWHC 1780 (Comm)](https://caselaw.nationalarchives.gov.uk/ewhc/comm/2023/1780), paras 130-131, 138, 153-157.
- French Code de procédure civile [arts. 1450, 1506](https://www.acerislaw.com/wp-content/uploads/2021/08/Livre-IV-_-Larbitrage.-Articles-1442-a-1527-Legifrance.pdf) (copy of the Légifrance text).
- [*Quoine Pte Ltd v B2C2 Ltd* [2020] SGCA(I) 02](https://www.elitigation.sg/gd/s/2020_SGCAI_2), paras [15], [97]-[99].

**Not verified**
- Mexican recognition of a Kleros-based award: [Kleros's account](https://blog.kleros.io/how-to-enforce-blockchain-dispute-resolution-in-court-the-kleros-case-in-mexico). Judgment, court, date and file number not found.

**GenLayer**
- GenLayer documentation, [docs.genlayer.com](https://docs.genlayer.com) (source repository at commit `264e880`, November 26, 2026): Appeals, Finality, Equivalence Principle, Validators and roles, Protocol randomness, Deterministic violations and tribunals, `gen_getTransactionReceipt`.

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
