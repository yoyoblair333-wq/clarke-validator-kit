# Quantum exposure census of GenLayer's chain 4221: how much validator stake and which admin keys sit behind already-exposed public keys, and what a post-quantum migration would have to move

**On Bradbury, GenLayer's live testnet on chain 4221, every validator's stake is controlled by an owner address that has already signed at least one transaction, so under standard transaction rules the owner's public key can be recovered from chain data: 39 owner addresses for 49 validators and 9,376,830 GEN of self-stake, none with contract code. That is what the join procedure implies, and "exposed" here means only that the public key is readable. It is not a present-day vulnerability: no source I opened reports a machine able to derive a private key from a public one, I make no claim about when or whether one will exist, and the stake is testnet GEN with no market value. The design already has the pieces a migration would use: owner and operator are separate keys, the operator can be replaced from the owner, and all 98 validator wallets on Bradbury and Clarke are contracts. The inventory a migration would start from: one owner address, shared by the 11 "GenLayer Labs" validators, holds 4,108,361 GEN, 43.8% of Bradbury's self-stake, which is ordinary for a team running many validators on a testnet; 48 of 49 Bradbury operator addresses have sent transactions, with a median of 12,982 each; on Clarke, still in epoch 0, all 49 owner addresses are exposed but 45 of 49 operator addresses have never sent a transaction; the address that can upgrade the Bradbury and Clarke staking contracts, `0x913c8ca1…a2ee`, has sent 7,498 transactions; and all 30 deployer addresses, 17 of which still hold a role on a staking contract, have signed as well. On size: an ML-DSA-44 signature is 2,420 bytes against 65 for today's ECDSA signature, 37 times as large, or 57 times if its 1,312-byte public key has to travel with each signature, which ECDSA avoids because its key is recovered from the signature.**

This is a count of which keys have already shown their public key on chain, and of what each of those keys controls. It is an inventory for mainnet planning, written to be useful to the GenLayer team. It is not a warning about the team or about any operator, and nothing in it calls for action on a testnet.

## In plain language

Every account on the chain has two keys. The **private key** is the secret that signs. The **public key** is its counterpart, which anyone can use to check a signature. An account's **address** is a shortened fingerprint (a hash) of the public key, so an address alone does not reveal the public key. The first time the account signs a transaction, the signature lets anyone work the public key out. From then on the public key is permanently in the chain's history. That is all "exposed" means in this study.

Today this is harmless: nobody can get from a public key back to the private key. A large enough quantum computer running Shor's algorithm could. No such machine is reported in any source I opened, and this study does not guess when or whether one will be built. If one is, the keys at risk are the ones that are both exposed and still in control of something at that time. So the useful questions now are which keys are exposed, what each one controls, and whether each can be swapped for a new kind of key without disruption. Those three questions are the census.

Terms used below:

- **secp256k1, ECDSA**: the elliptic curve and the signature scheme that Ethereum-style accounts use today. An ECDSA signature here is 65 bytes.
- **Owner, operator, validator wallet**: the three addresses of a GenLayer validator. The owner controls the stake, the operator signs votes from inside the node, and the validator wallet is a contract that holds the stake.
- **Self-stake**: GEN a validator has deposited for itself, as opposed to stake delegated by others.
- **Epoch, selectable**: an epoch is the protocol's accounting period; a selectable validator is one that can be drawn onto a committee. Clarke is in its first epoch (epoch 0) and has no selectable validators yet.
- **Transaction count (nonce)**: the number of transactions an address has sent.
- **Post-quantum**: signature and key-exchange schemes designed to resist a quantum computer. **ML-DSA** and **SLH-DSA** are the two signature standards NIST published in 2024; **ML-KEM** is the key-exchange standard.
- **Logical and physical qubits, Toffoli gates**: units in which the size of a quantum computation is estimated. A logical qubit is an error-corrected qubit built from many physical ones; a Toffoli gate is a basic operation.
- **TLS**: the encryption used for HTTPS connections, such as a node's calls to a model provider.
- **Crypto-agile**: able to change signature scheme without rebuilding the system around it.

Data: [`data/validators.csv`](data/validators.csv) (49 Bradbury and 49 Clarke validators with owner, operator, stake, transaction counts and code sizes), [`data/accounts.csv`](data/accounts.csv) (352 addresses), [`data/read_meta.json`](data/read_meta.json), [`data/admin_keys.csv`](data/admin_keys.csv) (49 addresses taken from the [upgrade-keys](../upgrade-keys/) data files), [`data/stake_bradbury_by_name.csv`](data/stake_bradbury_by_name.csv) (Bradbury stake by validator name from [stake-economics](../stake-economics/), used only as a cross-check). Outputs: [`data/summary.json`](data/summary.json) and the CSV files named in section 2. Script: [`analyze.py`](analyze.py) (Python, standard library only, no network access). Snapshot: block 811,932, block time 2026-12-04 00:21 UTC (December 3 in US Pacific time).

## 1. The published method

An account on an Ethereum-style chain is known by an address, which is a hash of its public key. The public key itself becomes public the first time the account signs a transaction, because it can be recovered from the signature. Shor's algorithm, run on a large enough fault-tolerant quantum computer, would derive the private key from a public key. It does not apply to the hash that turns a public key into an address. Recovering the public key needs only a signature and the message that was signed, both of which are in every transaction. So published exposure studies ask one question: which funds sit behind a public key that is already on chain?

**Counting exposed coins.**

