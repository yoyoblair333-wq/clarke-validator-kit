# AI decision audit trail

**Give it a GenLayer transaction hash and it hands back the file a compliance officer can keep: a JSON-LD decision record with a published JSON Schema, a printable HTML and PDF "Decision record", and a table showing which EU AI Act, NIST AI RMF and ISO/IEC 42001 provisions each part of the record covers and where the gaps are. It only reads from the network and never sends a transaction.**

> **Not legal advice.** This is a technical mapping from what a GenLayer transaction exposes to record-keeping, transparency and oversight provisions. It does not show that any system or deployer complies with any law or standard. Whether Regulation (EU) 2024/1689 applies, and in which risk class, is for the deployer and its counsel to decide.

## The problem

A business that lets a GenLayer contract make a decision (approve a claim, settle a market, tell an operator to upgrade) will at some point be asked to show how that decision was made. For an AI system in scope of the EU AI Act, that means producing logs of the decision (Art. 12), keeping them for at least six months (Art. 19(1), Art. 26(6)) and showing who could oversee or override it (Art. 14, Art. 26(2)). Everything needed is in the transaction: the question, every validator's vote and model, the equivalence rule, the rounds and appeals, the timestamps. But it is spread across a 50 to 250 KB receipt that no auditor can read, it lives on a development network with no promise that it will be kept, and nobody has matched it against the provisions.

This tool does that matching for one transaction at a time and seals the result with a digest, so the record can still be checked after the network has forgotten the transaction.

## Headline result

Here is ReleaseAttest's live studionet attestation of node v0.6.1 ([`0x62ce2710…`](https://explorer-studio.genlayer.com/tx/0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b)) as a decision record. The kit's own [live-evidence write-up](../../contracts/release-attest/docs/LIVE_EVIDENCE.md) says the receipt "does not say which of the two consensus blocks" the two dissenting validators disagreed on. The record shows more than that:

- Both dissenters carry Studio's `nondet_disagree = 1`. Equivalence block 1 is the extracted list of breaking changes (its content is hashed and quoted in the evidence section). Block 0 is the release facts.
- The final result bytes of both dissenters are **identical** to the leader's (same SHA-256, same contract state hash). They did not reach a different answer. Their check of the leader's extracted changes failed.
- The models that billed tokens were `policy:prd-gemini-3.5-flash-lite` and `policy:prd-gpt-oss-120b`. The three agreeing seats ran GLM, Claude and the leader's own Gemini.

The same pattern holds in all 19 real studionet transactions in the test fixtures. **All 48 "disagree" votes carry `nondet_disagree`, and every one of the 42 that returned a result returned the leader's exact bytes.** On studionet a dissent is a verdict on the leader's non-deterministic output, not a competing answer. A bare vote count hides that, and a regulator asking "why did two validators object?" needs it. The fixtures also contain one execution (ReleaseAttest v0.6.0, validator `0x6dc6…`) where the node was configured for `policy:prd-gpt-6.1-sol` but billed `openai/gpt-6.1-sol`, its fallback. The record flags this as `MODEL_SUBSTITUTED`, because "which model made this decision" is the first transparency question (Art. 13, NIST GOVERN 6.1).

Reading `nondet_disagree` as a block index is our interpretation. The value matches the block whose content was in dispute, but Studio does not document the field.

## Example record (abridged)

Taken from [`examples/decision-studionet-0x62ce271037.json`](examples/decision-studionet-0x62ce271037.json), generated live from studionet:

```json
{
  "@context": "https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/tools/ai-audit-trail/schema/context.jsonld",
  "@type": "AIDecisionRecord",
  "@id": "urn:genlayer:studionet:tx:0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b",
  "schemaVersion": "1.0.0",
  "context": { "deployer": "Example validator operator", "intendedPurpose": "Decide whether a GenLayer node release must be installed", "riskClassification": "not-assessed" },
  "subject": { "kind": "call", "method": "attest", "args": ["node", "v0.6.1"], "calldataSha256": "36ed0e57…" },
  "system": { "contractSourceSha256": "53f8583dad597e362223aeafce6a0034163ed67bb703bab51fcfd5902d793f9f",
              "equivalence": { "method": ["custom validator"], "methodName": "attest", "usesLLM": true, "usesWeb": true } },
  "evidence": { "items": [ { "id": "r0-eq1", "kind": "equivalence-output", "block": 1, "bytes": 931,
                             "sha256": "a691f415909fc2ad4db218c24cf279c903f097c34622338c2b90c0c37c950113",
                             "preview": "{\"actions\":[{\"lines\":[1],\"quote\":\"`/health` now returns 503 only for a stuck sync loop…" } ] },
  "deliberation": { "rounds": [ { "label": "Accepted", "committee": 5, "votes": [
      { "address": "0xe74a9088ad4d6dbf3c8cabcc0b91072d2a8c8afa", "vote": "disagree",
        "model": "policy:prd-gemini-3.5-flash-lite", "modelsBilled": ["policy:prd-gemini-3.5-flash-lite"],
        "durationMs": 16346, "resultMatchesLeader": true, "stateHashMatchesLeader": true, "nondetDisagreeBlock": 1 } ] } ],
    "signals": [ { "code": "DISSENT" }, { "code": "NONDET_DISAGREE" } ] },
  "outcome": { "status": "FINALIZED", "verdict": { "code": "ACCEPTED", "headline": "Accepted in round 1" },
               "timestamps": { "submitted": "2026-12-04T02:41:04.000Z", "appealDeadline": "2026-12-04T02:42:40.000Z", "finalized": "2026-12-04T02:46:55.111Z" } },
  "oversight": { "appealWindowSeconds": 30, "appealsFiled": 0, "reviews": [] },
  "retention": { "minimumMonths": 6, "keepUntil": "2027-06-04" },
  "source": { "rpc": "https://studio.genlayer.com/api", "rawSha256": "2772cdf25c964aabe6d4cc25280960d506e94c0cde58a02d9c3d2bfa6a2bf173" },
  "integrity": { "algorithm": "SHA-256 over canonical JSON (keys sorted, no whitespace), excluding integrity.recordDigest", "recordDigest": "…" }
}
```

The same record as a report: [HTML](examples/decision-studionet-0x62ce271037.html) and [PDF](examples/decision-studionet-0x62ce271037.pdf). The same record after a reviewer signed it: [`examples/signed/`](examples/signed/). An appeal that overturned a decision: [`examples/decision-studionet-0xe748d7d39b.pdf`](examples/decision-studionet-0xe748d7d39b.pdf).

The report has nine numbered sections, in this order: outcome and risk signals; question and inputs; the AI system (source hash, equivalence rule, models, AI and web calls with line numbers); evidence with hashes; deliberation, round by round and seat by seat; human oversight with a signature block; the provision mapping; gaps and recommendations; retention and how to verify.

## What each provision gets from the record

Statuses below are for the example transaction. **Evidenced** means the record holds what the provision asks to be logged or disclosed for this decision. **Partial** means part of it is there, and the note says what is missing. **Gap** means GenLayer receipts do not expose it today. **Deployer duty** means it is an organisational duty, and the record gives a field or hook for documenting it. The full table, with a note for each row, is in every record under `compliance.mappings` and is printed by `glaudit controls`.

