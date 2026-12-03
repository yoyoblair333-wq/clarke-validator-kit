"""Validate GenLayer's fee simulator against fee settlements observed on testnet.

Input: data/settlements.json, built by collect.js from the public RPC. It holds one record per
finalized GenLayer transaction:
  - its consensus record (genlayer-js getTransaction): deployment, result, last-round validators,
    last-round votes, leader index;
  - every fee event emitted when it settled:
      FeesProcessor 0x1a575cc1  payout   (round, recipient, amount, isLeaderFee)
      FeesProcessor 0xb53a9a42  burn     (round, recipient, amount)
      FeesProcessor 0xa013a557  appeal bond settlement (round, appellant, bond, …)

For each transaction we rebuild the same rounds in the simulator, run its fee pipeline and its
24 invariants, and compare payouts and burns address by address, in time units.

How rounds are rebuilt:
  - last round: the real on-chain votes from the consensus record (not inferred);
  - earlier rounds of an appealed tx (only the last round's votes are readable on chain): votes
    are taken from that round's own fee events (paid = AGREE, burned = TIMEOUT, leader = the
    isLeaderFee recipient). The simulator charges DISAGREE and TIMEOUT minorities the same burn,
    so the choice between them cannot change any payout.
  - leaderTimeout / validatorsTimeout: read from the round-0 payouts (leader fee, validator fee).

Usage: python compare.py [path-to-simulator-repo] [data/settlements.json]
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '../../../feesim/src'))
DATA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'data', 'settlements.json')
sys.path.insert(0, SIM)
from src.fee_simulator.protocol.models import Appeal, Rotation, Round, TransactionRoundResults, TransactionBudget  # noqa: E402
from src.fee_simulator.core.transaction_processing import process_transaction  # noqa: E402
from src.fee_simulator.specification.invariants.checker import check_all_invariants  # noqa: E402

# on-chain vote codes (genlayer-js voteTypeNumberToName) -> simulator votes
VOTE = {1: 'AGREE', 4: 'DISAGREE', 3: 'TIMEOUT', 5: 'DETERMINISTIC_VIOLATION', 0: 'IDLE', 2: 'DISAGREE'}
ASSUMED = {2: 'FINISHED_WITH_ERROR treated as DISAGREE', 0: 'NOT_VOTED treated as IDLE'}


DATA_SHA256 = 'd7b3dcb2d677d1f5c860df73c15a4c47ab76228922cee913d16e4c39a1bb5264'


def load():
    """Read the compact export (see collect.js). One string per GenLayer transaction:
    txId|deployment|result|leaderIndex|lastRoundVotes|payouts|burns|bonds|sender
      payouts  round:ref:amount:isLeaderFee   burns  round:ref:amount   bonds  round:ref:bond
      ref = position in the last round's validator list, or xN = another address (N = stable id).
    Addresses are pseudonymised (positions keep identities consistent inside one transaction)."""
    import hashlib
    raw = open(DATA).read()
    if hashlib.sha256(raw.encode()).hexdigest() != DATA_SHA256:
        print('note: data file differs from the published snapshot (sha256 mismatch)')
    d = json.loads(raw)
    def addr(ref):
        return ('0x' + 'b' * 8 + '%032x' % int(ref[1:])) if ref.startswith('x') else ('0x' + 'a' * 8 + '%032x' % int(ref))
    res = {'A': 'MAJORITY_AGREE'}
    txs = []
    for line in d['txs']:
        tx, net, result, li, votes, pay, burn, bond, sender = line.split('|')
        P = [x.split(':') for x in pay.split(',') if x]; Bn = [x.split(':') for x in burn.split(',') if x]; D = [x.split(':') for x in bond.split(',') if x]
        nv = len(votes)
        t = {'txId': tx, 'net': {'b': 'bradbury', 'c': 'clarke', 'd': 'd3'}.get(net, net), 'result': res.get(result, result), 'leaderIndex': int(li),
             'votes': [int(c) for c in votes], 'vals': [addr(str(i)) for i in range(nv)], 'sender': addr(sender),
             'pay': [{'r': int(r), 'to': addr(x), 'amt': int(a), 'leader': f == '1'} for r, x, a, f in P],
             'burn': [{'r': int(r), 'to': addr(x), 'amt': int(a)} for r, x, a in Bn],
             'bond': [{'r': int(r), 'to': addr(x), 'w': [int(a)]} for r, x, a in D]}
        leader_fees_r0 = sum(1 for p in t['pay'] if p['r'] == 0 and p['leader'])
        if leader_fees_r0 > 1:
            t['skip'] = (f"leader rotation inside round 0 ({leader_fees_r0} leaders paid); on-chain events don't say which rotation each payout "
                         "belongs to, so the round can't be rebuilt exactly (see README: rotation observations)")
        txs.append(t)
    return d['meta'], txs


def rebuild(t):
    """Return (rounds, appeals, L, V, notes) for the simulator from on-chain data."""
    notes = []
    last = max([p['r'] for p in t['pay']] + [b['r'] for b in t['burn']] + [0])
    L = next((p['amt'] for p in t['pay'] if p['r'] == 0 and p['leader']), 0)
    V = next((p['amt'] for p in t['pay'] if p['r'] == 0 and not p['leader']), 0)
    rounds = []
    for r in range(last + 1):
        votes = {}
        if r == last:
            li = int(t['leaderIndex'])
            has_leader = any(p['leader'] and p['r'] == r for p in t['pay']) or r == 0
            for i, (a, code) in enumerate(zip(t['vals'], t['votes'])):
                v = VOTE.get(int(code), 'IDLE')
                if int(code) in ASSUMED: notes.append(ASSUMED[int(code)])
                votes[a] = ['LEADER_RECEIPT', v] if (has_leader and i == li) else v
        else:
            leader = next((p['to'] for p in t['pay'] if p['r'] == r and p['leader']), None)
            for p in t['pay']:
                if p['r'] == r and not p['leader']: votes[p['to']] = 'AGREE'
            for b in t['burn']:
                if b['r'] == r: votes[b['to']] = 'TIMEOUT'
            if leader: votes[leader] = ['LEADER_RECEIPT', votes.get(leader, 'AGREE')]
            notes.append(f'round {r} votes rebuilt from its fee events')
        # the simulator reads the leader from the first entry of a rotation, so put the leader first
        lead = [k for k, v in votes.items() if isinstance(v, list)]
        votes = {**{k: votes[k] for k in lead}, **{k: v for k, v in votes.items() if k not in lead}}
        rounds.append(Round(rotations=[Rotation(votes=votes)]))
    appeals = [Appeal(appealantAddress=b['to']) for b in sorted(t['bond'], key=lambda x: x['r'])]
    return rounds, appeals, L, V, last, notes


def run_sim(t):
    rounds, appeals, L, V, last, notes = rebuild(t)
    tr = TransactionRoundResults(rounds=rounds)
    budget = TransactionBudget(leaderTimeout=L, validatorsTimeout=V, appealRounds=len(appeals), rotations=[0] * max(1, len(rounds) - len(appeals)),
                               senderAddress=t['sender'], appeals=appeals)
    addrs = list(dict.fromkeys([a for r in rounds for a in r.rotations[0].votes] + [t['sender']] + [a.appealantAddress for a in appeals]))
    events, labels = process_transaction(addrs, tr, budget)
    try:
        check_all_invariants(events, budget, tr, labels); inv = 'pass'
    except Exception as e:  # noqa: BLE001
        inv = 'FAIL: ' + str(e)[:160]
    pay = collections.Counter(); burn = collections.Counter(); bond = 0; sender_cost = sender_refund = 0
    for e in events:
        if e.role in ('LEADER', 'VALIDATOR') and e.earned: pay[(e.round_index, e.address.lower(), e.role == 'LEADER')] += e.earned
        if e.burned: burn[(e.round_index, e.address.lower())] += e.burned
        if e.role == 'APPEALANT': bond += e.cost
        if e.role == 'SENDER': sender_cost += e.cost; sender_refund += e.earned
    return dict(pay=pay, burn=burn, bond=bond, L=L, V=V, last=last, labels=[str(x) for x in labels], inv=inv, notes=notes,
                sender_cost=sender_cost, sender_refund=sender_refund)


def main():
    meta, txs = load()
    out = []
    for t in txs:
        if t.get('skip'): out.append({'txId': t['txId'], 'skip': t['skip']}); continue
        s = run_sim(t)
        cpay = collections.Counter(); cburn = collections.Counter()
        for p in t['pay']: cpay[(p['r'], p['to'], p['leader'])] += p['amt']
        for b in t['burn']: cburn[(b['r'], b['to'])] += b['amt']
        cbond = sum(b['w'][0] for b in t['bond'])
        diffs = []
        for k in sorted(set(cpay) | set(s['pay']), key=str):
            if cpay.get(k, 0) != s['pay'].get(k, 0): diffs.append({'what': 'payout', 'round': k[0], 'addr': k[1], 'leaderFee': k[2], 'chain': cpay.get(k, 0), 'sim': s['pay'].get(k, 0)})
        for k in sorted(set(cburn) | set(s['burn']), key=str):
            if cburn.get(k, 0) != s['burn'].get(k, 0): diffs.append({'what': 'burn', 'round': k[0], 'addr': k[1], 'chain': cburn.get(k, 0), 'sim': s['burn'].get(k, 0)})
        if cbond != s['bond']: diffs.append({'what': 'appeal bond', 'chain': cbond, 'sim': s['bond']})
        if t['bond']: scenario = 'appeal (unsuccessful)' if t['result'] == 'MAJORITY_AGREE' else 'appeal'
        elif t['result'] == 'IDLE': scenario = 'all validators idle'
        elif t['result'] == 'MAJORITY_TIMEOUT': scenario = 'majority timeout'
        elif t['burn']: scenario = 'agree + minority burned'
        else: scenario = 'unanimous agree'
        out.append({'txId': t['txId'], 'net': t['net'], 'result': t['result'], 'scenario': scenario, 'votes_last_round': t['votes'],
                    'rounds': s['last'] + 1, 'validators_last_round': len(t['vals']), 'leaderTimeout': s['L'], 'validatorsTimeout': s['V'],
                    'labels': s['labels'], 'chain_paid': sum(cpay.values()), 'sim_paid': sum(s['pay'].values()),
                    'chain_burned': sum(cburn.values()), 'sim_burned': sum(s['burn'].values()), 'chain_bond': cbond, 'sim_bond': s['bond'],
                    'sim_sender_cost': s['sender_cost'], 'sim_sender_refund': s['sender_refund'], 'invariants': s['inv'],
                    'match': not diffs, 'diffs': diffs, 'notes': sorted(set(s['notes']))})
    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    json.dump({'meta': meta, 'results': out}, open(os.path.join(HERE, 'results', 'comparison.json'), 'w'), indent=1)

    done = [r for r in out if 'match' in r]
    by = collections.defaultdict(lambda: [0, 0])
    for r in done: by[r['scenario']][0] += 1; by[r['scenario']][1] += r['match']
    lines = [f"Window: {meta.get('window')}  deployments: {meta.get('deployments')}",
             f"GenLayer transactions: {len(out)}  compared: {len(done)}  exact match: {sum(r['match'] for r in done)}  skipped: {len(out) - len(done)}",
             f"Simulator invariants: {sum(r['invariants'] == 'pass' for r in done)}/{len(done)} pass", '',
             'Scenario                 compared  exact match']
    for k, (n, m) in sorted(by.items()): lines.append(f"  {k:<22} {n:>8}  {m:>11}")
    lines.append(''); lines.append('Distinct fee settings (leaderTimeout, validatorsTimeout): ' + ', '.join(f'{a}/{b} x{c}' for (a, b), c in collections.Counter((r['leaderTimeout'], r['validatorsTimeout']) for r in done).most_common()))
    lines.append('')
    for r in out:
        if 'skip' in r: lines.append(f"SKIP  {r['txId'][:14]}  {r['skip']}"); continue
        lines.append(f"{'MATCH' if r['match'] else 'DIFF '} {r['txId'][:14]} {r['net']:<9} {r['scenario']:<16} votes={r['votes_last_round']} L/V={r['leaderTimeout']}/{r['validatorsTimeout']} paid {r['chain_paid']}={r['sim_paid']} burned {r['chain_burned']}={r['sim_burned']} bond {r['chain_bond']}={r['sim_bond']} inv={r['invariants'][:20]}")
        for d in r['diffs']: lines.append('        ' + json.dumps(d))
    txt = '\n'.join(lines)
    open(os.path.join(HERE, 'results', 'comparison.txt'), 'w').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