- **Deloitte, "Quantum computers and the Bitcoin blockchain"** (Barmes, Bosch and Haalstra; the page carries no publication date). They analysed the whole Bitcoin chain and counted coins in two kinds of address: pay-to-public-key (p2pk), where the key is in the output itself, and reused pay-to-public-key-hash (p2pkh), where the key was revealed by an earlier spend. Result as stated: about 2 million BTC in p2pk and about 2.5 million in reused p2pkh, "over 4 million BTC (about 25% of all Bitcoins)". The page does not describe how reuse was detected and gives no as-of date for the figures.
- **Deloitte, "Quantum risk to the Ethereum blockchain"** (same authors, undated). This is the method I copy. An account's counter (its nonce) records how many transactions it has sent, so the exposed set is every address whose counter is larger than 0. They report that "over 65% of all Ether" is in such addresses, more than Bitcoin's 25% because the account model encourages reusing one address. Native ether only, tokens excluded. The article says nothing about validator keys.
- **Project Eleven, "Tracking Quantum Vulnerable Bitcoin" parts 1 and 2.** Part 2 describes the Bitcoin Risq List as an open-source tool that lists every exposed Bitcoin address with its balance and the reason (key reuse, p2pk, partial spends), re-run weekly, with history at 100,000-block intervals. Neither post I opened states a total, so I quote none.

**How an exposed account could be moved.**

- **Vitalik Buterin, "How to hard-fork to save most users' funds in a quantum emergency"** (ethresear.ch, March 9, 2024). An address that has never sent a transaction shows only a hash and is treated as safe. One that has sent a transaction has revealed its key. The proposed emergency fork: roll the chain back to the first block where large-scale theft is clear, disable ordinary key-signed transactions, add a transaction type for contract wallets, and let a user prove with a STARK that they know the hash preimage their key was derived from (for example a BIP-32 seed), which switches the account to new validation code. The post claims few users would lose funds. Accounts whose keys were not derived through a hash are not covered by the mechanism, and commenters raise that theft might not be detected in time.
- **EIP-7702, "Set Code for EOAs"** (status Final). It lets a key-controlled account point to contract code by writing a 23-byte delegation indicator (`0xef0100` followed by an address). The authorization is itself a secp256k1 signature, and the EIP still lets a delegated account originate transactions, so delegation alone does not retire the original key. The EIP does not discuss quantum resistance. Two consequences for this study: a delegated account is still an exposed key, and a code size of exactly 23 bytes has to be reported separately from ordinary contracts.
- **ethereum.org, "Quantum resistance"** (page last updated October 23, 2026). It lists four exposed parts of Ethereum: account signatures (ECDSA on secp256k1; "For any account that has sent a transaction, the public key is exposed onchain"), validator BLS signatures, KZG commitments, and pairing-based proofs used by applications. The account path it describes is account abstraction through EIP-8141, so that each account can change its signature scheme without a protocol-wide switch. For validators it names a hash-based scheme (leanXMSS) as the planned replacement for BLS. It gives about 2029 as the target for core post-quantum infrastructure, with full migration extending beyond that. The page uses "harvest now, decrypt later" loosely, to include public keys collected today; this study keeps the phrase for its strict meaning, recorded encrypted traffic (section 3). The lesson for a census is that accounts and validators are separate inventories.

**The replacement algorithms.** NIST published three standards on August 13, 2024. Sizes below are from the tables in the standards themselves.

| Standard | Algorithm | Parameter set | Public key (bytes) | Signature or ciphertext (bytes) |
|---|---|---|---:|---:|
| FIPS 204, Table 2 | ML-DSA (lattice signature) | ML-DSA-44 | 1,312 | 2,420 |
| | | ML-DSA-65 | 1,952 | 3,309 |
| | | ML-DSA-87 | 2,592 | 4,627 |
| FIPS 205, Table 2 | SLH-DSA (hash-based signature) | 128s | 32 | 7,856 |
| | | 128f | 32 | 17,088 |
| | | 192s | 48 | 16,224 |
| | | 192f | 48 | 35,664 |
| | | 256s | 64 | 29,792 |
| | | 256f | 64 | 49,856 |
| FIPS 203, Table 3 | ML-KEM (key establishment) | ML-KEM-512 | 800 | 768 |
| | | ML-KEM-768 | 1,184 | 1,088 |
| | | ML-KEM-1024 | 1,568 | 1,568 |

FIPS 204 Table 1 claims security categories 2, 3 and 5 for ML-DSA-44, -65 and -87. FIPS 205 Table 2 gives categories 1, 3 and 5 for the 128, 192 and 256 sets; the SHA2 and SHAKE variants of each set have the same sizes. ML-KEM is for key establishment (the TLS side of a node), not for signing transactions. For comparison, the signature an Ethereum-style transaction carries today is 65 bytes (r, s and a recovery value), and the public key is not sent at all because it is recovered from the signature. ML-DSA and SLH-DSA verification takes the public key as an input and neither standard defines such a recovery, so the key must be sent with the signature or stored where the verifier can find it. Any size comparison has to count it (recommendation 4).

**Deadlines that organisations have set.** These are planning dates, not forecasts of a break.

