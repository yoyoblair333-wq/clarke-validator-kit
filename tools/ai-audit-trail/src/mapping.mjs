// Control catalogue and per-record evaluation.
//
// Sources (checked 2026-12-04):
//   * Regulation (EU) 2024/1689 (AI Act), consolidated text of 27 July 2026 including amending Regulation (EU) 2026/1744
//     (M1): https://eur-lex.europa.eu/eli/reg/2024/1689/2026-07-27/eng/pdf . Quotes are short phrases of that text.
//     Art. 113 as amended: Chapter III high-risk obligations apply from 2 December 2027 (Art. 6(2) + Annex III systems)
//     and 2 August 2028 (Art. 6(1) + Annex I systems).
//   * NIST AI RMF 1.0 (NIST AI 100-1), core subcategories: https://airc.nist.gov/airmf-resources/airmf/5-sec-core/
//   * ISO/IEC 42001:2023 (https://www.iso.org/standard/81230.html). Control numbers and titles only, as printed in NIST's
//     "NIST AI RMF to ISO/IEC FDIS 42001 Crosswalk" (https://airc.nist.gov/docs/NIST_AI_RMF_to_ISO_IEC_42001_Crosswalk.pdf),
//     which numbers them B.x. No standard text is reproduced.
//
// Status values:
//   evidenced  the record holds the data the provision asks to be recorded or disclosed, for this decision
//   partial    the record holds part of it; the note says what is missing
//   gap        GenLayer receipts do not expose it today; a recommendation says who can close it
//   deployer   an organisational duty of the deployer; the record gives a field or hook to document it
//   context    applies only to a specific use case (named in the note)
export const SOURCES = {
  aiact: { short: 'EU AI Act', name: 'Regulation (EU) 2024/1689 (AI Act)', version: 'consolidated 2026-07-27 (incl. Regulation (EU) 2026/1744)', url: 'https://eur-lex.europa.eu/eli/reg/2024/1689/2026-07-27/eng/pdf' },
  nist: { short: 'NIST AI RMF', name: 'NIST AI RMF 1.0 (NIST AI 100-1)', version: '1.0', url: 'https://airc.nist.gov/airmf-resources/airmf/5-sec-core/' },
  iso: { short: 'ISO/IEC 42001', name: 'ISO/IEC 42001:2023', version: '2023 (numbers as printed in the NIST crosswalk)', url: 'https://www.iso.org/standard/81230.html', crosswalk: 'https://airc.nist.gov/docs/NIST_AI_RMF_to_ISO_IEC_42001_Crosswalk.pdf' },
};
export const APPLICATION_DATES = [
  { what: 'AI Act general application', date: '2026-08-02' },
  { what: 'High-risk obligations, Art. 6(2) + Annex III systems (as amended by Reg. 2026/1744)', date: '2027-12-02' },
  { what: 'High-risk obligations, Art. 6(1) + Annex I systems (as amended by Reg. 2026/1744)', date: '2028-08-02' },
];

const has = (x) => x != null && !(Array.isArray(x) && !x.length) && x !== '';
const R = (rec) => rec.deliberation.rounds;
const anyVote = (rec, f) => R(rec).some((r) => r.votes.some(f));
const chain = (rec) => rec.source.network !== 'studionet';

