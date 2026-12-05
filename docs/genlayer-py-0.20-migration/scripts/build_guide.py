"""Build the migration page from the snippet files, the triage and the recorded runs.

    python3 -I scripts/build_guide.py

Writes:
  upstream/genlayer-docs/pages/developers/genlayer-py-0-20-migration.mdx   (the page proposed to genlayer-docs)
  GUIDE.md                                                                  (same text, plain Markdown, for GitHub)
Every code block on the page is cut from a snippet file that scripts/run_snippets.py executed, and
every error message quoted is the one recorded on 0.20.0rc1 (or main). Nothing is typed by hand twice:
scripts/check.py rebuilds the page and fails if the committed copy differs.
"""
import ast
import json
import os
import re
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SN = os.path.join(ROOT, "snippets")
REPO_FOLDER = "https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/docs/genlayer-py-0.20-migration"

SECTIONS = {
    "b01_asimov": {
        "heading": "The Asimov testnet preset is gone",
        "who": "Code that imports `testnet_asimov` from `genlayer_py` or `genlayer_py.chains`.",
        "what": "`genlayer_py.chains.testnet_asimov` (the module and the name) was removed. "
                "Use `testnet_bradbury` or `testnet_clarke`. Both are chain ID 4221 and differ only in "
                "their contract addresses, so pick the deployment you mean explicitly. "
                "`testnet_clarke` is already in 0.19.2, so you can switch before upgrading.",
    },
    "b02_positional_only": {
        "heading": "`calldata.encode`, `decode` and `to_str` take their first argument positionally",
        "who": "Code that calls `encode(x=...)`, `decode(mem0=...)` or `to_str(d=...)`.",
        "what": "The calldata module was replaced by the copy vendored from GenVM's `genlayer-py-std`. "
                "Its first parameters are positional-only. Pass the value positionally; that also works on 0.19.2. "
                "`encode` gains a keyword-only `default=` hook and `decode` a keyword-only `memview2bytes=`.",
    },
    "b03_decode_bytes": {
        "heading": "Decoded bytes are `bytes`, not `memoryview`",
        "who": "Code that reads a `bytes` value (from `read_contract`, a receipt or `calldata.decode`) "
               "and uses `memoryview` methods such as `.tobytes()` or `.cast()`.",
        "what": "Every bytes value that comes out of calldata decoding is now a plain `bytes` object. "
                "`bytes(result)` gives the same answer on both versions.",
    },
    "b04_bytearray_args": {
        "heading": "`bytearray` and `memoryview` arguments are sent as bytes",
        "who": "Code that passes a `bytearray` or `memoryview` as a contract argument.",
        "what": "0.19.2 encoded these as a list of integers, so a contract method typed `bytes` rejected them "
                "(the Studionet write listed under [How this page was checked](#how-this-page-was-checked) finished with an error on 0.19.2). 0.20 sends them as bytes. "
                "If any contract relied on receiving a list, convert explicitly; `bytes(buf)` or `list(buf)` "
                "mean the same thing on both versions.",
    },
    "b05_contract_method": {
        "heading": "`ContractMethod` is a `TypedDict`",
        "who": "Code that uses `genlayer_py.types.contracts.ContractMethod` at runtime, for example in `isinstance()`.",
        "what": "`ContractMethod` now extends `ContractMethodBase` as a `TypedDict`, which matches what "
                "`get_contract_schema` actually returns (plain dicts). `isinstance()` against a `TypedDict` raises "
                "`TypeError`. Check the keys instead; type annotations need no change.",
    },
    "b06_error_classes": {
        "heading": "Calldata errors have new classes and messages",
        "who": "Code that matches the text of calldata errors, or catches `AssertionError` from `encode`.",
        "what": "Encoding errors are `EncodingError` (a `GenLayerError` and a `TypeError`); decoding errors are "
                "`DecodingError` (a `GenLayerError` and a `ValueError`). `except GenLayerError` still works. "
                "Messages changed, and encoding a class object now raises `EncodingError` instead of `AssertionError`.",
    },
    "b07_missing_account": {
        "heading": "A missing account raises `GenLayerError`, not `AttributeError`",
        "who": "Code that catches `AttributeError` around `write_contract`, `deploy_contract` or `get_current_nonce` "
               "on a client created without an account.",
        "what": "These calls now check for an account first and raise `GenLayerError` with a clear message.",
    },
    "b08_rpc_no_result": {
        "heading": "An RPC reply without `result` raises `GenLayerError`, not `KeyError`",
        "who": "Code that catches `KeyError` from client calls to detect a malformed RPC reply.",
        "what": "Twelve call sites now read the reply through `rpc_result()`, which raises "
                "`GenLayerError(\"RPC response has no result\")`.",
    },
    "n09_eth_methods": {
        "heading": "The client no longer subclasses web3 `Eth`",
        "who": "Code that calls plain Ethereum methods on the client: `client.get_balance`, `client.block_number`, "
               "`client.get_transaction_count`, `client.contract`, `client.get_logs` and the rest of web3's `Eth`.",
        "what": "On `main` (commit `38dc2be`) `GenLayerClient` composes a `Web3` instance instead of inheriting from "
                "`Eth`, so 59 inherited members disappear from the client. `client.w3.eth.<method>` works on "
                "0.19.2, 0.20.0rc1 and `main`, so you can switch now.",
    },
    "n10_chain_slots": {
        "heading": "Chain presets are slotted dataclasses",
        "who": "Code that sets extra attributes on a chain preset object.",
        "what": "On `main` the chain dataclasses use `__slots__`. Existing fields can still be set "
                "(`dataclasses.replace` works), but new attributes cannot. Keep your own metadata beside the preset.",
    },
}