- **U.S. executive order "Securing the Nation Against Advanced Cryptographic Attacks", signed June 22, 2026** (Federal Register document 2026-12909, and Cloudflare's blog of June 23, 2026). The order directs OMB to issue guidance requiring agencies to move their high value assets and high impact systems to post-quantum key establishment by December 31, 2030 and to post-quantum digital signatures by December 31, 2031. National security systems are excluded from those dates. I cite the order by title and date because the secondary sources I saw do not agree on its number. The split matters here: the earlier date is for encryption and the later one for signatures, which is the part a blockchain account depends on.
- **Cloudflare's roadmap post (April 7, 2026)** sets 2029 as its own target to be fully post-quantum, including authentication. It gives as reasons a Google result (next item) and an estimate from Oratomic that Cloudflare reports as about 10,000 qubits for P-256 on neutral-atom hardware. I did not open the Oratomic paper, so that figure is Cloudflare's report of it, and it is for a different 256-bit curve from the one GenLayer accounts use.

**What breaking a 256-bit elliptic-curve key is estimated to take.**

- **Babbush, Zalcman, Gidney, Broughton, Khattar, Neven, Bergamaschi, Drake and Boneh, "Securing Elliptic Curve Cryptocurrencies against Quantum Vulnerabilities: Resource Estimates and Mitigations"** (arXiv 2603.28846, submitted March 30, 2026), with Google Research's blog post of March 31, 2026. The abstract gives two circuits for Shor's algorithm on the 256-bit elliptic-curve discrete logarithm problem: fewer than 1,200 logical qubits with fewer than 90 million Toffoli gates, or fewer than 1,450 logical qubits with fewer than 70 million. On a superconducting architecture with a physical error rate of 10⁻³ and planar connectivity, the abstract says these run in minutes on fewer than half a million physical qubits. The blog post calls that about a 20-fold reduction in physical qubits and says the circuits were not published; a zero-knowledge proof of the claim was published instead. These are estimates under stated hardware assumptions. They are not a schedule: the paper estimates the size of a computation, not when hardware of that size will exist. I have not found, and do not claim, that such a machine exists.

The method, stated as steps: (1) list the accounts that matter, here every address named in a staking event plus the admin addresses; (2) separate contracts from key-controlled accounts by code size; (3) call a key-controlled account exposed if it has sent at least one transaction; (4) weight by what the key controls, here stake; (5) say what a migration would have to move and what it would cost in bytes.

Sources opened for this section are listed at the end.

## 2. The same measurement on GenLayer

**Set.** Three groups of addresses, 352 in all ([`data/accounts.csv`](data/accounts.csv)):

- every validator wallet returned by `getValidatorsJoined` on the Bradbury staking contract (`0xce16862e…`) and the Clarke staking contract (`0x711d1115…`), 49 on each, with the `owner()` and `operator()` of each wallet ([`data/validators.csv`](data/validators.csv));
- every address in an indexed field of any log those two staking contracts have emitted (1,412 logs of 45 event types on Bradbury, 522 logs of 31 types on Clarke, per [`data/read_meta.json`](data/read_meta.json));
- the admin addresses traced in the [upgrade-keys](../upgrade-keys/README.md) study.

For each address two things were read at block 811,932: the transaction count (`eth_getTransactionCount`) and the size of its code. Stake is `validatorView` self-stake in GEN. Owner and operator come from reading each validator wallet, not from guessing which event field holds which role.

**Terms.**

| Class | Rule | Meaning |
|---|---|---|
| Exposed | no code, transaction count above 0 | The account has signed at least one transaction on chain 4221. Its secp256k1 public key can be recovered from that signature by anyone. |
| Not exposed by a transaction | no code, transaction count 0 | No transaction signature on this chain. The key may still be exposed another way (see Limits). |
| Contract | code size above 0 | No key of its own. Whoever controls it is a separate question. |

No address in the set has exactly 23 bytes of code, the size of an EIP-7702 delegation indicator, so that case does not arise. An address with no code may be one key or a threshold or multi-party scheme off chain. Either way it has one secp256k1 public key and signs ordinary ECDSA signatures, so "exposed" applies to it in the same way. 

The rule rests on one assumption: that an account with no code can only originate a transaction carrying a secp256k1 ECDSA signature, as in the standard Ethereum transaction types. I read counts and code sizes, not the type or signature fields of individual transactions, and I did not establish which stack and version chain 4221 runs. On a chain with protocol-level account abstraction, where an account can authorise transactions with another scheme, the rule would need checking (see Limits).

The transaction count is per chain, not per network: Bradbury and Clarke share chain 4221, so a key that signed for one is exposed for both.

**Validators.** Source: [`data/exposure_by_role.csv`](data/exposure_by_role.csv), `data/summary.json`.

| | Bradbury | Clarke |
|---|---:|---:|
| Validators | 49 | 49 |
| Validator wallets that are contracts (291 bytes each) | 49 | 49 |
| Selectable | 48 | 0 (epoch 0) |
| Self-stake (GEN) | 9,376,830 | 1,389,892 |
| Delegated stake (GEN) | 0 | 0 |
| Validators at or above the 42,000 GEN minimum | 48 | 33 |
| Distinct owner addresses | 39 | 49 |
| Distinct operator addresses | 49 | 49 |
| Owner addresses with code | 0 | 0 |
| Operator addresses with code | 0 | 0 |

Every validator wallet is a contract, so the wallet itself has no key to expose. The question is which keys control it.

**Owner and operator keys.**

| | Bradbury | Clarke |
|---|---:|---:|
| Owner addresses exposed | 39 of 39 | 49 of 49 |
| Owner addresses not exposed by a transaction | 0 | 0 |
| Self-stake behind an exposed owner address | 9,376,830 GEN (100%) | 1,389,892 GEN (100%) |
| Operator addresses exposed | 48 of 49 | 4 of 49 |
| Operator addresses not exposed by a transaction | 1 | 45 |
| Self-stake of validators whose operator address is exposed | 9,376,830 GEN (100%) | 168,277 GEN (12.1%) |
| Self-stake of validators whose operator address is not exposed by a transaction | 0 GEN | 1,221,615 GEN (87.9%) |

- **Every owner is exposed, as the join procedure implies.** `validator-join` and `validator-deposit` are sent from the owner account ([FAQ](../../docs/FAQ.md)), so an owner cannot register without signing. The lowest owner transaction count on either network is 2.
- **The one Bradbury operator with no transactions belongs to the one validator with no stake.** That validator holds 0 GEN and is not selectable. Every Bradbury validator with stake has an exposed operator.
- **Clarke operators have mostly not signed yet.** Clarke is in epoch 0 and no validator is selectable. Of the four Clarke operator addresses that have sent transactions, two are also Bradbury operator addresses and one is the same address as its validator's owner. If Clarke operators send transactions once consensus starts, as Bradbury's do, this number will move to 49 of 49. That is an expectation, not a measurement.

**How often the keys have signed.** Source: [`data/tx_count_distribution.csv`](data/tx_count_distribution.csv). Counts are distinct addresses.

| Transactions sent | Bradbury owners | Bradbury operators | Clarke owners | Clarke operators |
|---|---:|---:|---:|---:|
| 0 | 0 | 1 | 0 | 45 |
| 1 to 10 | 36 | 0 | 46 | 1 |
| 11 to 100 | 1 | 0 | 2 | 0 |
| 101 to 1,000 | 1 | 1 | 0 | 0 |
| 1,001 to 10,000 | 0 | 21 | 0 | 2 |
| over 10,000 | 1 | 26 | 0 | 1 |
| Median | 7 | 12,982 | 4 | 0 |
| Largest | 13,410 | 25,177 | 13,198 | 20,275 |

- **Owner keys are cold in practice, operator keys are hot.** 36 of 39 Bradbury owner addresses have sent ten transactions or fewer. The 49 Bradbury operator addresses have sent 490,161 transactions between them. Those counts cover everything each address has sent on chain 4221, including on other deployments that share the chain, not only Bradbury votes.
- **Two owner addresses are exceptions,** one on each network, with over 13,000 transactions each. The count shows the address is used for much more than staking; it does not show what for.
- **What the operators send.** The collection step saved 12 recent transactions that emitted events on Bradbury's consensus contract ([`data/sample_transactions.csv`](data/sample_transactions.csv)). Eleven were sent by 7 distinct operator addresses from `validators.csv`: six to the consensus contract (all with selector `0xd99bf203`) and five to the sender's own validator wallet. The twelfth was sent by an address that is not an operator. So in this sample consensus messages reach the chain as ordinary transactions signed by the operator's account key. Twelve transactions support no more than that. I did not decode the selectors.

**Concentration.** Source: [`data/owner_addresses.csv`](data/owner_addresses.csv), `data/summary.json`.

| | Validators | Self-stake (GEN) | Share of network self-stake |
|---|---:|---:|---:|
| Largest owner address on Bradbury (`0xe277324e…2cdd`, the 11 "GenLayer Labs" validators; 222 transactions sent) | 11 | 4,108,361 | 43.8% |
| Any other Bradbury owner address | 1 each | 190,078 at most | 2.0% at most |
| Owner addresses used on both networks (14 addresses): on Bradbury | 14 | 2,159,194 | 23.0% |
| The same 14 addresses: on Clarke | 14 | 588,233 | 42.3% |
| Owner address equal to operator address | 0 on Bradbury, 1 on Clarke | 42,050 (Clarke) | 3.0% of Clarke |

- **One owner address holds 43.8% of Bradbury's self-stake.** That is ordinary for a team running many validators on a testnet. It is the only owner address on either network with more than one validator. The eleven validators have eleven separate operator addresses.
- **Fourteen owner addresses appear on both networks.** One key controls a validator on each. The GenLayer Labs owner address is not one of them: it appears on Bradbury only.
- **Operator addresses are almost never reused.** Two addresses operate a validator on both networks. In all, the 98 validators have 74 distinct owner addresses and 96 distinct operator addresses.

**Admin keys.** Source: [`data/admin_keys_exposure.csv`](data/admin_keys_exposure.csv), [`data/admin_keys_by_group.csv`](data/admin_keys_by_group.csv). The 49 addresses are every upgrade authority, deployer, controller-chain contract and upgrade sender named in the upgrade-keys data files.

| Address group (from upgrade-keys) | Addresses | Exposed | Contract | Not read | Transactions sent |
|---|---:|---:|---:|---:|---|
| Shared upgrade authority `0x913c8ca1…a2ee` (13 contracts, including Bradbury and Clarke staking) | 1 | 1 | 0 | 0 | 7,498 |
| Other upgrade authorities | 11 | 7 | 4 | 0 | 206 to 330 each for the 7 |
| Deployers of the 30 contracts | 30 | 30 | 0 | 0 | 3 or 4 each |
| of which hold role `0x155e7f76…` on a staking contract | 17 | 17 | 0 | 0 | 3 or 4 each |
| Sender of the two upgrade calls on the retired deployment, `0x6003244c…` | 1 | 1 | 0 | 0 | 184 |
| Other controller-chain contracts | 6 | 0 | 2 | 4 | |
| **Total** | 49 | 39 | 6 | 4 | |

- **The shared upgrade address is unchanged.** Its count is 7,498 at block 811,932, the same as at block 811,175 in the upgrade-keys study. It has no code.
- **Every admin address that has no code is exposed:** 39 of 39. None has a transaction count of 0.
- **Four contracts were not re-read.** The executor `0xf4fbb5c9…` and the three second-hop controller owners are not in `accounts.csv`. The upgrade-keys study read each as a 1,159-byte contract.

**Addresses named in staking events.** Source: [`data/address_sets.csv`](data/address_sets.csv).

| Set | Addresses | Contract | Exposed | Not exposed by a transaction |
|---|---:|---:|---:|---:|
| Named in Bradbury staking events | 66 | 53 | 13 | 0 |
| Named in Clarke staking events | 40 | 37 | 2 | 1 |
| Named in either | 105 | 90 | 14 | 1 |
| All 352 addresses read | 352 | 143 | 162 | 47 |

Staking events mostly name validator wallets, which are contracts. Owners and operators rarely appear in an indexed field, which is why the role tables above come from reading each wallet. One address is named on both networks: the shared upgrade authority. Of the 47 addresses not exposed by a transaction, 46 are the operator addresses already counted.

**Cross-check of the stake figures.** [`data/stake_cross_check.csv`](data/stake_cross_check.csv) compares Bradbury self-stake in `validators.csv` with the per-validator stake rebuilt from events in the [stake-economics](../stake-economics/) study (scan head 807,573), by validator name. 47 of the 48 names match, each within 1 GEN. The 48th has no moniker, and the 49th validator holds no stake. The totals are 9,376,822 and 9,376,830 GEN.

## 3. Where GenLayer differs

**What the design already does well.** Three choices GenLayer has already made are the ones a post-quantum migration needs, and they are worth stating before the differences.

- **Owner and operator are separate keys.** On Bradbury no validator uses one address for both roles (0 of 49), so the key that signs thousands of times is not the key that can withdraw.
- **The operator key can be replaced without touching the stake.** The kit's [operations guide](../../docs/OPERATIONS.md) describes assigning a new operator from the owner wallet "through the staking contract's operator-transfer flow". A rotation path for the busiest key exists today.
- **Validator wallets are contracts.** All 98 are (291 bytes of code each). A contract can be given new rules for who may control it, which is the hook a change of key type would use. A stake held directly by a key would have no such hook.


- **The stake is not held by the key that signs most.** A GenLayer validator has three addresses ([FAQ](../../docs/FAQ.md)): an owner that "controls the stake: join, deposit, withdraw, set identity", an operator that "signs consensus votes" and "lives inside the node", and a validator wallet, which is a contract with no key. Deloitte's Ethereum count has one key per account. Here the key that can withdraw has a median of 7 transactions on Bradbury and the key that votes has a median of 12,982. Both are exposed, but they are different problems. An exposed operator key puts signing at risk, not funds directly: the kit's [operations guide](../../docs/OPERATIONS.md) notes that "the old operator holds no stake".
- **Exposure of the owner cannot be avoided as the system works today.** Joining is a transaction from the owner, so 100% of stake on both networks is behind an exposed owner key from the moment it exists. On Ethereum, Deloitte's 65% leaves a third of ether in addresses that have only received. A validator has no such option.
- **The operator key is hot.** It sits in the node's keystore and signs without a person present: 490,161 transactions from 49 Bradbury operator addresses. Every one of those is another public copy of the same public key, which adds nothing to exposure after the first, but it shows that this key cannot be kept offline.
- **The operator can be replaced; whether the owner can is not known.** The operator path is documented (above). I did not read whether the owner of a validator wallet can be changed. If it cannot, moving a validator to a new owner key means exit and rejoin, which would cost seniority (69% of Bradbury stake is accumulated rewards, per [stake-economics](../stake-economics/README.md)). That is an open question, not a finding.
- **One owner address holds 43.8% of Bradbury's self-stake.** Published exposure counts are spread over millions of accounts. Here the largest single item in the inventory is one address with 11 validators. A team running many validators under one key on a testnet is ordinary, and convenient. For a migration plan it simply means the list is short and has an obvious first line.
- **Upgrade authority is concentrated in one address that has signed 7,498 times.** `0x913c8ca1…a2ee` can replace the code of 13 contracts, including Bradbury staking, Bradbury consensus and Clarke staking ([upgrade-keys](../upgrade-keys/README.md)). The upgrade-keys study could not tell whether that address is a single key or a threshold scheme off chain. For this study the answer does not matter: either way there is one elliptic-curve public key, and it is on chain.
- **Deployer addresses still hold a role.** On all 17 staking contracts the deploying address holds role `0x155e7f76…`, whose meaning is unknown ([upgrade-keys](../upgrade-keys/README.md)). All 17 are exposed, with 3 or 4 transactions each. What the role permits decides whether that matters.
- **A contract-controlled route exists and changes the question.** Four of the 12 upgrade authorities are contracts. A contract has no public key, but the accounts allowed to call it do. `0x6003244c…`, which sent both upgrade calls on the retired deployment, is exposed with 184 transactions.
- **One chain, several networks.** Bradbury, Clarke and the other deployments share chain 4221 and one transaction counter per address. Fourteen owner addresses and two operator addresses serve both networks, so the two inventories overlap.
- **Validators also depend on off-chain TLS.** A node calls an LLM provider and an RPC provider with API keys ([README](../../README.md)). "Harvest now, decrypt later" is a threat to the confidentiality of recorded traffic, and key establishment is the earlier of the two federal deadlines in section 1. It applies to confidentiality, not to signatures: a recorded TLS session could be decrypted later, but a signature cannot be forged back into blocks that are already final. For signatures the risk starts only if a capable machine exists, and only for keys still in control of something then. I did not measure which key exchange any provider negotiates.
- **Results are public anyway.** A validator's vote and the accepted result of an intelligent contract are published on chain, so there is little consensus content for a later decryption to reveal. What a recorded session could reveal is off-chain material: API keys, which should be rotated in any case, and prompts or provider responses that never reach the chain.
- **Testnet.** Keys, stake and admin arrangements on a testnet are not the mainnet's.

## 4. Recommendations

1. **Consider publishing an inventory of key types.** For each role (owner, operator, validator wallet, upgrade authority, deployer, and any node identity or consensus key that is not an account key): the algorithm, where the key lives, and whether it can be rotated without exiting. Finding: 74 owner addresses, 96 operator addresses and 39 admin addresses with no code all rest on secp256k1 account keys, and 74 of 74 owner addresses, 50 of 96 operator addresses and 39 of 39 admin addresses are already exposed. Whether nodes hold other keys is not visible from the chain.
2. **Document whether an owner key can be rotated.** If it can, document the call. If it cannot, a post-quantum migration of owners is an exit and rejoin, and the unbonding and seniority costs should be stated. Finding: 100% of self-stake on both networks (9,376,830 GEN on Bradbury, 1,389,892 on Clarke) is behind an exposed owner address, and the join procedure makes that unavoidable.
3. **As a general design point, prefer one owner key per validator, or at least per network, on mainnet.** The fewer validators one key controls, the smaller each step of a later key change. The observed example is the 11 GenLayer Labs validators on Bradbury, which share one owner address holding 43.8% of self-stake while already using eleven separate operator addresses. Running many testnet validators under one owner key is ordinary and I am not suggesting it be changed there. A contract owner whose signers can change would serve the same purpose as separate keys.
4. **Budget for signature and key size.** Sizes from FIPS 204 and FIPS 205; counts from [`../full-history/data/stats.json`](../full-history/data/stats.json). **Assumption:** each commit event and each reveal event stands for one signature, so a vote is two. That matches the 12 sampled transactions, in which operators send votes as ordinary signed transactions, but I did not verify it for every vote. "Bradbury" is 49,992 such events (25,000 commits plus 24,992 reveals, blocks 705,773 to 807,452). Source: [`data/signature_sizes.csv`](data/signature_sizes.csv).

   | Scheme | Public key sent or stored (bytes) | Signature (bytes) | Signature, times ECDSA | Signature plus public key (bytes) | Signature plus key, times ECDSA | Per vote, two signatures (bytes) | Bradbury, signatures only (MB) | Bradbury, key with every signature (MB) |
   |---|---:|---:|---:|---:|---:|---:|---:|---:|
   | ECDSA secp256k1, today | 0 (recovered from the signature) | 65 | 1 | 65 | 1 | 130 | 3.25 | 3.25 |
   | ML-DSA-44 | 1,312 | 2,420 | 37.2 | 3,732 | 57.4 | 4,840 | 120.98 | 186.57 |
   | ML-DSA-65 | 1,952 | 3,309 | 50.9 | 5,261 | 80.9 | 6,618 | 165.42 | 263.01 |
   | ML-DSA-87 | 2,592 | 4,627 | 71.2 | 7,219 | 111.1 | 9,254 | 231.31 | 360.89 |
   | SLH-DSA-128s | 32 | 7,856 | 120.9 | 7,888 | 121.4 | 15,712 | 392.74 | 394.34 |
   | SLH-DSA-128f | 32 | 17,088 | 262.9 | 17,120 | 263.4 | 34,176 | 854.26 | 855.86 |
   | SLH-DSA-192s | 48 | 16,224 | 249.6 | 16,272 | 250.3 | 32,448 | 811.07 | 813.47 |
   | SLH-DSA-192f | 48 | 35,664 | 548.7 | 35,712 | 549.4 | 71,328 | 1,782.91 | 1,785.31 |
   | SLH-DSA-256s | 64 | 29,792 | 458.3 | 29,856 | 459.3 | 59,584 | 1,489.36 | 1,492.56 |
   | SLH-DSA-256f | 64 | 49,856 | 767.0 | 49,920 | 768.0 | 99,712 | 2,492.40 | 2,495.60 |

   Under the same assumption Bradbury averaged about 10 vote signatures per transaction (49,992 over 4,988 transactions), which is about 0.65 kB of signatures today and about 24 kB with ML-DSA-44.

   Is "37 times" fair? It is the ratio of signature bytes alone (2,420 to 65). It understates the change if the public key has to accompany each signature (57 times), and it overstates the change in total transaction size, because a transaction also carries fields that do not grow. The public key is the part most open to design: sent with every one of the 49,992 signatures, ML-DSA-44 keys add 65.59 MB; stored once per operator, the 49 Bradbury keys take 64,288 bytes (`key_registry` in `data/summary.json`).

   What the table leaves out. It compares sizes only, not verification cost or gas pricing. SLH-DSA rests on the security of a hash function alone, the most conservative assumption on offer, and the table shows the price: 7,856 bytes at the smallest. Stateful hash-based schemes are smaller but must never sign twice from the same state, which is awkward for a hot key that a standby node may take over (general background, not from a source opened for this study). Aggregation, folding many signatures into one, is not available for ECDSA as used today and is not part of FIPS 204 or FIPS 205; the ethereum.org page describes Ethereum's plan to pair a hash-based scheme with proof-based compression. Whether any of that suits GenLayer is the team's call and I did not evaluate it. Operator transaction counts (490,161 for Bradbury's operator addresses) are chain-wide and cover more than votes, so they are not comparable with the 49,992 vote events; the table is a size comparison for votes under the stated assumption, not a design.
5. **Keep the upgrade path crypto-agile, and consider moving it early.** A contract-based controller, which four of the 12 upgrade authorities already are, lets the signing scheme behind it change without touching the proxies. Finding: 8 of the 12 upgrade authorities are addresses with no code, all 8 exposed, and one of them, with 7,498 transactions, holds the authority for 13 contracts. One operations address is normal on a testnet; this is a mainnet question.
6. **Confirm what deployer addresses can still do, and retire what is not needed.** A deployer is exposed from its first transaction, which cannot be avoided. Finding: 30 of 30 deployers are exposed with 3 or 4 transactions each, and 17 of them hold role `0x155e7f76…` on a staking contract ([upgrade-keys](../upgrade-keys/README.md)). I could not name that role, so it may be harmless; the team will know.
7. **Keep owner and operator separate, as the design intends, and prefer one owner per network where practical.** Finding: 97 of 98 validators already use different addresses for the two roles, and 14 owner addresses serve a validator on each network. Reusing an address across test networks costs nothing today; it only means the two inventories overlap.
8. **For operators today:** nothing here calls for action on a testnet. Keeping the owner key off the node and away from routine signing, as the kit already advises, is what 36 of 39 Bradbury owners already do. It limits other risks. It does not undo exposure, for which one signature is enough.

## A staged migration path (hypothesis)

This is a proposal built from what the chain shows. It is not a design, and each step depends on things only the team knows about the contracts. Steps are ordered by how little they disturb, not by urgency. Nothing here needs doing on a testnet for safety.

1. **Inventory.** List every key type by role, its algorithm, where it lives and whether it can be rotated. From this census: 74 owner addresses, 96 operator addresses and 39 admin addresses without code, all secp256k1 account keys as far as the chain shows. Keys a node holds outside its account key are not visible from the chain and belong on the same list.
2. **Owner keys: change the key at the wallet, not by exit.** All 98 validator wallets are contracts, and 100% of self-stake on both networks (9,376,830 GEN on Bradbury, 1,389,892 on Clarke) is controlled through them by an exposed owner address. If the wallet has, or can be given, a way to change its owner or the rule that authorises its owner, stake and seniority stay in place. I did not read whether it does. At 291 bytes the wallets are probably thin proxies to shared logic, which would make this one change rather than 98, but that is a guess from the size.
3. **Operator keys: scheme agility.** The rotation path exists already (the operator-transfer flow in [OPERATIONS.md](../../docs/OPERATIONS.md)). What is missing is a second kind of key to rotate to: in the 12 sampled transactions operators vote by sending ordinary account-signed transactions, so the vote's signature scheme is the chain's transaction scheme. 48 of 49 Bradbury operator addresses are exposed and they have sent 490,161 transactions. Options the team could weigh: account abstraction at the chain level, or votes checked inside the consensus contract against a registered post-quantum key.
4. **Upgrade authority.** Put the authority that can change contract code behind a contract whose signer rule can itself change. Four of the 12 upgrade authorities are already contracts. The other 8 are addresses without code, and one, with 7,498 transactions, holds the authority for 13 contracts including Bradbury and Clarke staking.
5. **Deployer roles.** Establish what role `0x155e7f76…` permits and retire it where it is not needed. 30 of 30 deployer addresses are exposed, and 17 hold that role on a staking contract.
6. **Signature-size budget.** Decide where public keys live before choosing a scheme. With ML-DSA-44 a signature is 37 times today's size and 57 times with its key attached. For Bradbury's 49,992 vote signatures that is 3.25 MB today, 120.98 MB for signatures alone and 186.57 MB with keys attached, while storing the 49 operator keys once takes 64,288 bytes.
7. **Off-chain TLS, as a separate confidentiality track.** A node's calls to model and RPC providers are the one place where "harvest now, decrypt later" applies. The U.S. order in section 1 puts key establishment (December 31, 2030) a year ahead of signatures (December 31, 2031) for that reason. This track needs no contract change and is not measured here (next section).
8. **Test on a testnet first.** Clarke is in epoch 0 and 45 of its 49 operator addresses have not yet sent a transaction, which makes it a natural place to trial a new operator-key scheme before those keys are busy. That is a suggestion to the team about where to test, not a request to any operator.

## Not yet measured

A read-only test of whether the model-provider and web endpoints that validators call accept post-quantum key exchange (hybrid X25519MLKEM768) is planned. It is not included in this study, and nothing above should be read as a statement about any provider.

## How this was reviewed

I had the study reviewed adversarially by a separate Claude session that had not written it. This is what it did and what changed.

- **Reproduction.** It ran `analyze.py` from a scratch copy; every output file matched `data/` byte for byte. With its own code, from `validators.csv`, `accounts.csv` and `admin_keys.csv`, it recomputed stake behind exposed owner addresses, distinct owners and operators, the largest owner's stake and share, owners reused across networks, operator transaction medians and totals, Clarke operator exposure, admin-key exposure and the size multiples. All matched.
- **Sources.** It opened the arXiv abstract, the Google Research post, both Cloudflare posts, the Federal Register text of the executive order, the ethereum.org page, both Deloitte pages, the ethresear.ch post and the three FIPS documents, and confirmed each quoted figure, including that ML-DSA verification takes the public key as an input. It did not re-open the EIP-7702 text or the two Project Eleven posts.
- **Corrections made.** The executive order is now cited by title and date, because one secondary source gives a different number from the Federal Register. The snapshot time is given in UTC (the block falls on December 4 UTC). The comparison of operator transaction counts with vote counts was removed as not like for like. The assumption behind "exposed" (standard ECDSA-signed transactions) and the one-signature-per-vote-event assumption are now labelled as assumptions. The public key size was added to the size table and to the lead, with the 57-times figure beside the 37.
- **Tone.** The recommendation about the shared owner address was rewritten as a general design point with the Labs validators as the observed example. A section crediting what the design already does well, a plain-language explanation and a list of terms were added. `summary.json` no longer names a validator as "largest owner" on a network where every owner has one validator.
- **Not resolved.** The reviewer could not reach the chain's RPC from its environment, so it did not check the type or signature fields of any transaction, and could not establish which stack chain 4221 runs. ZKsync's FAQ for ZKsync OS, which it opened, says native account abstraction is not supported there and EIP-7702 not yet, but whether that describes chain 4221 is not established. This is stated under Limits.
- **Added in the same pass.** The migration path and "Not yet measured" sections.

ChatGPT and Gemini reviews: pending

## Limits

- **Exposure is not a present-day vulnerability.** No public source I opened reports a machine able to run the circuits in section 1. An exposed key is as safe today as any other ECDSA key.
- **No timeline is claimed.** The dates in section 1 are planning deadlines set by a government and by companies, and one resource estimate under stated hardware assumptions. I do not predict when, or whether, a cryptographically relevant quantum computer will exist.
- **Testnet stake has no market value.** Stake shares describe structure, not money at risk. Clarke's stake is mostly the 42,000 GEN minimum, with 16 validators below it.
- **A transaction count above 0 is a sufficient sign of exposure, not a necessary one.** A key with a count of 0 on chain 4221 can still be exposed: by a signed off-chain message (the portal asks operators to sign with the owner wallet to link it, per the [FAQ](../../docs/FAQ.md)), by a transaction on another chain from the same key, or by signatures a node publishes outside transactions. The 45 Clarke operator addresses with a count of 0 are "not exposed by a transaction on this chain", nothing stronger.
- **"Recoverable" assumes standard signed transactions.** The rule that no code plus a count above 0 means a recoverable secp256k1 key holds where an account without code can only send transactions signed with ECDSA. I did not read the type or signature fields of any transaction, and I did not establish which stack and version chain 4221 runs. If the chain lets an account authorise transactions with another scheme at the protocol level, some counted addresses might not have published an ECDSA signature. Accounts with code, including any smart-contract wallets, are classed as contracts and are not counted as exposed.
- **Transaction counts are chain-wide.** An address's count includes everything it has sent on chain 4221, on any deployment. It measures how busy a key is, not how many votes it cast on one network.
- **Whether the owner of a validator wallet can be changed was not read.** I read `owner()` and `operator()` at one block. I did not look for an owner-transfer function or its history.
- **Whether consensus messages use the same key off chain is unknown.** The 12 sampled transactions show operators sending account-signed transactions to the consensus contract and to their own validator wallets. I do not know whether nodes also exchange signed messages off chain, or with which key.
- **BLS or other keys are not covered.** If a node holds a consensus, networking or identity key that is not its secp256k1 account key, this census does not see it.
- **"No code" does not mean "one key".** An address may be controlled by a threshold or multi-party scheme off chain. It is still one elliptic-curve public key, and it is exposed in the same way.
- **Owner and operator are as read at the snapshot.** An operator replaced earlier is not counted; its old key remains exposed but no longer signs for a validator.
- **The count says nothing about what else a key controls.** I weight by validator self-stake only. Token balances and roles on other contracts are not read. Delegated stake is zero on both networks, so delegator keys do not arise yet.
- **Contracts differ.** An address with code has no public key of its own. Its exposure is that of whatever accounts may call its privileged functions, which this census reaches only for the admin addresses already traced in upgrade-keys. Four controller-chain contracts were not re-read at this snapshot.
- **Code size is a snapshot.** A size of 0 means no code and no EIP-7702 delegation at block 811,932.
- **Two networks, one chain.** Only Bradbury and Clarke validators are listed. The other 15 staking contracts on chain 4221 ([chain-census](../chain-census/README.md)) are not, although the admin table covers their upgrade authorities and deployers.
- **The sample of 12 transactions is a sample.** It was chosen as recent transactions that emitted consensus events, on Bradbury only, and its selectors are not decoded.
- **Names are self-declared.** Treating the 11 "GenLayer Labs" validators as one group rests here on their shared owner address, not on the name.
- **The signature-size table is arithmetic.** It assumes one signature per commit event and per reveal event, which I did not verify for every vote, and that size is the only cost. It ignores verification time, gas pricing, aggregation, hybrid schemes and any scheme outside FIPS 204 and FIPS 205 (the ethereum.org page names a hash-based scheme, leanXMSS, that is in neither). The vote counts are from an earlier scan (head 807,454).
- **Secondary reporting.** The executive order is cited by title and date; its deadlines were read in the Federal Register text and in Cloudflare's post. The Oratomic estimate is as Cloudflare reports it. The two Deloitte pages carry no publication date and give no data cut-off.
- **Sources not opened are not cited.** Project Eleven's tracker totals and other exposure dashboards are left out because I could not open a page that states them.

## Sources opened for section 1

| Source | URL | Used for |
|---|---|---|
| Deloitte, Quantum computers and the Bitcoin blockchain | https://www.deloitte.com/nl/en/services/consulting-risk/perspectives/quantum-computers-and-the-bitcoin-blockchain.html | p2pk and reused p2pkh; about 2M and 2.5M BTC; "over 4 million BTC (about 25%)" |
| Deloitte, Quantum risk to the Ethereum blockchain | https://www.deloitte.com/nl/en/services/consulting-risk/perspectives/quantum-risk-to-the-ethereum-blockchain.html | counter above 0 as the exposure rule; "over 65% of all Ether" |
| Project Eleven, Tracking Quantum Vulnerable Bitcoin, part 1 | https://www.projecteleven.com/blog/tracking-quantum-vulnerable-bitcoin---part-1 | context only; no totals stated |
| Project Eleven, Tracking Quantum Vulnerable Bitcoin, part 2 | https://www.projecteleven.com/blog/tracking-quantum-vulnerable-bitcoin---part-2 | what the Risq List tracks and how often |
| V. Buterin, How to hard-fork to save most users' funds in a quantum emergency | https://ethresear.ch/t/how-to-hard-fork-to-save-most-users-funds-in-a-quantum-emergency/18901 | exposure on first transaction; the recovery fork |
| EIP-7702, Set Code for EOAs | https://eips.ethereum.org/EIPS/eip-7702 | 23-byte delegation indicator; secp256k1 authorization |
| ethereum.org, Quantum resistance | https://ethereum.org/en/roadmap/security/quantum-resistance/ | four exposed components; EIP-8141; leanXMSS; about 2029 |
| NIST FIPS 203 | https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.203.pdf | ML-KEM sizes, Table 3 |
| NIST FIPS 204 | https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf (landing page https://csrc.nist.gov/pubs/fips/204/final) | ML-DSA sizes, Table 2; categories, Table 1; date |
| NIST FIPS 205 | https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf | SLH-DSA sizes and categories, Table 2 |
| Federal Register, "Securing the Nation Against Advanced Cryptographic Attacks" (document 2026-12909) | https://www.federalregister.gov/documents/2026/06/25/2026-12909/securing-the-nation-against-advanced-cryptographic-attacks | signed June 22, 2026; December 31, 2030 and December 31, 2031; systems covered; national security systems excluded |
| Cloudflare, on the same executive order | https://blog.cloudflare.com/post-quantum-eo-2026 | June 23, 2026; the same two dates |
| ZKsync documentation, ZKsync OS FAQ (opened in review) | https://docs.zksync.io/zksync-network/zksync-os/faqs | background for the limit on transaction types; not established to describe chain 4221 |
| Cloudflare, post-quantum roadmap | https://blog.cloudflare.com/post-quantum-roadmap | April 7, 2026; 2029 target; Oratomic figure as reported |
| Babbush et al., arXiv 2603.28846 | https://arxiv.org/abs/2603.28846 | logical qubits, Toffoli counts, physical qubits, assumptions |
| Google Research blog, March 31, 2026 | https://research.google/blog/safeguarding-cryptocurrency-by-disclosing-quantum-vulnerabilities-responsibly/ | about 20-fold reduction; circuits withheld; zero-knowledge proof |

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