/** id, framework, ref, title, quote (short phrase from the official text, or null), evaluate(rec) -> {status, fields, note} */
export const CONTROLS = [
  // ---------------- EU AI Act ----------------
  { id: 'AIA-12-1', fw: 'aiact', ref: 'Art. 12(1)', title: 'Automatic recording of events (logs)', quote: 'automatic recording of events (logs) over the lifetime of the system',
    evaluate: (rec) => {
      const ts = rec.outcome.timestamps; const ok = R(rec).length > 0 && has(ts.decided || ts.finalized);
      return { status: ok ? 'evidenced' : 'partial', fields: ['deliberation.rounds', 'outcome.timestamps', 'source.rawSha256'], note: ok ? `${R(rec).length} consensus round(s) with per-node votes and timestamps were recorded automatically by the network; this record freezes them with a digest.` : 'Some lifecycle timestamps are missing from what the network exposed.' };
    } },
  { id: 'AIA-12-2a', fw: 'aiact', ref: 'Art. 12(2)(a)', title: 'Logs that help identify risk situations', quote: 'identifying situations that may result in the high-risk AI system presenting a risk',
    evaluate: (rec) => ({ status: 'evidenced', fields: ['deliberation.signals'], note: rec.deliberation.signals.length ? `Risk signals found: ${rec.deliberation.signals.map((s) => s.code).join(', ')}.` : 'Checked for dissent, rotations, appeals, timeouts, leader-only mode, stopped contracts and non-deterministic disagreement: none found.' }) },
  { id: 'AIA-12-2b', fw: 'aiact', ref: 'Art. 12(2)(b) + Art. 72', title: 'Logs that support post-market monitoring', quote: 'facilitating the post-market monitoring referred to in Article 72',
    evaluate: () => ({ status: 'partial', fields: ['@id', 'subject.contract', 'deliberation.signals'], note: 'One record per decision, with a stable schema that can be aggregated per contract. The monitoring plan itself (Art. 72(1)) is the provider\'s document, not something a transaction holds.' }) },
  { id: 'AIA-12-2c', fw: 'aiact', ref: 'Art. 12(2)(c) + Art. 26(5)', title: 'Logs that let the deployer monitor operation', quote: 'monitoring the operation of high-risk AI systems referred to in Article 26(5)',
    evaluate: (rec) => ({ status: chain(rec) ? 'partial' : 'evidenced', fields: ['deliberation.rounds[].votes[].executionResult', 'deliberation.rounds[].votes[].durationMs', 'deliberation.rounds[].votes[].model'], note: chain(rec) ? 'Votes and blocks are present; per-node execution results, durations and models are not in chain events.' : 'Per-node execution result, duration, configured model and billed model are recorded for every seat.' }) },
  { id: 'AIA-12-3', fw: 'aiact', ref: 'Art. 12(3)(a)-(d)', title: 'Extra logging for remote biometric identification (Annex III point 1(a))', quote: null,
    evaluate: (rec) => ({ status: 'context', fields: ['outcome.timestamps', 'oversight.reviews'], note: `Only for Annex III point 1(a) systems. If it applied: start/end times are present (${rec.outcome.timestamps.submitted ? 'yes' : 'no'}); the natural persons who verified results (point (d)) are only present if a reviewer signs the record.` }) },
  { id: 'AIA-13-1', fw: 'aiact', ref: 'Art. 13(1)', title: 'Operation transparent enough to interpret the output', quote: null,
    evaluate: (rec) => ({ status: rec.outcome.output ? 'partial' : 'gap', fields: ['outcome.output', 'outcome.verdict', 'system.equivalence'], note: rec.outcome.output ? 'The agreed output, how it was agreed and the equivalence rule are recorded. The models\' own reasoning (prompts and completions) is not in the receipt.' : 'The output is not exposed by this network\'s events.' }) },
  { id: 'AIA-13-3b', fw: 'aiact', ref: 'Art. 13(3)(b)(ii)', title: 'Accuracy, robustness and their metrics', quote: 'the level of accuracy, including its metrics, robustness and cybersecurity',
    evaluate: (rec) => ({ status: 'partial', fields: ['outcome.agreement', 'system.modelsObserved'], note: `Per-decision agreement only (${rec.outcome.agreement ? `${rec.outcome.agreement.agree} of ${rec.outcome.agreement.counted} counted votes` : 'not available'}). Validator agreement is a consistency measure, not accuracy against ground truth.` }) },
  { id: 'AIA-13-3d', fw: 'aiact', ref: 'Art. 13(3)(d)', title: 'Human oversight measures, incl. technical measures', quote: 'the human oversight measures referred to in Article 14, including the technical measures put in place',
    evaluate: (rec) => ({ status: 'partial', fields: ['oversight'], note: `Protocol measures recorded: appeal window${rec.oversight.appealWindowSeconds != null ? ` (${rec.oversight.appealWindowSeconds} s)` : ''}, leader rotation, cancellation. Human measures are documented only through oversight.reviews.` }) },
  { id: 'AIA-13-3f', fw: 'aiact', ref: 'Art. 13(3)(f)', title: 'Mechanisms to collect, store and interpret logs', quote: 'a description of the mechanisms included within the high-risk AI system',
    evaluate: () => ({ status: 'evidenced', fields: ['schema', 'integrity', 'source'], note: 'This tool is such a mechanism: a published JSON Schema, a JSON-LD context, digests and a verify command.' }) },
  { id: 'AIA-14-4a', fw: 'aiact', ref: 'Art. 14(4)(a)', title: 'Overseer understands capacities and limitations', quote: 'to properly understand the relevant capacities and limitations',
    evaluate: (rec) => ({ status: rec.system.modelsObserved.length ? 'partial' : 'gap', fields: ['system.modelsObserved', 'system.equivalence', 'gaps'], note: rec.system.modelsObserved.length ? `Models involved: ${rec.system.modelsObserved.join(', ')}. Limits of the record are listed in gaps.` : 'No model labels are exposed for this network.' }) },
  { id: 'AIA-14-4b', fw: 'aiact', ref: 'Art. 14(4)(b)', title: 'Awareness of automation bias', quote: 'automatically relying or over-relying on the output',
    evaluate: (rec) => ({ status: 'deployer', fields: ['deliberation.signals', 'outcome.agreement'], note: `The report shows dissent and agreement next to the output so a reviewer does not read consensus as certainty${rec.deliberation.signals.some((s) => s.code === 'DISSENT') ? ' (this decision had dissent)' : ''}.` }) },
  { id: 'AIA-14-4c', fw: 'aiact', ref: 'Art. 14(4)(c)', title: 'Correct interpretation of the output', quote: 'to correctly interpret the high-risk AI system’s output',
    evaluate: (rec) => ({ status: rec.outcome.output ? 'partial' : 'gap', fields: ['outcome.output', 'outcome.verdict'], note: 'Decoded output plus a plain-English verdict built only from recorded facts (Transaction Autopsy rules).' }) },
  { id: 'AIA-14-4d', fw: 'aiact', ref: 'Art. 14(4)(d)', title: 'Decide not to use / disregard the output', quote: 'to decide, in any particular situation, not to use the high-risk AI system',
    evaluate: () => ({ status: 'deployer', fields: ['oversight.reviews'], note: 'On chain the agreed state change applies on acceptance. A deployer can still decline to act on it off chain; record that with `glaudit sign --decision overridden`.' }) },
  { id: 'AIA-14-4e', fw: 'aiact', ref: 'Art. 14(4)(e)', title: 'Intervene or interrupt', quote: 'to intervene in the operation of the high-risk AI system or interrupt the system',
    evaluate: (rec) => ({ status: 'partial', fields: ['oversight.appealWindowSeconds', 'deliberation.appeals'], note: `The appeal is the only in-protocol intervention after a decision${rec.oversight.appealWindowSeconds != null ? ` and was open for ${rec.oversight.appealWindowSeconds} s` : ''}; ${rec.oversight.appealsFiled} filed. No per-contract "stop" control is exposed by the reads this tool makes.` }) },
  { id: 'AIA-19-1', fw: 'aiact', ref: 'Art. 19(1)', title: 'Provider keeps logs at least six months', quote: 'at least six months, unless provided otherwise',
    evaluate: (rec) => ({ status: 'gap', fields: ['retention'], note: `${rec.retention.networkPersistence} Keep this file (and its digest) until at least ${rec.retention.keepUntil || 'six months after generation'}.` }) },
  { id: 'AIA-26-2', fw: 'aiact', ref: 'Art. 26(2)', title: 'Deployer assigns human oversight to competent persons', quote: 'assign human oversight to natural persons who have the necessary competence, training and authority',
    evaluate: (rec) => ({ status: rec.oversight.reviews.length ? 'evidenced' : 'deployer', fields: ['oversight.reviews'], note: rec.oversight.reviews.length ? `${rec.oversight.reviews.length} review(s) signed: ${rec.oversight.reviews.map((r) => `${r.reviewer} (${r.decision})`).join('; ')}.` : 'No reviewer has signed this record. Use `glaudit sign`.' }) },
  { id: 'AIA-26-5', fw: 'aiact', ref: 'Art. 26(5)', title: 'Deployer monitors operation', quote: 'monitor the operation of the high-risk AI system on the basis of the instructions for use',
    evaluate: (rec) => ({ status: 'deployer', fields: ['deliberation.signals'], note: 'Run the tool over every decision the deployment relies on; signals give the monitoring triggers.' }) },
  { id: 'AIA-26-6', fw: 'aiact', ref: 'Art. 26(6)', title: 'Deployer keeps automatically generated logs', quote: 'shall keep the logs automatically generated',
    evaluate: (rec) => ({ status: 'deployer', fields: ['retention.keepUntil', 'integrity.recordDigest'], note: `Minimum retention computed: keep until ${rec.retention.keepUntil || '(set at generation)'}.` }) },
  { id: 'AIA-86-1', fw: 'aiact', ref: 'Art. 86(1)', title: 'Explanation of an individual decision', quote: 'clear and meaningful explanations',
    evaluate: (rec) => ({ status: 'partial', fields: ['subject', 'evidence', 'deliberation', 'outcome.verdict'], note: 'The record explains the procedure (inputs, evidence hashes, who voted how, why it ended). It does not hold the models\' reasoning, which an explanation of the main elements of the decision may need.' }) },
  // ---------------- NIST AI RMF 1.0 ----------------
  { id: 'NIST-GV-1.4', fw: 'nist', ref: 'GOVERN 1.4', title: 'Transparent risk-management process and outcomes', quote: 'The risk management process and its outcomes are established through transparent policies',
    evaluate: () => ({ status: 'partial', fields: ['compliance', 'integrity'], note: 'Gives each automated outcome a verifiable, schema-bound record; the policies are the organisation\'s.' }) },
  { id: 'NIST-GV-6.1', fw: 'nist', ref: 'GOVERN 6.1', title: 'Third-party AI risks', quote: 'Policies and procedures are in place that address AI risks associated with third-party entities',
    evaluate: (rec) => ({ status: rec.system.providersObserved.length ? 'evidenced' : 'gap', fields: ['system.providersObserved', 'system.modelsObserved'], note: rec.system.providersObserved.length ? `Third-party model providers in this decision: ${rec.system.providersObserved.join(', ')}.` : 'Providers are not exposed on this network.' }) },
  { id: 'NIST-MP-3.5', fw: 'nist', ref: 'MAP 3.5', title: 'Human oversight processes documented', quote: 'Processes for human oversight are defined, assessed, and documented',
    evaluate: (rec) => ({ status: rec.oversight.reviews.length ? 'evidenced' : 'deployer', fields: ['oversight'], note: 'Protocol oversight is recorded; human review is recorded when signed.' }) },
  { id: 'NIST-MS-2.4', fw: 'nist', ref: 'MEASURE 2.4', title: 'Behaviour monitored in production', quote: 'The functionality and behavior of the AI system and its components',
    evaluate: (rec) => ({ status: chain(rec) ? 'partial' : 'evidenced', fields: ['deliberation.rounds'], note: 'Per-component (node) behaviour for this decision.' }) },
  { id: 'NIST-MS-2.8', fw: 'nist', ref: 'MEASURE 2.8', title: 'Transparency and accountability risks examined', quote: 'Risks associated with transparency and accountability',
    evaluate: (rec) => ({ status: 'partial', fields: ['compliance.gaps'], note: `${rec.compliance?.summary?.gap ?? 'Several'} transparency gaps are listed with owners.` }) },
  { id: 'NIST-MS-2.9', fw: 'nist', ref: 'MEASURE 2.9', title: 'Output interpreted within its context', quote: 'AI system output is interpreted within its context',
    evaluate: (rec) => ({ status: rec.outcome.output ? 'partial' : 'gap', fields: ['outcome', 'system.equivalence'], note: 'Output, equivalence rule and verdict are recorded together.' }) },
  { id: 'NIST-MS-3.3', fw: 'nist', ref: 'MEASURE 3.3', title: 'Feedback and appeal of outcomes', quote: 'report problems and appeal system outcomes',
    evaluate: (rec) => ({ status: 'partial', fields: ['deliberation.appeals', 'oversight.appealWindowSeconds'], note: 'On-chain appeal exists for any address with a bond; affected persons without a wallet need a deployer channel.' }) },
  { id: 'NIST-MG-2.4', fw: 'nist', ref: 'MANAGE 2.4', title: 'Supersede, disengage, deactivate', quote: 'to supersede, disengage',
    evaluate: () => ({ status: 'gap', fields: ['oversight.protocolInterventions'], note: 'No per-contract pause is exposed by the network reads this tool makes; a deployer can stop calling the contract or build a pause into it.' }) },
  { id: 'NIST-MG-4.1', fw: 'nist', ref: 'MANAGE 4.1', title: 'Post-deployment monitoring', quote: 'Post-deployment AI system monitoring plans are implemented',
    evaluate: () => ({ status: 'deployer', fields: ['deliberation.signals'], note: 'Signals are machine-readable for a monitoring job.' }) },
  { id: 'NIST-MG-4.3', fw: 'nist', ref: 'MANAGE 4.3', title: 'Incidents and errors communicated', quote: 'Incidents and errors are communicated to relevant AI actors',
    evaluate: (rec) => ({ status: 'deployer', fields: ['deliberation.signals', 'outcome.verdict'], note: rec.deliberation.signals.length ? 'This decision has signals worth reviewing before it is relied on.' : 'No incident signals in this decision.' }) },
  // ---------------- ISO/IEC 42001 (numbers/titles as in the NIST crosswalk) ----------------
  { id: 'ISO-B.6.2.8', fw: 'iso', ref: 'B.6.2.8', title: 'AI system recording of event logs', quote: null,
    evaluate: (rec) => ({ status: 'evidenced', fields: ['deliberation', 'integrity'], note: 'Event log of one decision, with digest.' }) },
  { id: 'ISO-B.6.2.6', fw: 'iso', ref: 'B.6.2.6', title: 'AI system operation and monitoring', quote: null,
    evaluate: (rec) => ({ status: chain(rec) ? 'partial' : 'evidenced', fields: ['deliberation.rounds[].votes'], note: 'Per-node operation facts.' }) },
  { id: 'ISO-B.7.5', fw: 'iso', ref: 'B.7.5', title: 'Data provenance', quote: null,
    evaluate: (rec) => ({ status: rec.evidence.items.length ? 'partial' : 'gap', fields: ['evidence'], note: rec.evidence.items.length ? 'Agreed outputs are hashed; declared sources are listed. Fetched bytes are not in the receipt.' : 'No evidence bytes exposed.' }) },
  { id: 'ISO-B.8.2', fw: 'iso', ref: 'B.8.2', title: 'System documentation and information for users', quote: null,
    evaluate: () => ({ status: 'partial', fields: ['system', 'outcome.verdict'], note: 'Decision-level information; system-level documentation is the provider\'s.' }) },
  { id: 'ISO-B.8.4', fw: 'iso', ref: 'B.8.4', title: 'Communication of incidents', quote: null,
    evaluate: () => ({ status: 'deployer', fields: ['deliberation.signals'], note: 'Signals mark candidate incidents.' }) },
];