| Provision | Short phrase of the official text | Record fields | Example |
|---|---|---|---|
| AI Act Art. 12(1) | "automatic recording of events (logs) over the lifetime of the system" | `deliberation.rounds`, `outcome.timestamps`, `source.rawSha256` | Evidenced |
| AI Act Art. 12(2)(a) | "identifying situations that may result in the high-risk AI system presenting a risk" | `deliberation.signals` | Evidenced |
| AI Act Art. 12(2)(b) + Art. 72 | "facilitating the post-market monitoring" | `@id`, `deliberation.signals` | Partial |
| AI Act Art. 12(2)(c) + Art. 26(5) | "monitoring the operation of high-risk AI systems" | per-seat `executionResult`, `durationMs`, `model`, `modelsBilled` | Evidenced |
| AI Act Art. 12(3) | logging for Annex III point 1(a) systems only | `outcome.timestamps`, `oversight.reviews` | Context-specific |
| AI Act Art. 13(1), 13(3)(b)(ii), 13(3)(d) | transparency; "the level of accuracy, including its metrics"; "the human oversight measures" | `outcome.output`, `outcome.agreement`, `oversight` | Partial |
| AI Act Art. 13(3)(f) | "a description of the mechanisms" to collect, store and interpret logs | `schema`, `integrity`, this tool | Evidenced |
| AI Act Art. 14(4)(a)-(e) | understand limits; automation bias; interpret output; "not to use"; "intervene … or interrupt" | `system.modelsObserved`, `outcome.verdict`, `oversight.appealWindowSeconds`, `oversight.reviews` | Partial / Deployer duty |
| AI Act Art. 19(1) | "at least six months, unless provided otherwise" | `retention.keepUntil` | **Gap**: studionet does not promise to keep the transaction |
| AI Act Art. 26(2), 26(5), 26(6) | "assign human oversight to natural persons…"; monitor; "keep the logs automatically generated" | `oversight.reviews`, `retention` | Deployer duty (becomes Evidenced after `glaudit sign`) |
| AI Act Art. 86(1) | "clear and meaningful explanations" | `subject`, `evidence`, `deliberation`, `outcome.verdict` | Partial: the procedure is recorded, the models' reasoning is not |
| NIST AI RMF GOVERN 1.4, 6.1 | transparent risk process; third-party AI risks | `compliance`, `system.providersObserved` | Partial / Evidenced |
| NIST AI RMF MAP 3.5 | "Processes for human oversight are defined, assessed, and documented" | `oversight` | Deployer duty |
| NIST AI RMF MEASURE 2.4, 2.8, 2.9, 3.3 | production behaviour; transparency risks; output in context; appeal of outcomes | `deliberation`, `compliance.gaps`, `outcome`, `deliberation.appeals` | Evidenced / Partial |
| NIST AI RMF MANAGE 2.4 | mechanisms "to supersede, disengage" | `oversight.protocolInterventions` | **Gap**: the reads expose no per-contract pause |
| NIST AI RMF MANAGE 4.1, 4.3 | post-deployment monitoring; incidents communicated | `deliberation.signals` | Deployer duty |
| ISO/IEC 42001 B.6.2.8, B.6.2.6 | AI system recording of event logs; operation and monitoring | `deliberation`, `integrity` | Evidenced |
| ISO/IEC 42001 B.7.5, B.8.2, B.8.4 | data provenance; information for users; communication of incidents | `evidence`, `system`, `deliberation.signals` | Partial / Deployer duty |

Sources, checked 2026-12-04:

