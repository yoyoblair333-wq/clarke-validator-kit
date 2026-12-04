// Plain-English explanations built ONLY from decoded fields. Nothing here adds a fact that is not in the input;
// when a field is missing the sentence says so instead of guessing.
export const short = (a: string | null | undefined) => (a && /^0x[0-9a-fA-F]{40}$/.test(a) ? `${a.slice(0, 6)}…${a.slice(-4)}` : a || 'unknown');
export const shortHash = (h: string | null | undefined) => (h && h.length > 20 ? `${h.slice(0, 10)}…${h.slice(-6)}` : h || 'unknown');

export function duration(sec: number | null | undefined): string | null {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return null;
  const s = Math.round(sec);
  if (s < 90) return `${s} s`;
  const m = Math.floor(s / 60); const r = s % 60;
  if (m < 90) return `${m} min ${r} s`;
  const h = Math.floor(m / 60); return `${h} h ${m % 60} min`;
}

const fmtArg = (v: unknown): string => {
  if (typeof v === 'string') return JSON.stringify(v.length > 60 ? v.slice(0, 57) + '...' : v);
  try { const s = JSON.stringify(v); return s && s.length > 60 ? s.slice(0, 57) + '...' : String(s); } catch { return String(v); }
};
export const callSig = (method: string | null, args: unknown[] | null) => (method ? `${method}(${(args || []).slice(0, 6).map(fmtArg).join(', ')}${(args || []).length > 6 ? ', ...' : ''})` : null);

export function tally(votes: Record<string, string>): Record<string, number> {
  const t: Record<string, number> = {};
  for (const v of Object.values(votes)) t[v] = (t[v] || 0) + 1;
  return t;
}
const tallyText = (t: Record<string, number>) => Object.entries(t).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${n} ${k}`).join(', ') || 'no revealed votes';

export interface TxForExplain {
  networkName: string; type: string; contract: string | null; sender: string | null; method: string | null; args: unknown[] | null;
  status: string | null; result: string | null; execution?: string | null;
  rounds: { kind: string; leader: string | null; committeeSize: number; voteTally: Record<string, number>; outcome: string | null }[];
  appeals: number; leaderTimeouts?: number | null;
  timing: { secondsToAccept: number | null; secondsToFinalize: number | null; basis: string };
  returned?: { status: string | null; value: unknown } | null;
  gaps: string[];
}

export function explainTransaction(t: TxForExplain): string {
  const out: string[] = [];
  const sig = callSig(t.method, t.args);
  if (t.type === 'deploy') out.push(`This transaction on ${t.networkName} deployed an Intelligent Contract${t.contract ? ` at ${t.contract}` : ''}${t.sender ? `, sent by ${short(t.sender)}` : ''}.`);
  else if (t.type === 'call') out.push(`This transaction on ${t.networkName} ${sig ? `called ${sig}` : 'called a method that could not be decoded'} on contract ${t.contract ? short(t.contract) : '(unknown)'}${t.sender ? `, sent by ${short(t.sender)}` : ''}.`);
  else out.push(`This is a ${t.type} transaction on ${t.networkName}${t.contract ? ` to ${short(t.contract)}` : ''}.`);
  if (t.rounds.length) {
    out.push(`Consensus took ${t.rounds.length} round${t.rounds.length > 1 ? 's' : ''}:`);
    t.rounds.forEach((r, i) => {
      out.push(`  ${i + 1}. ${r.kind}${r.leader ? `, leader ${short(r.leader)}` : ''}, ${r.committeeSize} validator${r.committeeSize === 1 ? '' : 's'}; votes: ${tallyText(r.voteTally)}; outcome: ${r.outcome || 'not closed in the data read'}.`);
    });
  } else out.push('No consensus round was found in the data read.');
  out.push(t.appeals > 0 ? `It was appealed ${t.appeals} time${t.appeals > 1 ? 's' : ''}.` : 'No appeal was started.');
  if (t.leaderTimeouts) out.push(`The leader timed out ${t.leaderTimeouts} time${t.leaderTimeouts > 1 ? 's' : ''}, so leadership rotated.`);
  out.push(`Current status: ${t.status || 'unknown'}${t.result ? ` (consensus result ${t.result})` : ''}${t.execution ? `; execution ${t.execution}` : ''}.`);
  const acc = duration(t.timing.secondsToAccept); const fin = duration(t.timing.secondsToFinalize);
  if (acc || fin) out.push(`Timing (${t.timing.basis}): ${acc ? `accepted ${acc} after submission` : 'acceptance time not available'}${fin ? `, finalized ${fin} after submission` : ''}.`);
  if (t.returned && t.returned.status) {
    let v = ''; try { v = JSON.stringify(t.returned.value); } catch { v = String(t.returned.value); }
    out.push(`The leader's execution ended with "${t.returned.status}"${v && v !== 'null' ? `: ${v.length > 200 ? v.slice(0, 197) + '...' : v}` : ''}.`);
  }
  for (const g of t.gaps) out.push(`Note: ${g}`);
  return out.join('\n');
}

export interface ValidatorForExplain {
  networkName: string; address: string; moniker: string | null; status: string; selfStakeGen: number | null; delegatedStakeGen: number | null;
  window: string; votes: Record<string, number>; votesTotal: number; leaderActivations: number; replacedOut: number; strikes: number; bans: number; bannedNow: boolean;
}
export function explainValidator(v: ValidatorForExplain): string {
  const out: string[] = [];
  out.push(`${v.moniker ? `${v.moniker} (${v.address})` : v.address} on ${v.networkName}: status ${v.status}.`);
  if (v.selfStakeGen != null) out.push(`Stake now: ${v.selfStakeGen.toLocaleString('en-US')} GEN self-stake and ${(v.delegatedStakeGen ?? 0).toLocaleString('en-US')} GEN delegated (validatorView).`);
  out.push(`In ${v.window}: ${v.votesTotal} revealed vote${v.votesTotal === 1 ? '' : 's'}${v.votesTotal ? ` (${tallyText(v.votes)})` : ''}, ${v.leaderActivations} leader activation${v.leaderActivations === 1 ? '' : 's'}, replaced out of a committee ${v.replacedOut} time${v.replacedOut === 1 ? '' : 's'}, ${v.strikes} idleness strike${v.strikes === 1 ? '' : 's'}, ${v.bans} ban event${v.bans === 1 ? '' : 's'}.`);
  if (v.bannedNow) out.push('The staking contract lists it as banned right now.');
  return out.join('\n');
}