/** Recommendations, keyed by the gap they close. `who`: genlayer (protocol / node / Studio) or deployer. */
export const RECOMMENDATIONS = [
  { who: 'genlayer', id: 'G1', title: 'Log what validators fetched', text: 'Add to each receipt the URL, HTTP status, retrieval time and SHA-256 of every gl.nondet.web response a node used. Today only the agreed equivalence output is kept, so a reviewer cannot tie an outcome to the pages behind it.', closes: ['ISO-B.7.5', 'AIA-86-1', 'AIA-13-1'] },
  { who: 'genlayer', id: 'G2', title: 'Hash prompts and completions', text: 'Record SHA-256 of each exec_prompt prompt and completion (not the text) per node, so reasoning can be produced later from the node\'s own logs and checked against the receipt.', closes: ['AIA-13-1', 'AIA-86-1', 'AIA-14-4c'] },
  { who: 'genlayer', id: 'G3', title: 'Name the block a validator rejected', text: 'Document nondet_disagree in the receipt schema (which equivalence block failed and why) and expose it on chain 4221, not only on Studio.', closes: ['AIA-12-2a'] },
  { who: 'genlayer', id: 'G4', title: 'Expose model labels on chain 4221', text: 'Emit the model identifier (or its hash) each validator used in the vote reveal; chain events today carry votes without models.', closes: ['AIA-12-2c', 'NIST-GV-6.1'] },
  { who: 'genlayer', id: 'G5', title: 'Retention guarantee and export', text: 'Publish how long Studio and testnet receipts are retained, and offer a signed export of a transaction\'s receipts.', closes: ['AIA-19-1'] },
  { who: 'genlayer', id: 'G6', title: 'Optional human-in-the-loop hook', text: 'A contract-level option to hold acceptance for a named reviewer address within the appeal window, so human oversight can be in-protocol, not only off chain.', closes: ['AIA-14-4d', 'AIA-14-4e', 'NIST-MG-2.4'] },
  { who: 'deployer', id: 'D1', title: 'Decide whether the use is high-risk', text: 'Fill context.riskClassification and context.intendedPurpose (glaudit --risk, --purpose). Obligations for Annex III systems apply from 2 December 2027 under the amended Art. 113.', closes: [] },
  { who: 'deployer', id: 'D2', title: 'Sign reviews', text: 'Have a named, competent person review decisions you act on and sign the record (glaudit sign). Each signature chains the digest.', closes: ['AIA-26-2', 'NIST-MP-3.5', 'AIA-14-4d'] },
  { who: 'deployer', id: 'D3', title: 'Keep the records', text: 'Store each JSON record and PDF in write-once storage until retention.keepUntil at the earliest; keep the digest list separately.', closes: ['AIA-19-1', 'AIA-26-6'] },
  { who: 'deployer', id: 'D4', title: 'Snapshot your sources', text: 'If a decision depends on web pages, archive those pages at call time with their hashes; the network does not.', closes: ['ISO-B.7.5'] },
  { who: 'deployer', id: 'D5', title: 'Give affected people a channel', text: 'On-chain appeal needs a wallet and a bond. Offer a human channel for explanations and complaints and log it next to the record.', closes: ['NIST-MS-3.3', 'AIA-86-1'] },
  { who: 'deployer', id: 'D6', title: 'Watch the signals', text: 'Alert on DISSENT, ROTATION, APPEAL, NO_AGREEMENT, MODEL_SUBSTITUTED and AGREE_DIFFERENT_OUTPUT across all decisions of a contract.', closes: ['AIA-26-5', 'NIST-MG-4.1'] },
];