- AI Act: the consolidated text of [Regulation (EU) 2024/1689 on EUR-Lex](https://eur-lex.europa.eu/eli/reg/2024/1689/2026-07-27/eng/pdf), version of 27 July 2026, which includes amending Regulation (EU) 2026/1744. Under the amended Art. 113, the high-risk obligations apply from 2 December 2027 for Annex III systems and from 2 August 2028 for Annex I systems.
- NIST: the [AI RMF 1.0 core](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/).
- ISO/IEC 42001: the [ISO catalogue page](https://www.iso.org/standard/81230.html). Controls are cited only by the number and title printed in NIST's [AI RMF to ISO/IEC 42001 crosswalk](https://airc.nist.gov/docs/NIST_AI_RMF_to_ISO_IEC_42001_Crosswalk.pdf), which numbers them B.x. No ISO text is reproduced.

Quotes are short phrases with article numbers.

### Recommendations the records produce

**For GenLayer** (each closes one or more named gaps):

1. Log the URL, HTTP status, time and SHA-256 of every `gl.nondet.web` response a node used.
2. Hash prompts and completions for each node.
3. Document `nondet_disagree` and expose it on chain 4221.
4. Emit the model label (or its hash) with each vote reveal.
5. Publish how long receipts are retained, and offer a signed export.
6. Offer an optional reviewer hold inside the appeal window.

**For deployers:**

1. Classify the use case.
2. Sign reviews.
3. Keep the files until `keepUntil` in write-once storage.
4. Snapshot your web sources at call time.
5. Give affected people a channel that does not need a wallet.
6. Alert on the signals.

## Quick start

Node 20 or later.

```bash
cd tools/ai-audit-trail
npm install
# live, studionet (2 reads: eth_getTransactionByHash, gen_getContractCode)
node bin/glaudit.mjs 0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b \
  --deployer "Your org" --purpose "What the decision is used for" --risk not-assessed --out records
# record a human review (chains the digest), then check it
node bin/glaudit.mjs sign records/decision-studionet-0x62ce271037.json --reviewer "Name" --role "Role" --decision confirmed --note "..."
node bin/glaudit.mjs verify records/decision-studionet-0x62ce271037.json --refetch   # re-reads studionet, compares rawSha256
# offline: from a saved eth_getTransactionByHash answer
node bin/glaudit.mjs --raw tx.json --code contract.py --out records
# Bradbury / Clarke (chain 4221): same command with --net clarke, --net bradbury or --net chain
node bin/glaudit.mjs controls      # the control catalogue as Markdown
npm test                           # 22 tests, no network
```

The CLI accepts a bare hash, an `explorer-studio.genlayer.com/tx/…` URL, or a dashboard link.

- `--format json,html,pdf` picks the outputs.
- `--risk` takes one of `not-assessed`, `high-risk-annex-iii`, `high-risk-annex-i`, `limited-risk-art-50`, `minimal-risk` or `out-of-scope`.
- `--rpc` overrides the RPC endpoint.

The library entry point is `src/audit.mjs`, which exports `fetchRecord`, `recordFromStudioRaw`, `recordFromChainModel`, `sign` and `verify`.

The PDF is written directly, without a browser or any dependency. Its bytes are deterministic for a given record, so the PDF itself can be hashed and filed.

## How a record stays checkable

- **`source.rawSha256`** is the SHA-256 of the studionet answer in canonical JSON, leaving out `current_timestamp`, the one field that changes on every read. All 18 transactions read twice, about ten minutes apart, gave the same digest. `verify --refetch` re-reads the transaction and compares the digest. If studionet no longer returns the transaction, the command says so, and the record is then the only copy.
- **Evidence hashes** are SHA-256 of the exact receipt bytes: each equivalence output and each result as GenVM encodes them. The tests recompute every one of the 57 evidence hashes directly from the raw answers.
- **`integrity.recordDigest`** covers the whole record. `sign` appends a review that names the digest it signs, sets `previousDigest` and re-seals, so editing a review or the outcome after filing breaks `verify`.
- **The deployed-code check.** For the ReleaseAttest deploy, `subject.contractCodeSha256` matched three other hashes: the source hash studionet returns today, the hash of `contracts/release-attest/contracts/release_attest.py` in this kit, and the hash published in its LIVE_EVIDENCE (`53f8583d…`).

## How this differs from existing kit work

- **Transaction Autopsy** ([clarke-network-dashboard `autopsy.html`](https://github.com/yoyoblair333-wq/clarke-network-dashboard), core `src/autopsy/core.mjs`) explains a transaction on a web page for a developer. This tool reuses that core unchanged; it is vendored in `vendor/dash/`, and the tests check it against the hashes in [`vendor/VENDORED.md`](vendor/VENDORED.md). That reuse covers the rounds, votes, appeals, verdict text, calldata and result decoding, and the paced chain-4221 lookup. The core's decoding rules are the same as `integrations/genlayer-mcp` `src/studio.ts`. What this tool adds, and what neither of those keeps, is everything a reviewer needs to file and later check the decision:
  - per-node hashes: the result, each equivalence output and the contract state;
  - the model each node actually billed;
  - whether each dissenter's bytes matched the leader's, and `nondet_disagree`;
  - web targets declared in the source, with line numbers;
  - a stable JSON Schema and JSON-LD context;
  - deterministic digests, and reviewer sign-off that chains them;
  - the retention date;
  - the provision-by-provision mapping;
  - a PDF a compliance officer can file.

  This tool has no explorer UI and does not duplicate the Autopsy page.
- **`integrations/glevidence`** works inside a contract. It snapshots web pages while the contract runs, so validators agree on evidence hashes. This tool works after the fact, on any transaction, with no change to the contract. The two fit together: recommendation D4 ("snapshot your sources") is what glevidence does, and if a contract uses it, its snapshot hashes and URLs appear in the agreed output, which this tool lists as `agreed-output` sources.
- **`integrations/genlayer-mcp`** lets an assistant read and explain chain data in conversation. It produces no sealed record and no regulatory mapping.
- **`contracts/release-attest`** attests node releases on chain. Here it is only the test subject, because it is a real web-plus-LLM contract with live dissent.

No other kit item maps GenLayer data to the AI Act, NIST AI RMF or ISO/IEC 42001.

## Verified, and not

| Claim | How it was checked |
|---|---|
| Records build, match the schema and verify for real studionet transactions | 19 full `eth_getTransactionByHash` answers recorded by `scripts/capture-fixtures.mjs` (`test/fixtures/studionet.json.gz`, not trimmed); Ajv 2020-12 validation in the tests |
| Live studionet path | `glaudit <hash>` and `verify --refetch` run against https://studio.genlayer.com/api on 2026-12-04 (the files in `examples/`) |
| Verdicts | the same codes as the Autopsy page for its 8 curated cases (vendored rules, asserted in the tests) |
| Dissent facts and model substitution | asserted against hand-read raw fields in the tests |
| Chain 4221 (Bradbury, Clarke) | **offline only.** The chain RPC cannot be reached from the build machine, so the test drives the vendored `autopsyChain` against a synthetic Clarke node. The node is built the same way as the dashboard's autopsy tests: real ABI-encoded events and `getStoredTransactionDataLight` answers. Not run against the live chain. |
| Provision texts | fetched from the EUR-Lex consolidated PDF and NIST pages on 2026-12-04; the quotes are short phrases |
| The meaning of `nondet_disagree` | **not verified.** Reading it as a block index is an inference from the data |

## Limits

- **The receipt does not log fetches.** The record lists URLs that the contract source declares, the input contains or the agreed output mentions. It cannot prove which pages a validator actually requested or what bytes came back (GenLayer recommendation G1).
- **No model reasoning.** Prompts and completions are not in receipts, so explanations stop at the procedure (Art. 86, G2).
- **Chain 4221 records are thinner.** ConsensusMain events carry votes but no outputs, models or equivalence data, so the evidence section is empty and several mappings drop to Partial or Gap. The record says so in `gaps`.
- **Studionet is a development network.** Retention is the deployer's job; this file is the copy to keep.
- **Static checks have limits.** Equivalence-principle tags come from a static read of the source (the Autopsy's `reachableSource`, three call levels deep). The flags for LLM and web use cover the whole contract source.
- **Not legal advice.** The statuses describe what the data contains, not whether anyone complies. A system's risk class depends on its use, which only the deployer knows. The record carries that as `context.riskClassification`, set by the deployer, with `not-assessed` as the default.

## Files

```text
bin/glaudit.mjs                 CLI: build, sign, verify, render, controls
src/record.mjs                  record assembly, hashes, source targets, signals (on top of the vendored Autopsy core)
src/mapping.mjs                 control catalogue (AI Act, NIST AI RMF, ISO/IEC 42001), statuses, recommendations
src/audit.mjs                   public API: fetchRecord, recordFromStudioRaw, recordFromChainModel, sign, verify
src/html.mjs, src/pdf.mjs       the "Decision record" report (HTML; PDF written directly, deterministic)
schema/audit-record.schema.json JSON Schema 2020-12 for records (v1.0.0)
schema/context.jsonld           JSON-LD context (PROV-O and Dublin Core terms where they fit)
vendor/                         Transaction Autopsy core, unchanged, with hashes
scripts/capture-fixtures.mjs    re-records the studionet fixtures (reads only, paced 1 s)
test/                           22 tests and the fixtures
examples/                       live records, HTML and PDF reports, and a signed copy
```

MIT. The vendored files are MIT, from clarke-network-dashboard.
