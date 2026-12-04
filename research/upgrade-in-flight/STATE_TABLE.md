# Version-straddling state table

Each cell: what happens to a transaction in that phase when that kind of upgrade lands. Basis: `code` = read in pinned public source, `docs` = pinned GenLayer docs, `inference` = follows from cited facts, `unknown` = not determinable from public code. Citation ids point to `data/sources/code/<id>.txt`. Generated from [`data/state_table.csv`](data/state_table.csv) by `scripts/build.py`.

## GenVM executor line (new major/minor line on the fork schedule)

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Not executed yet. The line it will get is chosen when it runs, by the fork schedule. Public GenVM selects by the timestamp the host sends; Studio sends the transaction's creation time, so a transaction created before the fork keeps the old line. Which key Bradbury nodes send is not determinable from public code. | code+unknown | G2, G4, S1, S2, D6, D3 |
| first-round | All seats resolve the line from the same transaction key, so leader and validators agree on the line if every node has the same schedule and the line installed. A node without the line refuses the contract. Divergent deterministic output would surface as disagree votes. | code+docs | G2, G7, D6 |
| accepted | Nothing runs while the transaction waits in the appeal window; the stored result does not change. | code | C1, C3 |
| appeal | Appeal validators re-validate the original leader receipt. In Studio they run with the transaction's creation time, so they get the same line as the original round. If a node keyed the schedule on 'now' instead, an appeal after the fork would run the new line, and a deterministic difference would read as disagreement with the leader. Bradbury's key: not determinable from public code. | code+unknown | S1, S5, G4, G10, D3, D5 |
| finalized | Nodes keep old executor lines installed and precompiled so that sync can replay history, which implies history is replayed with the line it originally ran under. | docs+inference | D6, D7 |

## GenVM patch release inside a line

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Public GenVM walks forward to the newest consecutive patch present in the manifest regardless of its available_after time, so the patch applies to this transaction as soon as it is installed. | code | G2, G5 |
| first-round | Same rule: every seat that has the patch installed uses it. Seats on different patches of one line can differ if the patch changed behaviour. | code | G2, G5 |
| accepted | Nothing runs; the stored result does not change. | code | C1, C3 |
| appeal | Appeal validators use the newest installed patch, not the patch the original round used. A patch that changed deterministic behaviour could make an honest original result look wrong. Whether node v0.6's fork schedule keeps this rule: not determinable (GenVM v0.6.0-rc17 is not public). | code+unknown | G2, G5, D3 |
| finalized | Replays during sync also use the newest patch. A behaviour-changing patch would make replay disagree with history; the node has a replay check (v0.5.14 skips it when the chain records no result). | code+docs | G2, G5, D7 |

## Contract runner (py-genlayer hash in the contract header)

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Pinned per contract by the exact hash in its header; a node upgrade does not change it. If the active manifest lacks that runner the contract is refused. | code | G8, G7 |
| first-round | Same pinned runner for every seat. | code | G8 |
| accepted | Nothing runs; the stored result does not change. | code | C1, C3 |
| appeal | Same pinned runner. An appeal fails to run only if an upgraded node dropped the runner from its manifest. | code | G8, G7 |
| finalized | Same pinned runner on replay. The ABI major stored with the contract must still be supported or load fails. | code | G8, G6, G13, G1 |

## Node software with the same GenVM

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Consensus duties live in the node, so a new node version handles the transaction from its next duty. v0.6 nodes resume unfinished duties after a restart. | docs | G9, D12 |
| first-round | A restart mid-round keeps committed votes and salts and does not regenerate them; a node that is down misses its slot (timeout or idleness strike). Changes to consensus logic inside the node are not determinable from public code. | docs+unknown | D12, D11, G9 |
| accepted | Nothing runs in the node; finalization depends on the window read from the consensus contract. | code | C3 |
| appeal | As in the first round: a restarting juror can miss its slot. Re-execution uses the same GenVM if only the node changed. | docs+inference | D12, D11 |
| finalized | New nodes resync history; v0.6 started a full resync into a new database. | docs | D1, D7 |

## Consensus contract proxy upgrade (implementation swap)

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | The transaction's stored fields stay in the proxy's storage and the new logic applies at the next call. No execution or logic version is stored with the transaction, so nothing records which logic handled each phase. | code+inference | C1 |
| first-round | New logic applies to the next commit, reveal or rotation call. Effect depends on the new implementation: not determinable in general. | inference+unknown | C1 |
| accepted | New finalization logic applies; the accept window is read live at finalization. | code+inference | C3, C1 |
| appeal | New logic applies to the appeal round; committee size is read when the round is created. | code+inference | C5, C1 |
| finalized | No further consensus calls; history is unchanged. | inference | C1 |

## New consensus deployment (network phase change)

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Transactions stay on the old contracts. A new-version node cannot do duties on the old deployment, so they move only while old-version validators keep running. | docs | D1, D10 |
| first-round | Same: the round can only complete if enough old-version validators still serve the old deployment. | docs | D1 |
| accepted | The result stands; it finalizes on the old contract only if someone still calls finalization there. | code+docs | C3, D1 |
| appeal | An appeal on the old deployment needs old-version validators to sit on the appeal committee. | docs+inference | D1 |
| finalized | Finalized history stays on the old deployment. Whether contract state is migrated to the new one: not determinable from public sources. | docs+unknown | D1, D10 |

## LLM provider / model / greybox config on a validator

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Node-local config, read when the validator runs; not stored with the transaction. | code | G11 |
| first-round | Each validator judges the leader's output with its current model and Lua script. | code | G10, G11 |
| accepted | Nothing runs; the stored result does not change. | code | C1, C3 |
| appeal | Appeal validators judge the original leader's recorded output with their own current models. A model change between acceptance and appeal changes who judges, the same way model diversity does; nothing pins the model. | code | S5, G10, G11 |
| finalized | Validator runs are fed the leader's recorded non-deterministic outputs; whether sync replay calls an LLM at all is not determinable from public node code. | code+unknown | G10 |

## Timing parameters (phase timeouts and the appeal window)

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | Read live from the Idleness contract; the owner can change them at any time and the change applies to transactions already waiting. | code | C4 |
| first-round | Phase timeouts are read live. | code | C4 |
| accepted | The accept window is read live at finalization: shortening it can close the appeal window of transactions already accepted; lengthening it delays them. Studio does the same with its environment value. | code | C3, C4, S3, S4 |
| appeal | Docs say the window pauses during an appeal vote and a successful appeal gets a fresh window; the window length itself is still the live value. | code+docs | D8, C3 |
| finalized | No effect. | code | C3 |

## Committee size / fees / appeal bond

| Phase | What happens | Basis | Sources |
|---|---|---|---|
| pending | From v0.6 fees are pinned at activation; before activation they are not. The initial committee size is stored with the transaction. | docs+code | D2, C1 |
| first-round | Initial committee size and rotations left are stored per transaction and per round. | code | C1, C2 |
| accepted | Nothing runs. | code | C1 |
| appeal | Appeal committee size is read from the contract-level table when the appeal round is created, so a change before the appeal applies to it. The seed is the stored one. The minimum bond is a stub returning 0 in the published version. How v0.6 prices an appeal: not determinable from public code. | code+unknown | C5, C6, C7, C8, D2 |
| finalized | No effect. | code | C1 |
