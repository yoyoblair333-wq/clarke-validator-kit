"""Typecheck every ```typescript block of the genlayer-js README against the SDK's own built types.

usage: python3 -I scripts/readme_typecheck.py <genlayer-js checkout (built)> <out json> [README path, default <checkout>/README.md]

Each block becomes its own module. Names that the README expects the reader to supply (addresses, a private key)
are declared with `declare const`. A block that does not create its own client is a continuation of an earlier
example, so `client`, `account`, `estimate`, `txHash` and `txId` are declared for it too; a block that creates its
own client gets only the reader-supplied addresses, so undefined names inside a complete example still show up.
tsc runs once with noEmit and strict off (the README is not written for strict mode); every diagnostic is kept.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

READER_SUPPLIED = {
    "contractAddress": "`0x${string}`", "childContractAddress": "`0x${string}`", "tokenAddress": "`0x${string}`",
    "address": "string", "operatorPrivateKey": "`0x${string}`",
}
CONTINUATION = {"client": "any", "account": "any", "estimate": "any", "txHash": "any", "txId": "any"}


def blocks(readme: str):
    out, line = [], 1
    for m in re.finditer(r"```(\w*)\n(.*?)```", readme, re.S):
        start = readme.count("\n", 0, m.start()) + 2  # first code line
        if m.group(1) in ("typescript", "ts"):
            out.append((start, m.group(2)))
    return out


def declared(code: str, name: str) -> bool:
    return re.search(rf"\b(const|let|var|function)\s+{name}\b|import\s*\{{[^}}]*\b{name}\b", code) is not None


def main(sdk: str, out_json: str, readme_path: str = "") -> None:
    sdk_p = pathlib.Path(sdk).resolve()
    readme = pathlib.Path(readme_path or sdk_p / "README.md").read_text()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="rjs-readme-"))
    files = []
    for i, (start, code) in enumerate(blocks(readme), 1):
        pre = []
        names = dict(READER_SUPPLIED)
        if "createClient(" not in code:
            names.update(CONTINUATION)
        for n, t in names.items():
            if re.search(rf"\b{n}\b", code) and not declared(code, n):
                pre.append(f"declare const {n}: {t};")
        body = "\n".join(pre) + ("\n" if pre else "") + code + "\nexport {};\n"
        f = tmp / f"block{i:02d}.ts"
        f.write_text(body)
        files.append({"block": i, "readme_line": start, "file": f.name, "preamble_lines": len(pre),
                      "declared": [p.split()[2].rstrip(":") for p in pre]})
    tsconfig = {
        "compilerOptions": {
            "target": "ES2022", "module": "ESNext", "moduleResolution": "Bundler", "strict": False, "noEmit": True,
            "skipLibCheck": True, "lib": ["ES2022", "DOM"], "types": [],
            "baseUrl": ".", "paths": {
                "genlayer-js": [str(sdk_p / "dist/index.d.ts")],
                "genlayer-js/chains": [str(sdk_p / "dist/chains/index.d.ts")],
                "genlayer-js/types": [str(sdk_p / "dist/types/index.d.ts")],
                "viem": [str(sdk_p / "node_modules/viem")],
            },
        },
        "files": [],
    }
    tsc = sdk_p / "node_modules/.bin/tsc"
    diags, exits = [], []
    # One tsc run per block: a syntax error stops tsc from type-checking every other file in the same run.
    for meta in files:
        tsconfig["files"] = [meta["file"]]
        (tmp / "tsconfig.json").write_text(json.dumps(tsconfig, indent=1))
        p = subprocess.run([str(tsc), "-p", str(tmp / "tsconfig.json"), "--pretty", "false"],
                           capture_output=True, text=True)
        exits.append(p.returncode)
        for ln in p.stdout.splitlines():
            m = re.match(r"(?:.*/)?block(\d+)\.ts\((\d+),(\d+)\): error (TS\d+): (.*)", ln)
            if not m:
                continue
            code_line = int(m.group(2)) - meta["preamble_lines"]
            diags.append({"block": meta["block"], "readme_line": meta["readme_line"] + code_line - 1,
                          "code": m.group(4), "message": m.group(5)[:300]})
    result = {"tsc": "5.6.2 (from the SDK's node_modules)", "blocks": files, "diagnostics": diags,
              "blocks_total": len(files), "blocks_with_errors": len({d["block"] for d in diags}),
              "tsc_exit_codes": exits}
    pathlib.Path(out_json).write_text(json.dumps(result, indent=1) + "\n")
    shutil.rmtree(tmp)
    print(f"blocks={len(files)} with_errors={result['blocks_with_errors']} diagnostics={len(diags)}")
    for d in diags:
        print(f"  README.md:{d['readme_line']} block {d['block']} {d['code']} {d['message']}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
