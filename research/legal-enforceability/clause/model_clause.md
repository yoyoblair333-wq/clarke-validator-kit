# Model clause for an AI-panel dispute step (illustrative only)

> **ILLUSTRATIVE TEMPLATE. NOT LEGAL ADVICE. NOT FOR USE WITHOUT A LAWYER.** This text shows how the design checklist in [`../README.md`](../README.md) (section 3) turns into contract words. It is not drafted for any jurisdiction. Several bracketed choices change what the clause legally is (a contract mechanism, an expert determination or an arbitration agreement), and consumer, employment and financial-services contracts have rules this template does not meet on its own. Laws vary; a lawyer qualified where the parties are must draft the real clause.

## Clause

**1. AI panel decision.** The parties agree that any dispute about [defined question, e.g. whether the Deliverable meets the Specification] ("Covered Dispute") will first be decided by a panel of validators of the GenLayer network executing the Intelligent Contract at [address] under terms whose SHA-256 hash is [terms_hash] (the "Panel Decision"). Each party confirms it has read those terms and accepts them by calling `accept_case` with that hash.

**2. Hearing.** Each party may file statements and evidence through the contract until the filing deadline set when the case opens, and the Panel Decision will be made only after that deadline on the filings of both parties.

**3. Effect.** The Panel Decision becomes binding between the parties, as [a contractual determination] / [an expert determination], when the transaction that records it is Finalized on the GenLayer network, and the contract may then perform it.

**4. Review by a human arbitrator.** Either party may, within [14] days after the Panel Decision, refer the Covered Dispute to arbitration before [named arbitrator / appointing institution] under [rules]. The arbitrator will receive the on-chain record, may adopt the Panel Decision or decide differently, and will give a written, signed and reasoned award. The seat of arbitration is [city, country]. [Judgment on the award may be entered in any court having jurisdiction.]

**5. Records.** The parties consent to the contract storing hashes of their filings, the evidence the panel read and the prompt it was given, and each party will keep its original evidence for [period].

**6. Consumers and excluded claims.** If a party is a consumer, that party may leave this procedure at any time before the Panel Decision by calling `opt_out`, and nothing in this clause removes any right that party has to go to court or any protection of mandatory law. This clause does not apply to [claims the applicable law excludes from pre-dispute arbitration].

**7. AI disclosure.** The parties are aware that the Panel Decision is made with AI models run by independent validators who are not identified to them.

**8. Law.** This clause is governed by the law of [jurisdiction].

## Drafting notes (why each part is there)

| Part | Checklist | Requirement it answers (README section 2) | Note |
|---|---|---|---|
| 1 | C1 | Row 1: agreement in writing | Both parties accept the *same* hash; showing the text before the accept call is what gives "reasonably conspicuous notice" (*Berman*). Put law, seat and reviewer in the hashed terms so a platform's general terms cannot silently override them (*Coinbase v. Suski*). |
| 2 | C2, C7 | Row 4: right to be heard | Without a filing window open to both sides, only the caller's version reaches the model. |
| 3 | C5 | Row 8: binding and final | Names Finalized, not Accepted, because "Accepted is not final" on GenLayer. The bracketed choice decides the legal route; choosing "expert determination" may bring the arbitration statute in (CCP § 1280(a) in California; *Fit Tech*). |
| 4 | C6, C8 | Rows 2, 6, 7, 10: a person, a signed award, a seat, recognition | This is the hybrid route: the human award is what courts confirm and the New York Convention recognises. Under the FAA, review grounds cannot be widened by contract (*Hall Street*); under the California Arbitration Act merits review must be agreed "explicitly and unambiguously" (*Cable Connection*). |
| 5 | C4 | Row 15: records | Hashes on chain, originals off chain; the EU AI Act asks deployers of high-risk systems to keep logs at least six months (art. 26(6)). |
| 6 | C8 | Rows 11-13: public policy, consumers, excluded claims | EU: a pre-dispute ADR clause does not bind a consumer if it removes the right to court (Directive 2013/11 art. 10). England: arbitration clauses are unfair for consumer claims up to £5,000 (s.91; SI 1999/2167). US: sexual harassment and assault claims (9 U.S.C. § 402). |
| 7 | C3 | Row 14: AI Act transparency | Plain notice that AI decides; the AI Act's art. 50(1) and art. 26(11) cover informing people in some settings. |
| 8 | C8 | Row 7 | The law of the clause can differ from the seat; say both. |
