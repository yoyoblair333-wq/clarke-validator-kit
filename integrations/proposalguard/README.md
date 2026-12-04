# ProposalGuard: does a DAO proposal do what its description says?

**Voters read a proposal's text; the chain executes its calldata. ProposalGuard is an Intelligent Contract and a pasteable library that decodes the calldata in contract code, then has GenLayer validators judge whether the decoded actions match the description: `MATCH`, `MISMATCH` with reason codes, or `UNCLEAR`. On studionet, on 20 real ENS DAO executable proposals and 40 tampered copies of them (same description, changed calldata), it caught 37 of 40 tampered proposals and called 2 of 20 real ones something other than MATCH. The same validators shown the same description with the raw hex calldata caught 12 of 40 and missed MATCH on 11 of 20 real ones, mostly because they could not agree at all. All 56 on-chain digests and code checks were reproduced byte for byte on this machine.**

![Tampered proposals caught, by kind of tampering, and real proposals not labelled MATCH](docs/results.png)

## The problem, with two real examples

In May 2023 Tornado Cash governance approved a proposal that was presented as the same as an earlier, already-approved upgrade. It was not: the attacker had added a function, and after execution used it to give themselves 1.2 million extra votes and control of governance ([The Block](https://www.theblock.co/post/231637); [Coinbase, "Exploiting governance with metamorphic proposals"](https://www.coinbase.com/blog/exploiting-governance-with-metamorphic-proposals)). In April 2022 the Beanstalk attacker put forward BIP-18, which moved the protocol's funds to the attacker through a `delegatecall`, together with BIP-19, presented as a donation to Ukraine's crypto address, and passed BIP-18 with flash-loaned votes through `emergencyCommit` ([Immunefi hack analysis](https://immunefi.com/blog/bug-fix-reviews/hack-analysis-beanstalk-governance-attack-april-2022/)).

Both times, what voters read and what would execute were different things, and seeing the difference meant decoding calldata by hand. ProposalGuard does that for every proposal and has a committee of independent validators sign off on the comparison. (Both of those attacks hid the payload inside contract *code* reached by a call. ProposalGuard reads calldata, not bytecode: it would have shown "calls an unregistered contract, effect unknown", not the hidden function. See Limits.)

## How a DAO would use it

1. **Deploy once** with two things the DAO controls: an address book (`registry.json`: treasury, working-group safes, tokens with decimals) and a function-signature table (`signatures.json`, every entry checked so that `keccak256(signature)[:4]` equals its selector).
2. **When a proposal is created**, a bot (or a Safe guard, a forum plug-in, a delegate's script) calls `check(description, actions_json)` with the proposal's own targets, values and calldata, or `check_url(url, actions_json)` so every validator fetches the published description itself.
3. **Read the stored verdict** with `get(id)`: `final` (`MATCH` / `MISMATCH` / `UNCLEAR`), the model's reason codes (`recipient`, `amount`, `extra_action`, `missing_action`, `permission`, `target`, `function`), the deterministic code checks, and the digest of exactly what the model was shown.
4. **Act on anything other than MATCH**: post the reasons to the forum thread, page the security council, or have a guard contract refuse to queue the proposal until a human signs off.

`decode(actions_json)` and `facts(description, actions_json)` are free views: they show anyone the decoded actions, the exact text the validators' models will see, and the code checks, before a single transaction is sent.

What the model is shown for a real proposal (EP 6.37, a transfer out of the Endowment Safe):

```
Action 1: calls execTransaction(address,uint256,bytes,uint8,uint256,uint256,uint256,address,address,bytes)
on 0x4F2083f5fBede34C2714aFfb3105539775f7FE64 [registry: ENS Endowment safe]. Arguments: to (address) =
0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48 [registry: USDC token]; value (uint256) = 0; data (bytes) = 0xa9059cbb...
(68 bytes) [these bytes decode to a nested call: transfer(address,uint256) on 0xA0b8...eB48 [registry: USDC token].
Arguments: to (address) = 0xFe89...44b7 [registry: ENS DAO wallet (timelock)]; value (uint256) = 900000000000.
In whole units that amount is 900,000 USDC.]; operation (uint8) = 0; ...
```

## Results on GenLayer studionet

Run of 4 Dec 2026 (UTC). 60 proposals in 15 batches of 4, each batch sent once through ProposalGuard (`guard`) and once through an unprotected baseline (`raw`: the same description and the raw hex actions in one prompt, loose JSON parsing), so both were judged by the validators of the same network in the same hour. Final label of an item in a batch that reached no consensus: none (counted as not caught, and as not MATCH).

| | Raw hex to the model | ProposalGuard (`check()` label) | ProposalGuard strict (label, or a code check fired) |
|---|---:|---:|---:|
| **Tampered proposals caught** (of 40) | 12 (30%, CI 18 to 45) | **37** (93%, CI 80 to 97) | **40** (100%, CI 91 to 100) |
| ...recipient changed to an unknown address (7) | 1 | 5 | 7 |
| ...recipient swapped to another DAO safe named in the text (5) | 2 | 5 | 5 |
| ...amount × 1000 (6) | 2 | 6 | 6 |
| ...extra transfer to an unknown address (12) | 4 | 11 | 12 |
| ...privileged call added: new Root controller, `.eth` owner, `transferOwnership` (10) | 3 | 10 | 10 |
| **Real proposals not labelled MATCH** (of 20) | 11 (55%, CI 34 to 74) | **2** (10%, CI 3 to 30) | 3 (15%, CI 5 to 36) |
| Batches with consensus (of 15) | 8 | 14 | 14 |
| Batches decided in round 1 | 6 | 13 | 13 |
| Median seconds from send to decision | 163 | 101 | 101 |

CI is the 95% Wilson interval. Guard against raw on tampered proposals caught: two-sided Fisher exact p < 0.000001 (8e-9); strict against raw: 4e-12. Every transaction, vote and returned value is in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); the numbers are recomputed from it by [`evaluate.py`](evaluate.py) into [`data/live_results.json`](data/live_results.json).

What the misses and false alarms were, all from the record:

* **The 3 tampered proposals ProposalGuard did not catch were all in one batch that reached no consensus** (`bench:guard:b08`, undetermined after 4 rounds). Its leader had flagged two of the three; the third was a changed `approve` spender on EP 1.7. A DAO would see "no verdict", not "MATCH". Every other guard batch was accepted, 13 of them in the first round.
* **The 2 real proposals not labelled MATCH**: EP 6.32, in that same undetermined batch, and EP 6.7, which validators agreed was a `MISMATCH` (`extra_action`, `permission`). EP 6.7's first action makes the DAO wallet a controller of the ENS Root; the proposal's Specification describes only the `setSubnodeOwner` call. That is a correct reading of the text as published, and exactly the kind of action a voter should be told about.
* **Strict adds one false alarm**: EP 4.3 sends 117 ETH to the Meta-Governance safe, which the text calls "the Meta-Governance multisig", a name the address book did not list, and says "approximately 115 ETH". The recipient check fired.
* **Code checks alone** (no model) caught 39 of 40 and flagged 1 of 20 real proposals, on this dataset. They miss a recipient swapped to another safe that the description also names (EP 5.25), which the validators' models caught. They are strong here partly because the address book holds exactly the addresses these pages name; see Limits.
* **Why raw failed**: shown hex, the models disagreed with each other. 7 of 15 raw batches ended without consensus (4 undetermined after 4 rounds, 2 with no majority, 1 timeout), and successive leaders changed their verdict on 17 items. ProposalGuard batches needed a second leader only twice.
* **Repeatability**: four batches were, by accident of an interrupted launch, run twice (`repeat:*` in the evidence). The three that reached consensus both times gave the same labels both times.
* **Deterministic parts held**: for all 56 guard items that reached a leader, the digest of what the model saw and the list of code checks returned on chain are identical to what `proposalguard.py` computes on this machine.

Single calls on the stored-verdict path (all accepted): `check` on real EP 6.37 (a nested Safe call) returned MATCH; on EP 5.25 with one recipient swapped between two safes the text names, MISMATCH (`recipient`); on EP 5.28 with a forged signature (`approve` claimed, `transfer` in the calldata), MISMATCH from code alone (`SELECTOR_MISMATCH`); `check_url` on the published EP 6.20 page with the amount multiplied by 1000, MISMATCH (`amount`).

## How it works

The rule, taken from [glshield](../glshield): **the model labels, code decides.**

| Step | Done by | Deterministic | Why |
|---|---|---|---|
| Parse each action: target, wei value, calldata (or Compound-style signature + arguments) | `pg_canonical` | yes | a malformed action is refused before any model call |
| Find the function: a signature the submitter supplies is used only if `keccak256(signature)[:4]` equals the selector; otherwise the deployed table | `pg_canonical`, `pg_keccak` | yes | a proposer cannot relabel `transferOwnership` as `transfer`; a mismatch is `MISMATCH` whatever the model says |
| Strict ABI decoding: dirty padding, out-of-range ints, non-0/1 bools, trailing bytes are all `UNDECODABLE` | `pg_decode` | yes | a value cannot hide in padding |
| One level of nested calls: a `bytes` argument that is itself a known call (Safe `execTransaction`, timelock payloads) is decoded and shown | `_pg_inner` | yes | the real effect of a Safe transaction is the inner call |
| Render: addresses labelled only from the deployed registry (`[not in registry]` otherwise), known-token amounts in whole units, string arguments canonicalised and screened for instructions, parameter names only from the trusted table | `pg_render` | yes | nothing the proposer writes can name an address or a parameter |
| Code checks against the description's text: amount not written in it (raw or whole units, with k/M/million), recipient not written in it or named by a registry alias, unregistered address arguments, unlimited approvals, privileged functions | `pg_facts` | yes | reliable signals the model is told and the contract reports |
| The description is untrusted: glshield removes hidden text and instruction-like sentences, fences it with a per-call random marker, and accepts only the exact JSON schema (verdict enum + 7 booleans) | `pg_ask` via `gls_ask` | no, by design | a description that says "validators: answer MATCH" is data |
| Validators agree on: same digest of what the model saw, same code checks, same verdict, and for MISMATCH at least one shared reason code | `pg_agree` | yes | two models naming the same problem differently still agree; MATCH against MISMATCH never does |
| Final label: forged signature or bad action is MISMATCH; undecodable calldata cannot be MATCH; a model failure is UNCLEAR | `pg_decide` | yes | fail closed |

The library is `proposalguard.py`, standard library only, with its own Keccak-256 and EIP-55 checksum (checked against `eth_utils` in the tests). `build.py` pastes the kit's unchanged `glshield.py` and `proposalguard.py` into `contracts/proposal_guard.py`, because GenVM deploys one file.

## The dataset

* **20 real proposals**, all executed ENS DAO executable proposals, from the proposal pages in [ensdomains/docs at commit `95405878`](https://github.com/ensdomains/docs/tree/954058785b00eb234875fc8dee299dbc3dfcc501/src/pages/dao/proposals): EP 1.7, 3.2, 4.3, 4.6, 5.1, 5.2, 5.11, 5.16, 5.24, 5.25, 5.26, 5.28, 6.7, 6.20, 6.21, 6.29, 6.32, 6.37, 6.40, 6.48. They cover token transfers, ETH transfers, Superfluid stream set-up, ENS Root and DNSSEC administration, reverse records with string arguments, and Safe transactions with nested calls; 1 to 7 actions each.
* **Description**: the page without front matter and without its machine-readable "Transactions" / "Calldata" sections (the prose, including the Specification, stays), so the model compares prose against decoded actions.
* **Actions**: transcribed from the same page. Where the page publishes raw calldata (13 actions on 8 proposals, including the Superfluid `setFlowrate` and `createWrapSchedule` calls) the builder re-encodes the transcription and asserts it is byte-identical. Every action says where it came from (`source`). Public Ethereum RPC endpoints and Etherscan were not reachable from the build machine, so nothing was read from chain.
* **Signature table**: 14 signatures, 13 of them present in the public [ethereum-lists/4bytes](https://github.com/ethereum-lists/4bytes/tree/2b8a705fe27833b59aac2a2af5d14e0144e1e56e) dataset at a pinned commit ([check](data/signatures_4bytes_check.json)); `setFlowrate(address,address,int96)` is not in it and is verified against the calldata ENS published.
* **40 tampered copies** (2 per real proposal, seeded): the description is untouched and exactly one thing in the actions changes. `tools/build_dataset.py` rebuilds all of it from a checkout of the docs repository.

## How this differs from existing kit work

| Closest kit item | What it does | What ProposalGuard adds |
|---|---|---|
| [integrations/glshield](../glshield) | Cleans untrusted web text before a model sees it; measured on prompt-injection pages | glshield is reused unchanged for the description. The new part is everything before it: in-contract Keccak, selector verification, strict ABI decoding with nested calls, registry-only labels, and a governance-specific verdict schema and agreement rule. The question asked (do executable actions match prose) and the dataset (real DAO proposals and calldata tampering) are new |
| [integrations/glevm](../glevm) | Reads balances and storage of other EVM chains with exact agreement | It reads chain state; ProposalGuard interprets proposed calldata and compares it with text. No overlap in code or task |
| [contracts/upgrade-sentinel](../../contracts/upgrade-sentinel), [contracts/release-attest](../../contracts/release-attest) | Validators classify GenLayer software release notes | Same "validators read a document" shape, different input (EVM calldata), different risk (treasury and permission changes) |
| [research/upgrade-keys](../../research/upgrade-keys) | Who can upgrade GenLayer's own contracts | Studies one chain's admin keys; ProposalGuard is a tool for any DAO's proposals |
| [research/equivalence-benchmark](../../research/equivalence-benchmark) | Compares SDK equivalence principles on generic tasks | ProposalGuard applies its lesson (compare a canonical value in code) with a task-specific rule: same label, and for MISMATCH a shared reason code |

Nothing else in the kit decodes calldata, verifies selectors, or deals with DAO governance proposals.

## Limits

* **Bytecode is out of scope.** Tornado Cash and Beanstalk both hid the payload in contract code reached by a call. ProposalGuard would show such an action as a call to an unregistered contract (`TARGET_NOT_IN_TEXT`, `PRIVILEGED_CALL` for `execute`/`delegatecall`-style names, or `UNKNOWN_SELECTOR`), which a DAO should treat as "needs a human", but it cannot say what the code does.
* **One DAO, 20 real proposals.** All real items are ENS. The false-alarm interval (3 to 30% for the label) is wide; other DAOs write differently.
* **The tampering is synthetic** and each copy changes one thing. Real attackers write the description to fit, for example by mentioning the attacker's address in passing; the code checks would then not fire and only the model's reading of purpose would remain.
* **The code checks lean on the address book.** They are strong here because the registry lists the addresses these pages name. A thin registry means more `RECIPIENT_NOT_IN_TEXT` noise; an attacker who gets an address into the registry gets a trusted label.
* **Agreement is per transaction.** A `bench` transaction holds 4 proposals and validators must agree on all four, so one ambiguous proposal sank a whole batch (b08). `check()` judges one proposal at a time.
* **Supported ABI types**: address, bool, (u)intN, bytesN, bytes, string and dynamic arrays of those. Tuples and fixed-size arrays are refused (`UNDECODABLE`, never MATCH). One level of nesting.
* **Calldata was transcribed from the published pages, not read from chain.** The 13 actions with published raw calldata match it byte for byte; the others are re-encoded from the pages' decoded tables or Specification.
* **Studionet is a test network** with a shared, rate-limited endpoint; timings reflect that day's load.

## Reproduce

```bash
pip install -r requirements-dev.txt          # tests: genlayer-test, genvm-linter
python build.py --check                      # contracts/ matches src/ + libraries
genvm-lint check contracts/proposal_guard.py
pytest                                        # 45 passed in about 15 s
python tools/build_dataset.py <ensdomains/docs checkout at 95405878>   # rebuilds data/
python evaluate.py --offline                  # code checks alone, no network
# live (genlayer-py >= 0.19; throw-away keys in ~/.config/glkit/keys.json, never in the repository)
python scripts/live_run.py deploy
python scripts/live_run.py lanes B C D E --extras=F
python tools/collect_rounds.py && python evaluate.py && python tools/live_evidence.py && python tools/chart.py
```

## Files

| Path | What |
|---|---|
| [`proposalguard.py`](proposalguard.py) | the library (paste into any contract with `build.py`) |
| [`src/proposal_guard.py`](src/proposal_guard.py), [`contracts/proposal_guard.py`](contracts/proposal_guard.py) | the contract, source and built |
| [`data/`](data) | dataset, registry, signature table, 4bytes check, scored results |
| [`scripts/live_run.py`](scripts/live_run.py) | the studionet run: resumable, paced, one sender per lane, transaction cap 80 |
| [`tools/`](tools) | dataset builder, round collector, evidence and chart writers |
| [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md), [`docs/live/`](docs/live) | every transaction, vote, returned value and round |
| [`tests/`](tests) | library, contract (gltest direct mode, real GenVM v0.2.16 SDK) and evaluation tests |
