# Vendored: Transaction Autopsy core

These six files are copied **unchanged** from [clarke-network-dashboard](https://github.com/yoyoblair333-wq/clarke-network-dashboard) at commit `da2296ceb2a8a5ff250a7f02b68132397bc41438` (MIT, see `dash/LICENSE`). `src/autopsy/core.mjs` is the Transaction Autopsy core; the other five are the modules it imports.

The audit trail calls `analyzeStudio`, `analyzeChain`, `autopsyChain`, `fetchStudio`, `fetchStudioCode`, `decodeCalldata`, `decodeResult`, `parseInput` and `createRpc` from them and adds nothing to them. `test/audit.test.mjs` checks the hashes below, so a silent edit fails the tests. To update, copy the files again and replace the hashes.

| File | SHA-256 |
|---|---|
| `src/appeals/core.mjs` | `e5553cbc03b867a7888a7d40b41e912dcac91acdeb2b565649414d0cf49fb646` |
| `src/autopsy/core.mjs` | `693096ddca434884af42b5e1c3e1ac48037bb1e82b062993c29a65b63c5c767b` |
| `src/chooser/core.mjs` | `bfb4b0d2fac704cfba293ed3fb67f084883815c10e5248f6d2e8959e229bf416` |
| `src/consensus/core.mjs` | `655cab33935edf3179b06d3859a58ca8b9e8e2b6b22d35139e10b1185169e40d` |
| `src/contracts/core.mjs` | `4ebb41b65ab0481a2132f05f1dafbeb30c92fcb3bbe3184fd81076eb232bfc45` |
| `src/validator/core.mjs` | `33aae5cd6bb1fc9438ce98bf92d32fa19b38240a65b828e5a66607460f202d22` |