def render(path):
    src = open(path).read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "run")
    lines = src.splitlines()
    body = fn.body
    keep = []
    for st in body:
        seg = lines[st.lineno - 1: st.end_lineno]
        if isinstance(st, ast.Assign) and "ctx[" in ast.get_source_segment(src, st):
            continue  # ctx unpacking: the reader's own client / account / address / chain
        if st is body[-1] and isinstance(st, ast.Return):
            seg = list(seg)
            seg[0] = seg[0].replace("return ", "print(", 1)
            seg[-1] = seg[-1] + ")"
        keep.extend(seg)
    code = textwrap.dedent("\n".join(keep)).strip("\n")
    return re.sub(r"\n{3,}", "\n\n", code)


def doc_line(path):
    return ast.get_docstring(ast.parse(open(path).read())).strip()


def page():
    E = json.load(open(os.path.join(SN, "expectations.json")))
    T = json.load(open(os.path.join(ROOT, "data", "triage.json")))
    R = {lab: json.load(open(os.path.join(ROOT, "data", "runs", f"{lab}.json")))
         for lab in ("0.19.2", "0.20.0rc1", "main-38dc2be")}
    rows = {}
    for key in ("0.19.2->0.20.0rc1", "0.20.0rc1->main-38dc2be"):
        for r in T[key]:
            rows.setdefault(r["group"], []).append(r)
    L = []
    a = L.append
    a("# genlayer-py 0.20 Migration")
    a("")
    a("`genlayer-py` 0.20.0rc1 (1 Dec 2026) changes the calldata layer and removes the Asimov preset. "
      "This page lists every change that can break code written for 0.19.2, with a before/after snippet for each. "
      "Every snippet was run against Studionet on both versions.")
    a("")
    a("<Callout type=\"warning\">")
    a("0.20.0rc1 is a release candidate. The `main` branch already contains further breaking changes "
      "(see [Coming after rc.1](#coming-after-rc1)). Re-check this page against the final 0.20.0 release notes.")
    a("</Callout>")
    a("")
    a("## Versions")
    a("")
    a("| | Version | Notes |")
    a("|:--|:--|:--|")
    a("| Last stable | `0.19.2` | Already has the `testnet_clarke` preset, consensus v0.6 fees, the `\"\"` method key and the new fee callKey sentinel. |")
    a("| Release candidate | `0.20.0rc1` | Install with `pip install genlayer-py==0.20.0rc1` (pip skips release candidates unless pinned). |")
    a("| Unreleased | `main` @ `38dc2be` | Client composes `Web3`; slotted dataclasses. Not on PyPI yet. |")
    a("")
    a("Upgrading from 0.19.2 does **not** involve the fee-estimation, fee-sentinel or `\"method\"` → `\"\"` key changes: "
      "those commits shipped in the 0.19 line. If you are on 0.18 or older, upgrade to 0.19.2 first and follow the "
      "[Consensus v0.6 migration](/developers/consensus-v06-migration).")
    a("")
    a("## Checklist")
    a("")
    for sid, e in E.items():
        if sid.startswith("b"):
            a(f"- [ ] [{SECTIONS[sid]['heading'].replace('`', '')}](#{slug(SECTIONS[sid]['heading'])})")
    a("")
    a("In the snippets, `client`, `account`, `address` (a deployed contract) and `chain` (a preset such as "
      "`studionet`) come from your own setup, as in [Create a client](/api-references/genlayer-py#create-a-client).")
    a("")
    for sid in E:
        if sid.startswith("_"):
            continue
        if sid == "n09_eth_methods":
            not_breaking(a, rows)
            a("## Coming after rc.1")
            a("")
            a("These changes are on `main` after the `v0.20.0-rc.1` tag and are not in the 0.20.0rc1 wheel. "
              "They were tested by installing `main` at commit `38dc2be`. The fixes below already work on 0.19.2 and 0.20.0rc1.")
            a("")
        s = SECTIONS[sid]
        a(f"{'##' if sid.startswith('b') else '###'} {s['heading']}")
        a("")
        a(f"**Affects:** {s['who']}")
        a("")
        a(s["what"])
        a("")
        new = "0.20.0rc1" if sid.startswith("b") else "main-38dc2be"
        rb = R[new]["snippets"][f"{sid}_before"]
        a("Before (runs on 0.19.2):" if sid.startswith("b") else "Before (runs on 0.19.2 and 0.20.0rc1):")
        a("")
        a("```python")
        a(render(os.path.join(SN, f"{sid}_before.py")))
        a("```")
        a("")
        a(f"On {'0.20.0rc1' if new == '0.20.0rc1' else '`main`'} this raises `{rb['outcome']}: {clean(rb.get('message'))}`")
        a("")
        a("After (runs on 0.19.2, 0.20.0rc1 and `main`):")
        a("")
        a("```python")
        a(render(os.path.join(SN, f"{sid}_after.py")))
        a("```")
        a("")
        ids = sorted({r["where"].removesuffix("()") for r in rows.get(sid, [])})
        if ids and len(ids) <= 8:
            a(f"API diff entries: {', '.join(f'`{i}`' for i in ids)}.")
            a("")
        elif ids:
            parents = {}
            for i in ids:
                parent, _, leaf = i.rpartition(".")
                parents.setdefault(parent, []).append(leaf)
            parts = []
            for parent, leaves in sorted(parents.items()):
                parts.append(f"`{parent}`: " + ", ".join(f"`{x}`" for x in sorted(leaves)))
            a(f"API diff entries ({len(ids)}): " + "; ".join(parts) + ".")
            a("")
    a("## New in 0.20.0rc1")
    a("")
    a("- `genlayer_py.abi.calldata` exports `Raw`, `DataclassMixin`, `CalldataEncodable`, `EncodingError`, "
      "`DecodingError` and `make_calldata_object`; dataclass instances encode as maps.")
    a("- `calldata.to_str` accepts tuples, `bytearray` and `memoryview`.")
    a("- `genlayer_py.generate_contract_types` and `genlayer_py.contracts.codegen` generate typed contract reads from a schema.")
    a("- `CalldataAddress` is importable from `genlayer_py`. The package ships `py.typed`.")
    a("")
    a("## How this page was checked")
    a("")
    live = R["0.19.2"]["live"], R["0.20.0rc1"]["live"]
    a("- A public-API diff generated with `inspect` and cross-checked against an AST scan of both wheels "
      "(each wheel is byte-identical to its git tag).")
    a("- Each \"before\" snippet passed on 0.19.2 and failed on 0.20.0rc1 with the error shown; each \"after\" snippet "
      "passed on 0.19.2, 0.20.0rc1 and `main` @ `38dc2be`.")
    a(f"- Live Studionet runs: the bytearray write finished `{live[0]['write_bytearray']['receipt']['exec']}` on 0.19.2 "
      f"(tx `{live[0]['write_bytearray']['tx']}`) and `{live[1]['write_bytearray']['receipt']['exec']}` on 0.20.0rc1 "
      f"(tx `{live[1]['write_bytearray']['tx']}`).")
    a(f"- Evidence, scripts and transaction hashes: [{REPO_FOLDER.split('github.com/')[1]}]({REPO_FOLDER}).")
    a("")
    return "\n".join(L)


