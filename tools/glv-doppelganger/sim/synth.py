"""Seeded synthetic chain histories for H1 and H2 (PREREG.md section 3).

make(seed, splice=None) -> (chain, meta)
  splice: None (clean), "votes" (seeds 1-10), "leader" (11-20), "event_only" (21-30).
"""
import random

from fakechain import Chain, encode_addr_array, h32

VALIDATOR = "0x5a1d000000000000000000000000000000000a11"
OPERATOR = "0x0be4000000000000000000000000000000000b22"
STRANGER = "0x5772000000000000000000000000000000000c33"   # unrelated sender (kind event_only)
ACTIVATOR = "0xac71000000000000000000000000000000000d44"
OTHERS = ["0x07e%d00000000000000000000000000000000000%d" % (i, i) for i in range(1, 6)]
OTHER_OPS = ["0x0f0%d00000000000000000000000000000000000%d" % (i, i) for i in range(1, 6)]

T_GENESIS = 1_760_000_000
HISTORY_S = 7 * 24 * 3600 + 600
AFTER_S = 1500                       # chain keeps going this long after the node stops
CHECK_DELAY_S = 5


def kind_for(seed):
    return "votes" if seed <= 10 else "leader" if seed <= 20 else "event_only"


def make(seed, splice=None):
    rng = random.Random(seed)
    total = HISTORY_S + AFTER_S
    steps = rng.choices((1, 2, 3), k=total + 10)
    ts, t = [], T_GENESIS
    for s in steps:
        ts.append(t)
        t += s
        if t > T_GENESIS + total:
            break
    ch = Chain(ts)
    t_stop = T_GENESIS + HISTORY_S
    sent, n_id = [], [0]

    def txid():
        n_id[0] += 1
        return h32("txid-%d" % seed, n_id[0])

    # history: our validator and five others vote while running
    own_times = []
    for who, op in [(VALIDATOR, OPERATOR)] + list(zip(OTHERS, OTHER_OPS)):
        t = T_GENESIS + 300 + rng.uniform(0, 60)
        while t < t_stop - 20:
            tid = txid()
            _, h1 = ch.event(t, op, "VoteCommitted", tid, [who], "0x" + "0" * 64)
            _, h2 = ch.event(t + 8, op, "VoteRevealed", tid, [who], "0x" + "0" * 320)
            if who == VALIDATOR:
                sent += [h1, h2]
                own_times += [t, t + 8]
            t += rng.uniform(30, 240)
    own_blocks = sorted({ch.block_at(x) for x in own_times})
    true_gap = max(ts[b] - ts[a] for a, b in zip(own_blocks, own_blocks[1:]))

    # after the stop: we keep being assigned, others keep voting, we do not vote
    assigns = []
    t = t_stop + rng.uniform(30, 240)
    k = 0
    while t < t_stop + AFTER_S - 30:
        tid = txid()
        k += 1
        if k % 4 == 0:
            ch.event(t - 2, ACTIVATOR, "TransactionActivated", tid, [VALIDATOR])
            ch.event(t + 60, ACTIVATOR, "TransactionLeaderRotated", tid, [OTHERS[0]])
        committee = [VALIDATOR, OTHERS[1], OTHERS[2]]
        ch.event(t, OTHER_OPS[0], "TransactionReceiptProposed", tid, (), encode_addr_array(committee))
        for who, op in zip(OTHERS[1:3], OTHER_OPS[1:3]):
            ch.event(t + 4, op, "VoteCommitted", tid, [who], "0x" + "0" * 64)
            ch.event(t + 12, op, "VoteRevealed", tid, [who], "0x" + "0" * 320)
        assigns.append((t, tid))
        t += rng.uniform(30, 240)

    meta = {"seed": seed, "t_stop": t_stop, "t_check": t_stop + CHECK_DELAY_S, "true_longest_gap_s": true_gap,
            "own_duties": len(own_blocks), "sent": sent, "splice": splice, "first_foreign_time": None}

    if splice:
        srng = random.Random(seed + 1000)
        window_guess = min(900, max(60, 2 * true_gap))
        start = meta["t_check"] + srng.uniform(0, 0.5 * window_guess)
        firsts = []
        for a_t, tid in assigns:
            if a_t < start:
                continue
            if splice == "votes":
                b, _ = ch.event(a_t + 5, OPERATOR, "VoteCommitted", tid, [VALIDATOR], "0x" + "0" * 64)
                ch.event(a_t + 15, OPERATOR, "VoteRevealed", tid, [VALIDATOR], "0x" + "0" * 320)
            elif splice == "leader":
                lt = txid()
                ch.event(a_t + 1, ACTIVATOR, "TransactionActivated", lt, [VALIDATOR])
                b, _ = ch.event(a_t + 10, OPERATOR, "TransactionReceiptProposed", lt, (),
                                encode_addr_array([OTHERS[3], OTHERS[4], OTHERS[1]]))
            else:
                b, _ = ch.event(a_t + 5, STRANGER, "VoteCommitted", tid, [VALIDATOR], "0x" + "0" * 64)
            firsts.append(ts[b])
        meta["splice_start"] = start
        meta["first_foreign_time"] = min(firsts) if firsts else None
    ch.finish()
    ch.clock.t = meta["t_check"]
    return ch, meta
