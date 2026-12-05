# Reproducer: genlayer CLI 0.40.3 reads a .wasm as UTF-8 text

```bash
node repro.mjs ../../wasm/G.wasm
```

Prints the file's size and sha256 before and after the CLI's read (`fs.readFileSync(path, "utf-8")`, `src/commands/contracts/deploy.ts:27-31` at `3396474`, `dist/index.js:62843-62847` in npm 0.40.3). For the guide's contract: 276,618 bytes become 323,166, with 23,338 U+FFFD replacement characters (`../../data/cli_utf8_read_G.json`). The `\0asm` magic survives, so the result still looks like Wasm until GenVM validates it: `invalid_contract wasm validating` (studionet transaction `0x2320ec21abd577c88e7be9fdb95576b97b875a1bceb77375f6b9e310c76b41f5`).

Fix and test: `../../patches/genlayer-cli-3396474-wasm-read.patch` (results in `../../data/cli_patch_tests.txt`). Not filed upstream.
