# Counterexamples as timelines

Every TLC counterexample in `data/tlc/`, in time order. `t` is the tick (one second in the sizing). Steps where only the clock moves are left out.

**A03 / P1a** (window too short for the last slot; K = 3, F = 2, L = 2, W = 4, latency up to 1, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: actor 3. Absent: actor 2.
- t = 4: the window closes; outcome: none. Admitted: none. 
- Violation: a present actor wanted to appeal, and no appeal was admitted before the window closed.

**A04 / P1a** (latency reaches the slot length; K = 3, F = 2, L = 2, W = 6, latency up to 2, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1). Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 2: the pool (actor 1)'s appeal is included outside its right (slot closed or window over): rejected, bond refunded.
- t = 6: the window closes; outcome: none. Admitted: none. 
- Violation: a present actor wanted to appeal, and no appeal was admitted before the window closed.

**A04 / P1b** (latency reaches the slot length; K = 3, F = 2, L = 2, W = 6, latency up to 2, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1), actor 2, actor 3. Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 2: the pool (actor 1)'s appeal is included outside its right (slot closed or window over): rejected, bond refunded.
- t = 2: actor 2 (slot 2) sends its appeal with the bond.
- t = 4: actor 2's appeal is included outside its right (slot closed or window over): rejected, bond refunded.
- t = 4: actor 3 (slot 3) sends its appeal with the bond.
- t = 6: actor 3's appeal is included outside its right (slot closed or window over): rejected, bond refunded.
- t = 6: the window closes; outcome: none. Admitted: none. 
- Violation: every actor wanted to appeal and not all were absent, yet no appeal was admitted.

**A04 / P2s** (latency reaches the slot length; K = 3, F = 2, L = 2, W = 6, latency up to 2, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1), actor 2. Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 2: actor 2 (slot 2) sends its appeal with the bond.
- t = 2: actor 2's appeal is included and admitted.
- t = 2: the pool (actor 1)'s appeal is included after another was admitted: rejected as a duplicate, bond refunded.
- Violation: a protocol-following submission was rejected because another appeal had already been admitted.

**A05 / P1a** (NEGATIVE CONTROL NC1: F = 0 with one absent holder; K = 3, F = 0, L = 2, W = 6, latency up to 1, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: actor 2. Absent: nobody.
- t = 6: the window closes; outcome: none. Admitted: none. 
- Violation: a present actor wanted to appeal, and no appeal was admitted before the window closed.

**A05 / P1b** (NEGATIVE CONTROL NC1: F = 0 with one absent holder; K = 3, F = 0, L = 2, W = 6, latency up to 1, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 3, slot 3: actor 2. Wants to appeal: the pool (actor 1), actor 2, actor 3. Absent: the pool (actor 1).
- t = 6: the window closes; outcome: none. Admitted: none. 
- Violation: every actor wanted to appeal and not all were absent, yet no appeal was admitted.

**A06 / P1a** (fallbacks cover the absent but not every actor; K = 3, F = 1, L = 2, W = 6, latency up to 1, rule excl)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: actor 3. Absent: the pool (actor 1).
- t = 6: the window closes; outcome: none. Admitted: none. 
- Violation: a present actor wanted to appeal, and no appeal was admitted before the window closed.

**A07 / P2s** (cumulative rule, latency reaches the stagger; K = 3, F = 2, L = 2, W = 7, latency up to 2, rule cum)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1), actor 2. Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 2: actor 2 (slot 2) sends its appeal with the bond.
- t = 2: the pool (actor 1)'s appeal is included and admitted.
- t = 2: actor 2's appeal is included after another was admitted: rejected as a duplicate, bond refunded.
- Violation: a protocol-following submission was rejected because another appeal had already been admitted.

**A09 / P2s** (NEGATIVE CONTROL NC-race: today's open first-valid-wins rule; K = 3, F = 2, L = 2, W = 6, latency up to 1, rule open)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1), actor 2. Absent: actor 3.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 0: actor 2 (slot 2) sends its appeal with the bond.
- t = 0: the pool (actor 1)'s appeal is included and admitted.
- t = 0: actor 2's appeal is included after another was admitted: rejected as a duplicate, bond refunded.
- Violation: a protocol-following submission was rejected because another appeal had already been admitted.

**A10 / P2** (NEGATIVE CONTROL NC-guard: open rule without the admit-once guard; K = 3, F = 2, L = 2, W = 6, latency up to 1, rule open, no admit-once guard)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1), actor 2. Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 0: actor 2 (slot 2) sends its appeal with the bond.
- t = 0: the pool (actor 1)'s appeal is included and admitted.
- t = 0: actor 2's appeal is included and admitted.
- Violation: two appeals were admitted for the same decision.

**A11 / P4b** (NEGATIVE CONTROL NC3: pooled payout with no rounding-remainder rule; K = 3, F = 2, L = 2, W = 6, latency up to 1, rule excl, payout without remainder rule)

- Lottery: slot 1: the pool (actor 1), slot 2: actor 2, slot 3: actor 3. Wants to appeal: the pool (actor 1). Absent: nobody.
- t = 0: the pool (actor 1) (slot 1) sends its appeal with the bond.
- t = 0: the pool (actor 1)'s appeal is included and admitted.
- t = 6: the window closes; outcome: win. Admitted: the pool (actor 1). Bond locks left: [1, 0, 0].
- Violation: funds were left stranded in a bond lock after settlement.

**B03 / P3** (NEGATIVE CONTROL NC2: the last revealer's value is not committed; 2 revealers, values mod 12, 3 honest eligible ids, up to 0 sybil ids, design free)

- Committed values: [0, 0]; adversarial revealer(s): [2].
- Registration closes with 0 sybil id(s); reveals begin.
- Revealer 1 reveals 0.
- Revealer 2 withholds (counts as 0, and is struck).
- Draw: seed = 0, eligible ids 1..3, slot 1 goes to id 1.
- What the adversary controls under this design: added value in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], sybil count in [0]. Reachable slot-1 holders: [1, 2, 3] -- 3 > 2^1.
- Violation: the adversary could choose among more slot-1 holders than its reveal/withhold choices allow.

**B03 / P3r** (NEGATIVE CONTROL NC2: the last revealer's value is not committed; 2 revealers, values mod 12, 3 honest eligible ids, up to 0 sybil ids, design free)

- Committed values: [0, 0]; adversarial revealer(s): [1].
- Registration closes with 0 sybil id(s); reveals begin.
- Revealer 2 reveals 0.
- Revealer 1 reveals 1 (not its committed value 0).
- Draw: seed = 1, eligible ids 1..3, slot 1 goes to id 2.
- The commit design allows only: added value in [0], sybil count 0, so slot 1 in [1]; id 2 is outside it.
- Violation: the slot-1 holder that was drawn lies outside the commit design's influence set.

**B04 / P3** (NEGATIVE CONTROL NC4: registration open during reveals (selection manipulation); 2 revealers, values mod 12, 3 honest eligible ids, up to 2 sybil ids, design late)

- Committed values: [0, 4]; adversarial revealer(s): [1].
- Registration closes with 0 sybil id(s); reveals begin.
- Revealer 1 withholds (counts as 0, and is struck).
- Revealer 2 reveals 4.
- Draw: seed = 4, eligible ids 1..3, slot 1 goes to id 2.
- What the adversary controls under this design: added value in [0], sybil count in [0, 1, 2]. Reachable slot-1 holders: [1, 2, 5] -- 3 > 2^1.
- Violation: the adversary could choose among more slot-1 holders than its reveal/withhold choices allow.

**B04 / P3r** (NEGATIVE CONTROL NC4: registration open during reveals (selection manipulation); 2 revealers, values mod 12, 3 honest eligible ids, up to 2 sybil ids, design late)

- Committed values: [0, 3]; adversarial revealer(s): [1].
- Registration closes with 0 sybil id(s); reveals begin.
- The adversary registers sybil id 4 (phase: reveal).
- Revealer 1 reveals 0.
- Revealer 2 reveals 3.
- Draw: seed = 3, eligible ids 1..4, slot 1 goes to id 4.
- The commit design allows only: added value in [0], sybil count 0, so slot 1 in [1]; id 4 is outside it.
- Violation: the slot-1 holder that was drawn lies outside the commit design's influence set.

**B05 / P3** (MUTANT: commit design with the registration guard left out; 2 revealers, values mod 12, 3 honest eligible ids, up to 2 sybil ids, design commit, registration guard missing)

- Committed values: [0, 4]; adversarial revealer(s): [1].
- Registration closes with 0 sybil id(s); reveals begin.
- Revealer 1 reveals 0.
- Revealer 2 reveals 4.
- Draw: seed = 4, eligible ids 1..3, slot 1 goes to id 2.
- What the adversary controls under this design: added value in [0], sybil count in [0, 1, 2]. Reachable slot-1 holders: [1, 2, 5] -- 3 > 2^1.
- Violation: the adversary could choose among more slot-1 holders than its reveal/withhold choices allow.

**B05 / P3r** (MUTANT: commit design with the registration guard left out; 2 revealers, values mod 12, 3 honest eligible ids, up to 2 sybil ids, design commit, registration guard missing)

- Committed values: [0, 3]; adversarial revealer(s): [1].
- Registration closes with 0 sybil id(s); reveals begin.
- The adversary registers sybil id 4 (phase: reveal).
- Revealer 1 reveals 0.
- Revealer 2 reveals 3.
- Draw: seed = 3, eligible ids 1..4, slot 1 goes to id 4.
- The commit design allows only: added value in [0], sybil count 0, so slot 1 in [1]; id 4 is outside it.
- Violation: the slot-1 holder that was drawn lies outside the commit design's influence set.