export function evaluate(rec) {
  const pass1 = CONTROLS.map((c) => ({ id: c.id, framework: SOURCES[c.fw].short, ref: c.ref, title: c.title, quote: c.quote, source: SOURCES[c.fw].url, ...c.evaluate(rec) }));
  const summary = { evidenced: 0, partial: 0, gap: 0, deployer: 0, context: 0 };
  for (const x of pass1) summary[x.status]++;
  const withSummary = { ...rec, compliance: { summary } };
  const mappings = CONTROLS.map((c) => ({ id: c.id, framework: SOURCES[c.fw].short, ref: c.ref, title: c.title, quote: c.quote, source: SOURCES[c.fw].url, ...c.evaluate(withSummary) }));
  const open = new Set(mappings.filter((m) => m.status === 'gap' || m.status === 'partial' || m.status === 'deployer').map((m) => m.id));
  const recommendations = RECOMMENDATIONS.map((r) => ({ ...r, closes: r.closes.filter((id) => open.has(id)) })).filter((r) => r.closes.length || r.who === 'deployer' && r.id === 'D1');
  return {
    frameworks: Object.values(SOURCES), applicationDates: APPLICATION_DATES, summary, mappings,
    gaps: mappings.filter((m) => m.status === 'gap').map((m) => ({ id: m.id, ref: m.ref, note: m.note })),
    recommendations: { genlayer: recommendations.filter((r) => r.who === 'genlayer'), deployer: recommendations.filter((r) => r.who === 'deployer') },
  };
}
