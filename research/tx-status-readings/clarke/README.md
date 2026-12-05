# Clarke arm (untested here)

`clarke_readings.mjs` has **never been run**: the Clarke RPC (`rpc.testnet-chain.genlayer.com`) is not reachable from the machine this study was built on. Nothing in the main results depends on it.

What it does: for the 20 most recent Clarke transactions it reads the status ordinal stored on chain and writes, side by side, what genlayer-js 2.2.0 calls it and what genlayer-js 1.2.0's table would call it. It also records whether the node's `gen_getTransactionStatus` / `gen_getTransactionLifecycle` answer with numbers or names. It only reads; it needs no key.

Steps on a machine that can reach Clarke (for example the validator host):

1. `mkdir clarke-arm && cd clarke-arm`
2. `npm init -y`
3. `npm i genlayer-js@2.2.0 genlayer-js-v1@npm:genlayer-js@1.2.0`
4. Copy `clarke_readings.mjs` into this folder.
5. `node clarke_readings.mjs --n 20 --out clarke_readings.json`
6. Send back `clarke_readings.json`.

Reading the output: a row with `"mislabel_js1": true` is a real Clarke transaction whose status genlayer-js 1.2.0 names wrongly. Codes 11, 12 and 13 are the ones expected to show it (see `../data/results.md`).
