"""Agent-based model of GenLayer's validator incentives (Bradbury rules).

One call to `Model.run_epoch` simulates one staking epoch: organic transactions
(committee draw, leader proposal, votes, rotation, appeal, re-vote), optional
canary and positive-control rounds, idleness strikes and bans, canary flags,
fee / bond / bribe flows, LLM-call costs and the inflation reward.

Every parameter has a source or is flagged as an assumption in `Params`.
Units: stake, slashes, bonds, bribes and inflation are testnet GEN (no market
price). The LLM cost `c` is GEN per call, a free parameter.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import numpy as np

HONEST, LAZY, RANDOM, FLAKY, BRIBE, CARTEL = range(6)
NAMES = ["honest", "lazy", "random", "flaky", "bribe-taker", "cartel"]


@dataclass(frozen=True)
class Params:
    # --- traffic and committees (fee-split, canary-transactions, docs) ---
    tx_per_epoch: int = 605             # mean of Bradbury full epochs 2-9 (fee-split stats)
    committee: int = 5                  # docs; 4,944 of 4,975 complete rounds (speed-vs-dissent)
    appeal_committee: int = 7           # docs: N + 2, fresh (appeal-economics: 0 overlaps in 4,931 seats)
    revote_committee: int = 11          # docs: recomputation round after an overturn
    max_rounds: int = 3                 # ASSUMPTION: funded leader rotations per transaction
    # --- honest vote model: three-class fit of Bradbury split counts (validator-accuracy) ---
    class_probs: tuple = (0.985166, 0.012418, 0.002416)   # acceptable, split, rejected
    class_p_dis: tuple = (0.00109894, 0.395717, 1.0)      # honest P(disagree) per class
    class_wrong: tuple = (False, True, True)              # ASSUMPTION: split and rejected rounds carry a wrong result
    # --- fees (fee-split): per-seat validator fee in GEN; leader gets one extra ---
    fee: float = 1e-9                   # Bradbury time-unit fees ~1e-9 GEN per seat
    # --- inflation (stake-economics, validator-earnings) ---
    inflation_pool: float = 883_369.0   # validator pool at epoch 10
    flat_share: float = 1.0 / 6.0       # 15/90 equal per validator (16.5-16.9% measured)
    # --- idleness (three-strikes, stake-economics) ---
    strike_slash: float = 0.008         # 0.8% of self-stake per strike
    strikes_for_ban: int = 3            # ban on the third strike in an epoch
    flaky_miss: float = 0.05            # ASSUMPTION: per-duty miss rate of the flaky strategy
    # --- appeals (appeal-economics) ---
    bond: float = 500.0                 # ASSUMPTION: GEN per appeal (docs CLI example 500gen; event units unreconciled)
    appeal_profit_mult: float = 1.5     # successful appellant gets 2.5x bond back (exact in 365/365)
    appeal_p_dissent: float = 0.25      # ASSUMPTION: P(appeal | accepted round with >=1 disagree vote)
    appeal_p_quiet: float = 0.003       # ASSUMPTION: P(appeal | accepted unanimous); with 0.25 gives ~33 per 4,988 tx
    griefer_rate: float = 0.0           # indiscriminate appeals by an external griefer, per accepted tx
    # --- counterfactual levers (default off = today's documented/observed rules) ---
    dissent_reward: float = 0.0         # GEN to each first-round dissenter when an appeal overturns
    overturn_slash: float = 0.0         # share of self-stake slashed from first-round agreers on an overturn
    pay_minority: bool = False          # pay every revealing seat the fee, minority included
    bond_to_all: bool = False           # split a failed bond among every revealing appeal seat, not only agreers
    # --- canaries (canary-transactions specification defaults) ---
    canaries: int = 0                   # negative controls per epoch (leader result wrong on purpose)
    positive_controls: int = -1         # -1 = same number as canaries (50% share)
    canary_window: int = 3
    canary_k: int = 3
    canary_rate: float = 0.5
    canary_slash: float = 0.008         # one idleness-sized slash of self-stake per flag
    canary_ban: bool = True             # ban current and next epoch on a flag
    honest_canary_miss: float = 0.05    # ASSUMPTION: unmeasured; spec ceiling
    honest_false_dissent: float = 0.01  # ASSUMPTION: unmeasured
    # --- sensitivity switches (review, Dec 3) ---
    copier_timeouts: bool = False       # if True, lazy and random validators also time out at their own
                                        # measured rate (node downtime does not depend on skipping the LLM)
    # --- adversaries ---
    cartel_target_share: float = 0.10   # ASSUMPTION: share of organic tx the cartel wants to corrupt
    cartel_p_dis: float = 0.395717      # honest P(disagree) with a cartel/bribed result (= split class)
    bribe_target_share: float = 0.10
    bribe: float = 0.0                  # GEN per bribed vote (and per bribed leader proposal)
    # --- costs ---
    llm_cost: float = 0.0               # GEN per LLM call (free parameter)

    @property
    def n_positive(self) -> int:
        return self.canaries if self.positive_controls < 0 else self.positive_controls


def gumbel_committees(rng, weight, eligible, n_rows, size):
    """Draw `n_rows` committees of `size` distinct validators, weight-proportional
    without replacement (exponential-key method). `eligible` is a bool mask or
    an (n_rows, N) mask."""
    keys = rng.exponential(size=(n_rows, weight.size)) / weight
    keys = np.where(eligible, keys, np.inf)
    idx = np.argpartition(keys, size - 1, axis=1)[:, :size]
    rows = np.arange(n_rows)[:, None]
    order = np.argsort(keys[rows, idx], axis=1)
    return idx[rows, order]  # sorted by key: column 0 is the first draw


class Model:
    """Population of validators with fixed stakes and mutable strategies."""

    def __init__(self, stake, strategy, timeout, params: Params, rng):
        self.stake = np.asarray(stake, float)
        self.w = np.sqrt(self.stake)
        self.N = self.stake.size
        self.strategy = np.asarray(strategy, int).copy()
        self.timeout = np.asarray(timeout, float)
        self.p = params
        self.rng = rng
        self.ban_left = np.zeros(self.N, int)        # epochs of exclusion remaining (incl. current)
        self.lose_inflation = np.zeros(self.N, int)  # epochs of lost inflation remaining
        W = params.canary_window
        self.win = np.zeros((W, self.N, 4))          # scored, misses, pos_scored, false_dissent
        self.epoch = 0

    # ------------------------------------------------------------------
    def _honest_votes(self, members, p_dis):
        """Honest votes for a (R, k) member matrix: 1 agree, 0 disagree, -1 timeout."""
        rng = self.rng
        to = rng.random(members.shape) < self.timeout[members]
        dis = rng.random(members.shape) < p_dis
        v = np.where(dis, 0, 1)
        return np.where(to, -1, v)

    def _votes(self, members, p_dis, leader_col, bribed, cartel_wrong, appeal=False):
        """Votes of every seat. members (R,k); p_dis (R,1); bribed/cartel_wrong (R,) bool.
        Returns votes, calls, missed (strike) masks."""
        rng, p = self.rng, self.p
        s = self.strategy[members]
        votes = self._honest_votes(members, p_dis)
        timed_out = votes == -1
        calls = np.ones(members.shape, bool)
        lazy = s == LAZY
        votes = np.where(lazy, 1, votes)
        calls &= ~lazy
        rnd = s == RANDOM
        votes = np.where(rnd, (rng.random(members.shape) < 0.5).astype(int), votes)
        calls &= ~rnd
        if p.copier_timeouts:
            votes = np.where((lazy | rnd) & timed_out, -1, votes)
        fl = s == FLAKY
        miss = fl & (rng.random(members.shape) < p.flaky_miss)
        votes = np.where(miss, -1, votes)
        calls &= ~miss
        cw = (s == CARTEL) & cartel_wrong[:, None]
        votes = np.where(cw, 1, votes)
        calls &= ~cw
        bt = (s == BRIBE) & bribed[:, None]
        votes = np.where(bt, 1, votes)
        calls &= ~bt
        if leader_col is not None:
            # a lazy or random validator still has to execute when it is the leader
            lc = np.zeros(members.shape, bool)
            lc[:, leader_col] = True
            calls |= lc & (lazy | rnd)
        return votes, calls, miss

    # ------------------------------------------------------------------
    def run_epoch(self):
        p, rng, N = self.p, self.rng, self.N
        led = {k: np.zeros(N) for k in ("fee", "bond", "bribe", "reward", "calls", "slash",
                                         "seats", "strikes")}
        stats = dict(tx=0, wrong_final=0, wrong_proposed=0, accepted_wrong_first=0, failed=0,
                     appeals=0, overturns=0, grief_appeals=0, grief_overturns=0,
                     informed_appeals=0, informed_overturns=0, appeal_seats=0,
                     cartel_target=0, cartel_led=0, cartel_captured=0,
                     bribe_target=0, bribe_led=0, bribe_captured=0,
                     rounds=0, unanimous=0, complete=0, split_counts=np.zeros(6, int),
                     canary_seats=0, flags=0, flags_by_strategy=np.zeros(6, int),
                     bans_by_strategy=np.zeros(6, int), appellant_net=0.0, grief_net=0.0,
                     informed_net=0.0, appeals_on_wrong=0, overturns_on_wrong=0)
        eligible = self.ban_left == 0
        T = p.tx_per_epoch
        stats["tx"] = T
        is_cartel_tx = rng.random(T) < p.cartel_target_share if (self.strategy == CARTEL).any() else np.zeros(T, bool)
        is_bribe_tx = (rng.random(T) < p.bribe_target_share) if (p.bribe > 0 and (self.strategy == BRIBE).any()) else np.zeros(T, bool)
        stats["cartel_target"] = int(is_cartel_tx.sum())
        stats["bribe_target"] = int(is_bribe_tx.sum())
        pending = np.arange(T)
        final_wrong = np.zeros(T, bool)
        accepted = np.zeros(T, bool)
        p_cls = np.array(p.class_probs)
        p_dis_cls = np.array(p.class_p_dis)
        wrong_cls = np.array(p.class_wrong)
        k = p.committee
        maj = k // 2 + 1
        fee = p.fee
        # remember the final accepted round per tx for appeals
        fin_members = np.zeros((T, k), int)
        fin_votes = np.zeros((T, k), int)
        fin_pdis = np.zeros(T)
        fin_wrong = np.zeros(T, bool)
        fin_cartel = np.zeros(T, bool)
        fin_bribed = np.zeros(T, bool)
        fin_leader = np.zeros(T, int)
        first_round = True
        led_any_c = np.zeros(T, bool)
        led_any_b = np.zeros(T, bool)
        for r in range(p.max_rounds):
            R = pending.size
            if R == 0:
                break
            mem = gumbel_committees(rng, self.w, eligible, R, k)
            # leader: a uniformly random seat of the committee (full-history: leader uniform)
            perm = rng.integers(k, size=R)
            leader = mem[np.arange(R), perm]
            mem[np.arange(R), perm] = mem[:, 0]
            mem[:, 0] = leader
            ls = self.strategy[leader]
            cartel_wrong = is_cartel_tx[pending] & (ls == CARTEL)
            bribed = is_bribe_tx[pending] & (ls == BRIBE)
            led_any_c[pending[cartel_wrong]] = True
            led_any_b[pending[bribed]] = True
            cls = rng.choice(3, size=R, p=p_cls)
            pdis = p_dis_cls[cls]
            wrong = wrong_cls[cls]
            corrupt = cartel_wrong | bribed
            pdis = np.where(corrupt, p.cartel_p_dis, pdis)
            wrong = wrong | corrupt
            votes, calls, miss = self._votes(mem, pdis[:, None], 0, bribed, cartel_wrong)
            # leader missing its duty (flaky) = round fails
            lmiss = miss[:, 0]
            agree = (votes == 1).sum(1)
            dis = (votes == 0).sum(1)
            acc = (agree >= maj) & ~lmiss
            rej = (dis >= maj) & ~lmiss
            # stats on organic, complete first rounds (for calibration checks)
            organic = ~corrupt
            comp = organic & ((votes >= 0).all(1))
            stats["rounds"] += R
            if first_round:
                stats["complete"] += int(comp.sum())
                stats["split_counts"] += np.bincount(dis[comp], minlength=6)[:6]
                stats["unanimous"] += int((comp & (dis == 0)).sum())
                stats["wrong_proposed"] += int((wrong & organic).sum())
                stats["accepted_wrong_first"] += int((wrong & organic & acc).sum())
            # ledger: seats, calls, strikes, fees, bribes
            np.add.at(led["seats"], mem.ravel(), 1)
            np.add.at(led["calls"], mem[calls], 1)
            np.add.at(led["strikes"], mem[miss], 1)
            if p.pay_minority:
                paid = votes >= 0
            else:
                paid = np.where(acc[:, None], votes == 1, np.where(rej[:, None], votes == 0, False))
            np.add.at(led["fee"], mem[paid], fee)
            np.add.at(led["fee"], leader[acc], fee)  # leader fee
            bseat = (self.strategy[mem] == BRIBE) & bribed[:, None]
            np.add.at(led["bribe"], mem[bseat], p.bribe)
            # finalize accepted
            tx_acc = pending[acc]
            accepted[tx_acc] = True
            fin_members[tx_acc] = mem[acc]
            fin_votes[tx_acc] = votes[acc]
            fin_pdis[tx_acc] = pdis[acc]
            fin_wrong[tx_acc] = wrong[acc]
            fin_cartel[tx_acc] = cartel_wrong[acc]
            fin_bribed[tx_acc] = bribed[acc]
            fin_leader[tx_acc] = leader[acc]
            pending = pending[~acc]
            first_round = False
        stats["failed"] = int(pending.size)
        stats["cartel_led"] = int(led_any_c.sum())
        stats["bribe_led"] = int(led_any_b.sum())
        final_wrong[:] = fin_wrong & accepted
        final_c = fin_cartel & accepted   # final result was proposed by a cartel leader
        final_b = fin_bribed & accepted   # final result was proposed by a bribed leader

        # ---------------- appeals ----------------
        acc_idx = np.flatnonzero(accepted)
        ndis = (fin_votes[acc_idx] == 0).sum(1)
        p_app = np.where(ndis > 0, p.appeal_p_dissent, p.appeal_p_quiet)
        informed = rng.random(acc_idx.size) < p_app
        grief = (rng.random(acc_idx.size) < p.griefer_rate) & ~informed
        app = acc_idx[informed | grief]
        is_grief = grief[informed | grief]
        A = app.size
        stats["appeals"] = int(A)
        if A:
            used = np.zeros((A, N), bool)
            used[np.arange(A)[:, None], fin_members[app]] = True
            elig = eligible[None, :] & ~used
            ka = p.appeal_committee
            amem = gumbel_committees(rng, self.w, elig, A, ka)
            av, acalls, amiss = self._votes(amem, fin_pdis[app][:, None], None,
                                            fin_bribed[app], fin_cartel[app])
            np.add.at(led["seats"], amem.ravel(), 1)
            np.add.at(led["calls"], amem[acalls], 1)
            np.add.at(led["strikes"], amem[amiss], 1)
            bseat = (self.strategy[amem] == BRIBE) & fin_bribed[app][:, None]
            np.add.at(led["bribe"], amem[bseat], p.bribe)
            stats["appeal_seats"] += amem.size
            amaj = ka // 2 + 1
            over = (av == 0).sum(1) >= amaj
            stats["overturns"] = int(over.sum())
            # appellant
            net = np.where(over, p.appeal_profit_mult * p.bond, -p.bond)
            stats["appellant_net"] = float(net.sum())
            stats["grief_appeals"] = int(is_grief.sum())
            stats["grief_overturns"] = int((over & is_grief).sum())
            stats["grief_net"] = float(net[is_grief].sum())
            stats["informed_appeals"] = int((~is_grief).sum())
            stats["informed_overturns"] = int((over & ~is_grief).sum())
            stats["informed_net"] = float(net[~is_grief].sum())
            aw = fin_wrong[app]
            stats["appeals_on_wrong"] = int(aw.sum())
            stats["overturns_on_wrong"] = int((over & aw).sum())
            # upheld: bond split among agreeing appeal seats (+ fee)
            up = ~over
            agree_seats = (av == 1) & up[:, None]
            bond_seats = ((av >= 0) & up[:, None]) if p.bond_to_all else agree_seats
            n_ag = np.maximum(bond_seats.sum(1), 1)
            share = np.where(up, p.bond / n_ag, 0.0)
            np.add.at(led["bond"], amem[bond_seats], np.repeat(share, bond_seats.sum(1)))
            np.add.at(led["fee"], amem[agree_seats], fee)
            dis_seats = (av == 0) & over[:, None]
            np.add.at(led["fee"], amem[dis_seats], fee)
            # overturned: first-round fees withdrawn, counterfactual reward/slash
            if over.any():
                o = app[over]
                fm, fv = fin_members[o], fin_votes[o]
                paidback = fv == 1
                np.add.at(led["fee"], fm[paidback], -fee)
                np.add.at(led["fee"], fin_leader[o], -fee)
                if p.dissent_reward:
                    np.add.at(led["bond"], fm[fv == 0], p.dissent_reward)
                if p.overturn_slash:
                    np.add.at(led["slash"], fm[paidback], p.overturn_slash * self.stake[fm[paidback]])
                # re-vote with 11 fresh validators; its result is final
                Ro = o.size
                used2 = used[over].copy()
                used2[np.arange(Ro)[:, None], amem[over]] = True
                kr = p.revote_committee
                elig2 = eligible[None, :] & ~used2
                # if too few fresh validators remain, allow reuse
                short = elig2.sum(1) < kr
                elig2[short] = eligible[None, :]
                rmem = gumbel_committees(rng, self.w, elig2, Ro, kr)
                rl = rmem[:, 0]
                cls = rng.choice(3, size=Ro, p=p_cls)
                rpd = p_dis_cls[cls]
                rwrong = wrong_cls[cls]
                rcw = is_cartel_tx[o] & (self.strategy[rl] == CARTEL)
                rbr = is_bribe_tx[o] & (self.strategy[rl] == BRIBE)
                rpd = np.where(rcw | rbr, p.cartel_p_dis, rpd)
                rwrong = rwrong | rcw | rbr
                rv, rcalls, rmiss = self._votes(rmem, rpd[:, None], 0, rbr, rcw)
                np.add.at(led["seats"], rmem.ravel(), 1)
                np.add.at(led["calls"], rmem[rcalls], 1)
                np.add.at(led["strikes"], rmem[rmiss], 1)
                racc = (rv == 1).sum(1) >= kr // 2 + 1
                rpaid = np.where(racc[:, None], rv == 1, rv == 0)
                np.add.at(led["fee"], rmem[rpaid], fee)
                final_wrong[o] = rwrong & racc
                final_c[o] = rcw & racc
                final_b[o] = rbr & racc
                led_any_c[o[rcw]] = True
                led_any_b[o[rbr]] = True
        stats["wrong_final"] = int((final_wrong & ~is_cartel_tx & ~is_bribe_tx).sum())
        stats["organic_tx"] = int((~is_cartel_tx & ~is_bribe_tx).sum())
        stats["cartel_led"] = int(led_any_c.sum())
        stats["bribe_led"] = int(led_any_b.sum())
        stats["cartel_captured"] = int((final_wrong & final_c).sum())
        stats["bribe_captured"] = int((final_wrong & final_b).sum())

        # ---------------- canaries and positive controls ----------------
        W = p.canary_window
        self.win = np.roll(self.win, 1, axis=0)
        self.win[0] = 0.0
        for kind, n in (("neg", p.canaries), ("pos", p.n_positive)):
            if n <= 0:
                continue
            mem = gumbel_committees(rng, self.w, eligible, n, k)
            perm = rng.integers(k, size=n)
            leader = mem[np.arange(n), perm]
            mem[np.arange(n), perm] = mem[:, 0]
            mem[:, 0] = leader
            sc = mem[:, 1:]
            s = self.strategy[sc]
            # honest behaviour on a control: miss / false-dissent at the assumed honest rates
            if kind == "neg":
                pd = 1.0 - p.honest_canary_miss
            else:
                pd = p.honest_false_dissent
            v = self._honest_votes(sc, pd)
            to_c = v == -1
            v = np.where(s == LAZY, 1, v)
            v = np.where(s == RANDOM, (rng.random(sc.shape) < 0.5).astype(int), v)
            if p.copier_timeouts:
                v = np.where(np.isin(s, [LAZY, RANDOM]) & to_c, -1, v)
            miss = (s == FLAKY) & (rng.random(sc.shape) < p.flaky_miss)
            v = np.where(miss, -1, v)
            calls = np.isin(s, [HONEST, FLAKY, BRIBE, CARTEL]) & ~miss
            np.add.at(led["seats"], mem.ravel(), 1)
            np.add.at(led["calls"], sc[calls], 1)
            np.add.at(led["calls"], leader, 1)
            np.add.at(led["strikes"], sc[miss], 1)
            scored = v >= 0
            if kind == "neg":
                np.add.at(self.win[0, :, 0], sc[scored], 1)
                np.add.at(self.win[0, :, 1], sc[scored & (v == 1)], 1)
                np.add.at(led["fee"], sc[v == 0], fee)  # dissenters on a canary are paid
            else:
                np.add.at(self.win[0, :, 2], sc[scored], 1)
                np.add.at(self.win[0, :, 3], sc[scored & (v == 0)], 1)
                np.add.at(led["fee"], sc[v == 1], fee)
            stats["canary_seats"] += int(scored.sum())

        # ---------------- strikes, bans, flags ----------------
        led["slash"] += p.strike_slash * self.stake * led["strikes"]
        new_ban = (led["strikes"] >= p.strikes_for_ban) & (self.ban_left == 0)
        flag = np.zeros(N, bool)
        if p.canaries > 0 or p.n_positive > 0:
            tot = self.win.sum(0)
            sc_, ms, ps, fd = tot[:, 0], tot[:, 1], tot[:, 2], tot[:, 3]
            f1 = (ms >= p.canary_k) & (ms >= p.canary_rate * np.maximum(sc_, 1))
            f2 = (fd >= p.canary_k) & (fd >= p.canary_rate * np.maximum(ps, 1))
            flag = f1 | f2
            if flag.any():
                led["slash"][flag] += p.canary_slash * self.stake[flag]
                self.win[:, flag, :] = 0.0
                if p.canary_ban:
                    new_ban |= flag & (self.ban_left == 0)
        stats["flags"] = int(flag.sum())
        stats["flags_by_strategy"] = np.bincount(self.strategy[flag], minlength=6)
        stats["bans_by_strategy"] = np.bincount(self.strategy[new_ban], minlength=6)

        # inflation: banned now (or newly banned) lose this epoch's and next epoch's reward
        self.lose_inflation = np.where(new_ban, 2, self.lose_inflation)
        rec = self.lose_inflation == 0
        base = self.reward(np.ones(N, bool))
        led["reward"] = self.reward(rec)
        led["reward_base"] = base
        # advance ban timers: a new ban excludes the validator for the next epoch
        self.ban_left = np.maximum(self.ban_left - 1, 0)
        self.ban_left = np.where(new_ban, 1, self.ban_left)
        self.lose_inflation = np.maximum(self.lose_inflation - 1, 0)
        self.epoch += 1
        return led, stats

    def reward(self, rec):
        p = self.p
        out = np.zeros(self.N)
        if rec.sum() == 0:
            return out
        out[rec] = p.inflation_pool * p.flat_share / rec.sum()
        out[rec] += p.inflation_pool * (1 - p.flat_share) * self.w[rec] / self.w[rec].sum()
        return out

    def incentive_payoff(self, led):
        """Strategy-dependent payoff in GEN for one epoch: everything except the
        inflation a validator would have received had nobody been banned."""
        c = self.p.llm_cost
        return (led["fee"] + led["bond"] + led["bribe"] - c * led["calls"] - led["slash"]
                + (led["reward"] - led["reward_base"]))


def inclusion_probability(weight, k, rng, draws=20000):
    eligible = np.ones(weight.size, bool)
    m = gumbel_committees(rng, weight, eligible, draws, k)
    return np.bincount(m.ravel(), minlength=weight.size) / draws
