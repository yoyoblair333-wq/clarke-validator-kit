# Limitations

Each input is labelled **measured**, **paper** or **assumed** in PREREG.md §4. These are the places where that label matters most.

1. **The measured success rate comes from scripted tests.** 356 of 563 single 7-validator appeals succeeded on the retired third deployment of chain 4221. Seven wallets made all of them ([`appeal-economics`](../appeal-economics/) TL;DR item 6). Bradbury's 33 appeals overturned nothing in the vote record. The true success rate of organic appeals on wrong verdicts is unknown, so we vary it from 0.3 to 0.8. Lower rates matter most: at 0.3, missed appeals at 7W reach 9.0% with 5 appellants.
2. **Beliefs are a model, not a measurement.** Each appellant's belief that an appeal will succeed follows a Beta distribution with its mean at the success rate and its spread set by κ (assumed; varied over 2, 10 and 50). Real appellants may be over- or under-confident, and their beliefs may be correlated, for example when they all read the same evidence. Correlated beliefs would raise both the missed rate and duplicates compared with the independent case here.
3. **Capital is assumed.**
   - Part 4 says its artifacts contain "no appellant capital distribution". We use its own lognormal law, plus validator stake as a proxy.
   - Stake is locked, not liquid, and appellants need not be validators.
   - The Clarke snapshot includes 16 accounts below the 42,000 GEN minimum, which drives the CS scenario's 25% frontier.
   - What one `W` costs in GEN is unknown for every network. The testnet bonds are in time units that have not been reconciled with GEN. This is why the real-stake results are a frontier over `W`, not a single number.
4. **The heterogeneous game is our extension.** Part 4 solves identical appellants only. Our solver reduces exactly to Theorem D.2 when appellant types are identical (calibration G2), but the heterogeneous fixed point is our own model choice.
5. **A losing duplicate costs only gas.** If the protocol charged or locked a losing duplicate's bond, waste would be larger and entry lower. We did not test this on chain. Studionet refused a third appeal with `CanNotAppeal` ([`accepted-messages-appeals`](../accepted-messages-appeals/)). That limits how deep the ladder goes, not what duplicates cost.
6. **Studionet reaches only two rungs.** Studionet admits 2 kept appeals per transaction, so rungs above 13W are reachable only under mainnet-style capacity. Our high-rung results describe the documented ladder, not a deployed network.
7. **Uniform ordering.** The race arm uses Part 4's reduced form, in which the first valid submission is picked uniformly at random. Real sequencing can favour fast or well-connected senders. The all-pay arm (Proposition D.3) is a stress limit, not a gas estimate.
8. **Slots are a design candidate.** We model Corollary D.4 as Part 4 states it. Bribing slot holders, manipulating the lottery, and fitting fallback delays into a 30-second appeal window are not modelled.
9. **The welfare figures are partial.** We report corrections and the race cost that is burned. Social loss from an uncorrected verdict depends on the workload, which is the point of Part 4's Proposition B.1, so we give no single welfare number.
10. **The pre-registered direct-play check failed** (73.3% of cells inside its interval against a 99% threshold). The cause is described in the README's Deviations. Two other checks agree with the closed forms in 100% of cells, and the flagged cells are kept out of the headline.