def not_breaking(a, rows):
    a("## Flagged by the API diff, but not breaking")
    a("")
    seen = []
    for r in rows.get("not-breaking", []):
        if r["reason"] not in seen:
            seen.append(r["reason"])
    for reason in seen:
        hits = [x for x in rows["not-breaking"] if x["reason"] == reason]
        names = sorted({x["where"].replace("genlayer_py.client.genlayer_client.GenLayerClient.", "client.")
                        .replace("genlayer_py.transactions.actions.", "transactions.") for x in hits})
        a(f"- {', '.join(f'`{n}`' for n in names)}: {reason}")
    a("")


def clean(msg):
    msg = (msg or "").strip()
    return re.sub(r" \(/[^)]*site-packages/[^)]*\)", "", msg)


def slug(h):
    return re.sub(r"[^a-z0-9 _-]", "", h.lower().replace("`", "")).strip().replace(" ", "-")


def main():
    body = page()
    front = ('---\ndescription: "Upgrade Python code from genlayer-py 0.19.2 to 0.20: every breaking change, '
             'with before/after snippets run on Studionet."\n---\n\nimport { Callout } from \'nextra-theme-docs\'\n\n')
    out = os.path.join(ROOT, "upstream", "genlayer-docs", "pages", "developers", "genlayer-py-0-20-migration.mdx")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(front + body)
    plain = body.replace('<Callout type="warning">\n', "> **Warning.** ").replace("\n</Callout>", "")
    open(os.path.join(ROOT, "GUIDE.md"), "w").write(plain)
    print("wrote", os.path.relpath(out, ROOT), "and GUIDE.md")


if __name__ == "__main__":
    main()
