#!/usr/bin/env python3
"""Build the GenLayer OpenRPC documents.

Two stages:

  extract  reads the pinned sources (docs page, Studio registry, SDKs) from git
           checkouts and writes data/extract/*.json. Needs the checkouts.
           python3 -I generate.py extract --src /path/to/checkouts
           (expects <src>/docs, <src>/studio, <src>/js, <src>/py as git clones)

  build    reads only data/extract/*.json and data/studionet-responses.json and
           writes shared.schema.json, genlayer-node.openrpc.json,
           genlayer-studio.openrpc.json, data/node-examples.json and
           data/sdk-calls.json. Offline and deterministic.
           python3 -I generate.py build [--out DIR]

`all` runs both. The build stage holds every hand-checked decision in one place
(OVERRIDES, STUDIO_RESULTS, SDK_CALLS below); everything else is parsed.
"""
import argparse
import ast
import hashlib
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SHARED = "shared.schema.json"

PINS = {
    "docs": {"repo": "https://github.com/genlayerlabs/genlayer-docs", "rev": "a171ba9e26f3210f72cc38c4e4e29db06c4fd519"},
    "studio": {"repo": "https://github.com/genlayerlabs/genlayer-studio", "rev": "2d782770d8380fbfa7cb035c07d39228bd2c3bfe", "tag": "v0.123.6"},
    "js": {"repo": "https://github.com/genlayerlabs/genlayer-js", "rev": "87ddb682946f09e8824774d293e1c12796012ce7", "tag": "v2.2.0"},
    "py": {"repo": "https://github.com/genlayerlabs/genlayer-py", "rev": "38dc2bec7d739f546f25a9b9d31959dc5c61b435"},
}
NODE_PAGE = "pages/api-references/genlayer-node.mdx"
STUDIO_REGISTRY = "backend/protocol_rpc/rpc_methods.py"


def ref(name):
    return {"$ref": f"{SHARED}#/$defs/{name}"}


def dump(obj):
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


# --------------------------------------------------------------------------
# Stage 1: extract
# --------------------------------------------------------------------------

def git_show(repo, rev, path):
    return subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "show", f"{rev}:{path}"],
                          check=True, capture_output=True).stdout.decode()


def git_ls(repo, rev, prefix):
    out = subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "ls-tree", "-r", "--name-only", rev, prefix],
                         check=True, capture_output=True).stdout.decode()
    return [p for p in out.splitlines() if p]


SDK_LITERAL = re.compile(r"""(?:method\s*[:=]\s*|make_request\(\s*)["']((?:gen|sim|eth|net|wallet|personal|admin|dev)_[A-Za-z_0-9]+|personal_sign)["']""")


def extract(src):
    src = pathlib.Path(src)
    out = HERE / "data" / "extract"
    out.mkdir(parents=True, exist_ok=True)
    d = PINS["docs"]["rev"]
    page = git_show(src / "docs", d, NODE_PAGE)
    lines = page.split("\n")
    end = next(i for i, l in enumerate(lines) if l.startswith("### metrics"))
    (out / "node-reference.json").write_text(dump({
        "source": f"{PINS['docs']['repo']}/blob/{d}/{NODE_PAGE}",
        "file_sha256": sha256(page), "file_lines": len(lines) - (1 if page.endswith("\n") else 0),
        "kept_lines": f"1-{end}", "license": "genlayer-docs content, CC-BY-4.0 / MIT (see the repository's LICENSES/)",
        "text": "\n".join(lines[:end]),
    }))

    s = PINS["studio"]["rev"]
    reg = git_show(src / "studio", s, STUDIO_REGISTRY)
    models = git_show(src / "studio", s, "backend/database_handler/models.py")
    endpoints = git_show(src / "studio", s, "backend/protocol_rpc/endpoints.py")
    m = re.search(r"class TransactionStatus\(enum.Enum\):\n((?:    \w+ = \"\w+\"\n)+)", models)
    studio_status = re.findall(r'= "(\w+)"', m.group(1))

    def tuple_of(name):
        mm = re.search(name + r" = \(\n((?:    \"\w+\",\n)+)\)", endpoints)
        return re.findall(r'"(\w+)"', mm.group(1))
    (out / "studio-registry.json").write_text(dump({
        "source": f"{PINS['studio']['repo']}/blob/{s}/{STUDIO_REGISTRY}",
        "file_sha256": sha256(reg), "license": "MIT",
        "text": reg,
        "transaction_status_enum": studio_status,
        "protocol_status_names": tuple_of("_PROTOCOL_TRANSACTION_STATUS_NAMES"),
        "resolution_action_names": tuple_of("_RESOLUTION_ACTION_NAMES"),
        "resolution_source_names": tuple_of("_RESOLUTION_SOURCE_NAMES"),
        "constants_from": [f"{PINS['studio']['repo']}/blob/{s}/backend/database_handler/models.py",
                           f"{PINS['studio']['repo']}/blob/{s}/backend/protocol_rpc/endpoints.py"],
    }))

    occ = []
    for sdk, key, prefix, exts in (("genlayer-js", "js", "src", (".ts",)), ("genlayer-py", "py", "genlayer_py", (".py",))):
        rev = PINS[key]["rev"]
        for path in sorted(git_ls(src / key, rev, prefix)):
            if not path.endswith(exts):
                continue
            text = git_show(src / key, rev, path)
            for n, line in enumerate(text.split("\n"), 1):
                for mm in SDK_LITERAL.finditer(line):
                    occ.append({"sdk": sdk, "file": path, "line": n, "method": mm.group(1), "text": line.strip()})
                # a method name chosen into a variable, e.g. `simulationMethod = c ? "sim_call" : "gen_call"`
                if re.search(r"\w*[mM]ethod\s*=[^=]", line):
                    for mm in re.finditer(r'"((?:gen|sim|eth)_[A-Za-z_0-9]+)"', line):
                        occ.append({"sdk": sdk, "file": path, "line": n, "method": mm.group(1), "text": line.strip()})
            # js lists methods routed to the wallet in a Set literal
            if path == "src/client/client.ts":
                block = re.search(r"const PROVIDER_METHODS = new Set\(\[(.*?)\]\);", text, re.S)
                occ_wallet = re.findall(r'"([a-z_A-Z0-9]+)"', block.group(1))
    (out / "sdk-occurrences.json").write_text(dump({
        "pins": {"genlayer-js": PINS["js"], "genlayer-py": PINS["py"]},
        "pattern": SDK_LITERAL.pattern, "occurrences": occ,
        "js_provider_methods": occ_wallet,
    }))

    methods = sorted({o["method"] for o in occ})
    pages = [p for p in git_ls(src / "docs", d, "pages/api-references") if p.endswith((".md", ".mdx"))]
    mentions = {mname: [] for mname in methods}
    for p in pages:
        t = git_show(src / "docs", d, p)
        for mname in methods:
            if re.search(r"(?<![A-Za-z_])" + re.escape(mname) + r"(?![A-Za-z_0-9])", t):
                mentions[mname].append(p)
    (out / "docs-mentions.json").write_text(dump({
        "docs_rev": d, "scope": "pages/api-references/**/*.md(x)", "pages_scanned": len(pages),
        "mentions": mentions,
    }))
    print("extract: wrote", ", ".join(sorted(p.name for p in out.iterdir())))


# --------------------------------------------------------------------------
# Stage 2: build. Shared definitions
# --------------------------------------------------------------------------

def shared_schema(reg):
    hexpat = "[0-9a-fA-F]"
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SHARED,
        "title": "GenLayer JSON-RPC shared definitions",
        "description": "Definitions used by genlayer-node.openrpc.json and genlayer-studio.openrpc.json.",
        "$defs": {
            "address": {"type": "string", "pattern": f"^0x{hexpat}{{40}}$", "description": "20-byte account or contract address, 0x-prefixed, any case."},
            "hash32": {"type": "string", "pattern": f"^0x{hexpat}{{64}}$", "description": "32-byte hash (transaction ID, block hash, topic), 0x-prefixed."},
            "hexData0x": {"type": "string", "pattern": f"^0x{hexpat}*$", "description": "Hex data with a mandatory 0x prefix; \"0x\" is empty."},
            "hexData": {"type": "string", "pattern": f"^(0x)?{hexpat}*$", "description": "Hex data; the 0x prefix is optional (the reference says only \"hex\")."},
            "hexQuantity": {"type": "string", "pattern": f"^0x(0|[1-9a-fA-F]{hexpat}*)$", "description": "Ethereum-style quantity: 0x-prefixed, no leading zeros."},
            "blockSelector": {"type": "string", "pattern": f"^(0x{hexpat}+|[0-9]+|latest)$", "description": "Block number as 0x-hex or decimal string, or \"latest\"."},
            "base64": {"type": "string", "pattern": "^[A-Za-z0-9+/]*={0,2}$", "description": "Standard base64."},
            "decimalString": {"type": "string", "pattern": "^[0-9]+$", "description": "Unsigned integer as a decimal string (values above 2^53)."},
            "uuid": {"type": "string", "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"},
            "callType": {"enum": ["read", "write", "deploy"]},
            "stateStatus": {"enum": ["decided", "finalized"], "description": "State a read runs against; \"decided\" is the default."},
            "transactionHashVariant": {"enum": ["latest-final", "latest-nonfinal"], "description": "Legacy Studio state selector sent by both SDKs."},
            "txStatusName": {"enum": ["Uninitialized", "Pending", "Proposing", "Committing", "Revealing", "Accepted", "Undetermined",
                                      "Finalized", "Canceled", "AppealRevealing", "AppealCommitting", "ValidatorsTimeout",
                                      "LeaderTimeout", "LeaderRevealing"],
                             "description": "Consensus ABI transaction status names, codes 0-13 in this order."},
            "txStatusCode": {"type": "integer", "minimum": 0, "maximum": 13},
            "studioTxStatusName": {"enum": reg["transaction_status_enum"],
                                   "description": "Studio's stored status names (TransactionStatus enum, models.py)."},
            "voteTypeName": {"enum": ["NotVoted", "FinishedWithReturn", "FinishedWithError", "Timeout", "NondetDisagree", "DeterministicViolation"]},
            "resultName": {"enum": ["Idle", "MajorityAgree", "MajorityDisagree", "MajorityTimeout", "DeterministicViolation", "NoMajority"]},
            "resolutionActionName": {"enum": reg["resolution_action_names"]},
            "resolutionSourceName": {"enum": reg["resolution_source_names"]},
            "logStatus": {"enum": ["accepted", "finalized", "cancelled"]},
            "subscriptionStream": {"enum": ["transactions", "leadership", "epochs", "newHeads"]},
            "healthState": {"enum": ["unknown", "healthy", "suspect", "warning", "degraded", "unavailable"]},
            "contractSchema": {
                "description": "Contract interface as the node reference sketches it under gen_getContractSchema (every key in the sketch is required).",
                "type": "object", "additionalProperties": False, "required": ["ctor", "methods"],
                "properties": {
                    "ctor": {"type": "object", "required": ["kwparams", "params"], "properties": {
                        "kwparams": {"type": "object"}, "params": {"$ref": "#/$defs/schemaParams"}}},
                    "methods": {"type": "object", "additionalProperties": {
                        "type": "object", "additionalProperties": False,
                        "required": ["kwparams", "params", "payable", "readonly", "ret"],
                        "properties": {"kwparams": {"type": "object"}, "params": {"$ref": "#/$defs/schemaParams"},
                                       "payable": {"type": "boolean"}, "readonly": {"type": "boolean"}, "ret": {}}}}},
            },
            "contractSchemaStudio": {
                "description": "Contract interface as Studio returns it (GenVM output): `payable` is absent on view methods.",
                "type": "object", "required": ["ctor", "methods"],
                "properties": {
                    "ctor": {"type": "object", "required": ["kwparams", "params"], "properties": {
                        "kwparams": {"type": "object"}, "params": {"$ref": "#/$defs/schemaParams"}}},
                    "methods": {"type": "object", "additionalProperties": {
                        "type": "object", "required": ["kwparams", "params", "readonly", "ret"],
                        "properties": {"kwparams": {"type": "object"}, "params": {"$ref": "#/$defs/schemaParams"},
                                       "payable": {"type": "boolean"}, "readonly": {"type": "boolean"}, "ret": {}}}}},
            },
            "schemaParams": {"type": "array", "items": {"type": "array", "prefixItems": [{"type": "string"}, {}], "minItems": 2, "maxItems": 2}},
            "jsonrpcError": {"type": "object", "required": ["code", "message"],
                             "properties": {"code": {"type": "integer"}, "message": {"type": "string"}, "data": {}}},
        },
    }


# --------------------------------------------------------------------------
# Node reference parser
# --------------------------------------------------------------------------

ITEM = re.compile(r"^`([A-Za-z_][A-Za-z0-9_.]*)`(?:,\s*`[^`]+`)*\s*(?:\(([^)]*)\))?\s*:?\s*(.*)$")
ROW = re.compile(r"^\|\s*`([A-Za-z_][A-Za-z0-9_.]*)`\s*\|\s*([^|]*?)\s*\|\s*(.*?)\s*\|\s*$")
OPTIONAL_PHRASES = ("validator mode only", "present only when", "not present on")


def split_sections(text):
    """Return [(heading, start_line, [lines])] for every ### heading, with 1-based line numbers."""
    lines = text.split("\n")
    heads = [i for i, l in enumerate(lines) if l.startswith("### ")]
    out = []
    for k, i in enumerate(heads):
        j = heads[k + 1] if k + 1 < len(heads) else len(lines)
        stop = next((x for x in range(i + 1, j) if lines[x].startswith("## ")), j)
        out.append((lines[i][4:].strip(), i + 1, lines[i:stop]))
    return out


def blocks_by_label(lines):
    """Split a method section into {label: [lines]} by **Label:** lines, skipping fenced code."""
    out, label, fence = {}, "_intro", False
    for l in lines[1:]:
        if l.startswith("```"):
            fence = not fence
        if not fence:
            m = re.match(r"^\*\*([^*]+?):?\*\*:?\s*(.*)$", l)
            if m:
                label = m.group(1).rstrip(":")
                out.setdefault(label, [])
                if m.group(2):
                    out[label].append(m.group(2))
                continue
        out.setdefault(label, []).append(l)
    return out


def parse_items(lines):
    """Nested `- \\`name\\` (type, flags): desc` bullets -> tree of fields."""
    root = {"children": []}
    stack = [(-1, root)]
    fence = False
    for l in lines:
        if l.startswith("```"):
            fence = not fence
        if fence:
            continue
        m = re.match(r"^(\s*)- (.*)$", l)
        if not m:
            continue
        depth = len(m.group(1)) // 2
        im = ITEM.match(m.group(2).strip())
        if not im:
            continue
        typ = (im.group(2) or "").replace("`", "").strip()
        node = {"name": im.group(1), "type": typ, "desc": im.group(3).strip(), "children": []}
        while stack[-1][0] >= depth:
            stack.pop()
        stack[-1][1]["children"].append(node)
        stack.append((depth, node))
    return root["children"]


def parse_rows(lines):
    root = []
    for l in lines:
        m = ROW.match(l.strip())
        if not m or m.group(1) in ("Field",):
            continue
        name, typ, desc = m.groups()
        node = {"name": name, "type": typ.replace("`", ""), "desc": desc, "children": []}
        if "." in name:
            parent_name, child = name.split(".", 1)
            parent = next(n for n in root if n["name"] == parent_name)
            node["name"] = child
            parent["children"].append(node)
        else:
            root.append(node)
    return root


def type_parts(typ):
    parts = [p.strip() for p in typ.split(",")]
    base, flags = parts[0], [p.lower() for p in parts[1:]]
    if base.endswith("(optional)"):
        base, flags = base[: -len("(optional)")].strip(), flags + ["optional"]
    return base, flags


def string_format(desc):
    d = desc.lower()
    if "base64" in d:
        return ref("base64")
    if "32-byte" in d and ("hex" in d or "hash" in d) and "call key" not in d:
        return ref("hash32")
    if "0x` prefix" in d or "0x`-prefixed" in d or "with `0x` prefix" in d or "0x-prefixed" in d:
        return ref("hexData0x")
    if "hex" in d:
        return ref("hexData")
    return {"type": "string"}


def field_schema(node, closed=True, decimal=False):
    base, flags = type_parts(node["type"])
    nullable = False
    for tok in (" or null", "|null"):
        if base.endswith(tok):
            base, nullable = base[: -len(tok)].strip(), True
    b = base.lower()
    desc = node["desc"]
    if b in ("address",):
        s = ref("address")
    elif b in ("uint8", "uint256", "integer"):
        s = {"type": "integer", "minimum": 0}
    elif b == "number":
        s = {"type": "number"}
    elif b == "boolean":
        s = {"type": "boolean"}
    elif b == "null":
        s = {"type": "null"}
    elif b in ("string[]", "array of strings"):
        s = {"type": "array", "items": {"type": "string"}}
    elif b == "string | string[]":
        s = {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]}
    elif b == "object":
        if node["children"]:
            s = object_schema(node["children"], closed, decimal or "decimal strings" in desc)
        else:
            s = {"type": "object"}
    elif b == "array":
        if node["children"]:
            s = {"type": "array", "items": object_schema(node["children"], closed, decimal)}
        else:
            s = {"type": "array"}
    elif b in ("string", ""):
        s = ref("decimalString") if (decimal and not re.search(r"hex|address|key", desc, re.I)) else string_format(desc)
    else:
        raise ValueError(f"unknown type {node['type']!r} for {node['name']}")
    if nullable:
        s = {"anyOf": [s, {"type": "null"}]}
    if desc:
        s = dict(s, description=desc) if "$ref" not in s else {"allOf": [s], "description": desc}
    return s


def is_optional(node):
    _, flags = type_parts(node["type"])
    return "optional" in flags or any(p in node["desc"].lower() for p in OPTIONAL_PHRASES)


def object_schema(children, closed=True, decimal=False):
    props, req = {}, []
    for c in children:
        props[c["name"]] = field_schema(c, closed, decimal)
        if not is_optional(c):
            req.append(c["name"])
    s = {"type": "object", "properties": props, "required": req}
    if closed:
        s["additionalProperties"] = False
    return s


# Hand-checked decisions for the node document, keyed by method. Each one is a
# place where the reference gives prose, a sketch or an open list instead of a
# typed field list.
NODE_RESULT_OVERRIDES = {
    "gen_getContractSchema": ref("contractSchema"),
    "gen_getContractState": dict(ref("hexData0x"), description="Hex-encoded contract state with a 0x prefix; empty state is \"0x\"."),
    "gen_getContractCode": dict(ref("base64"), description="Base64-encoded contract code."),
    "gen_estimateGas": {"not": {}, "description": "Never returned: the method always fails with -32004."},
    "gen_protocolVersion": {"not": {}, "description": "Never returned: the method always fails with -32004."},
    "gen_subscribe": dict(ref("uuid"), description="Subscription id (UUID v4)."),
    "gen_unsubscribe": {"type": "boolean"},
    "gen_dbg_ping": {"const": "pong"},
    "gen_dbg_trie": {"type": "string", "description": "Trie debug information (a Mermaid graph)."},
}
# (method, dotted path) -> schema replacing the parsed one: vocabularies the
# reference spells out in prose next to the field.
NODE_FIELD_OVERRIDES = {
    ("gen_call", "params.request.type"): ref("callType"),
    ("gen_call", "params.request.status"): ref("stateStatus"),
    ("gen_call", "params.request.blockNumber"): ref("blockSelector"),
    ("gen_call", "params.request.value"): ref("hexData"),
    ("gen_call", "params.request.from"): ref("address"),
    ("gen_call", "params.request.to"): ref("address"),
    ("gen_call", "result.status.code"): {"enum": [0, 1, 2, 3]},
    ("gen_call", "result.logs"): {"type": "array", "items": {"type": "object"}},
    ("gen_getContractState", "params.request.address"): ref("address"),
    ("gen_getContractState", "params.request.status"): ref("stateStatus"),
    ("gen_getContractState", "params.request.blockNumber"): ref("blockSelector"),
    ("gen_getContractCode", "params.request.address"): ref("address"),
    ("gen_getContractCode", "params.request.status"): ref("stateStatus"),
    ("gen_getContractCode", "params.request.blockNumber"): ref("blockSelector"),
    ("gen_getTransactionReceipt", "params.request.txId"): ref("hash32"),
    ("gen_getTransactionReceipt", "result.statusName"): ref("txStatusName"),
    ("gen_getTransactionReceipt", "result.txExecutionResultName"): ref("voteTypeName"),
    ("gen_getTransactionReceipt", "result.roundData.roundValidators"): {"type": "array", "items": ref("address")},
    ("gen_getTransactionReceipt", "result.roundData.validatorVotesHash"): {"type": "array", "items": ref("hexData")},
    ("gen_getTransactionReceipt", "result.roundData.validatorResultHash"): {"type": "array", "items": ref("hexData")},
    ("gen_getTransactionReceipt", "result.fees.allocationPolicy"): {"enum": ["open", "pinned", "closed"]},
    ("gen_getTransactionReceipt", "result.fees.allocations.messageType"): {"enum": [0, 1]},
    ("gen_getTransactionReceipt", "result.fees.allocations.recipient"): ref("address"),
    ("gen_getTransactionStatus", "params.request.txId"): ref("hash32"),
    ("gen_getTransactionStatus", "result.status"): ref("txStatusName"),
    ("gen_getTransactionStatus", "result.statusCode"): ref("txStatusCode"),
    ("gen_getTransactionLifecycle", "params.request.txId"): ref("hash32"),
    ("gen_getTransactionLifecycle", "result.storedStatus"): ref("txStatusName"),
    ("gen_getTransactionLifecycle", "result.projectedStatus"): ref("txStatusName"),
    ("gen_getTransactionLifecycle", "result.decisionId"): {"anyOf": [ref("decimalString"), {"type": "null"}]},
    ("gen_getTransactionLifecycle", "result.executionGeneration"): {"anyOf": [ref("decimalString"), {"type": "null"}]},
    ("gen_syncing", "result.syncedBlock"): ref("hexQuantity"),
    ("gen_syncing", "result.latestBlock"): ref("hexQuantity"),
    ("gen_getLogs", "params.filter.fromBlock"): ref("blockSelector"),
    ("gen_getLogs", "params.filter.toBlock"): ref("blockSelector"),
    ("gen_getLogs", "params.filter.address"): {"anyOf": [ref("address"), {"type": "array", "items": ref("address")}]},
    ("gen_getLogs", "params.filter.topics"): {"type": "array", "maxItems": 4, "items": {"anyOf": [
        {"type": "null"}, ref("hash32"), {"type": "array", "items": ref("hash32")}]}},
    ("gen_getLogs", "params.filter.status"): {"type": "array", "items": ref("logStatus")},
    ("gen_getLogs", "result.address"): ref("address"),
    ("gen_getLogs", "result.topics"): {"type": "array", "items": ref("hash32")},
    ("gen_getLogs", "result.blockNumber"): ref("hexQuantity"),
    ("gen_getLogs", "result.logIndex"): ref("hexQuantity"),
    ("gen_getLogs", "result.status"): ref("logStatus"),
    ("gen_getTransactionData", "params.request.txId"): ref("hash32"),
    ("gen_getTransactionData", "result.statusName"): ref("txStatusName"),
    ("gen_getTransactionData", "result.resultName"): ref("resultName"),
    ("gen_getTransactionData", "result.txExecutionResultName"): ref("voteTypeName"),
    ("gen_subscribe", "params.stream"): ref("subscriptionStream"),
    ("gen_dbg_trie", "params.request.txID"): ref("hash32"),
    ("gen_dbg_traceTransaction", "params.request.txID"): ref("hash32"),
    ("gen_dbg_traceTransaction", "result.result_code"): {"enum": [0, 1, 2, 3]},
    ("gen_dbg_traceTransaction", "result.genvm_log"): {"type": "array", "items": {"type": "object"}},
}
# Optional params the reference lists in prose as "None".
NODE_PARAMS_NONE = {"gen_syncing", "gen_estimateGas", "gen_protocolVersion", "gen_dbg_ping"}


def apply_overrides(method, schema, path, used):
    if (method, path) in NODE_FIELD_OVERRIDES:
        used.add((method, path))
        new = dict(NODE_FIELD_OVERRIDES[(method, path)])
        if "description" in schema:
            new = {"allOf": [new], "description": schema["description"]} if "$ref" in new else dict(new, description=schema["description"])
        return new
    if not isinstance(schema, dict):
        return schema
    s = dict(schema)
    if "properties" in s:
        s["properties"] = {k: apply_overrides(method, v, f"{path}.{k}", used) for k, v in s["properties"].items()}
    if "items" in s and isinstance(s["items"], dict):
        s["items"] = apply_overrides(method, s["items"], path, used)
    if "anyOf" in s:
        s["anyOf"] = [apply_overrides(method, v, path, used) for v in s["anyOf"]]
    return s


def error_list(text):
    names = {-32000: "Internal error or limit", -32001: "Resource not found", -32004: "Method not supported",
             -32005: "Query exceeds limits", -32602: "Invalid params", -32601: "Method not found"}
    # A code the reference names only to say the method does NOT return it
    # ("not `-32601`") is left out.
    denied = {int(c) for c in re.findall(r"not `(-32\d\d\d)`", text)}
    codes = sorted({int(c) for c in re.findall(r"(-320\d\d|-326\d\d)", text)} - denied, reverse=True)
    return [{"code": c, "message": names.get(c, "Error")} for c in codes]


def first_paragraph(lines):
    para = []
    for l in lines[1:]:
        if not l.strip():
            if para:
                break
            continue
        if l.startswith("**"):
            break
        para.append(l.strip())
    return " ".join(para)


def json_blocks(text, offset=0):
    lines = text.split("\n")
    out, i = [], 0
    heading, label = None, None
    while i < len(lines):
        l = lines[i]
        if l.startswith("### "):
            heading = l[4:].strip()
        m = re.match(r"^\*\*([^*]+?):?\*\*", l)
        if m:
            label = m.group(1).rstrip(":")
        if l.startswith("```json"):
            j = i + 1
            while not lines[j].startswith("```"):
                j += 1
            body = "\n".join(lines[i + 1:j])
            out.append({"line": i + 1 + offset, "heading": heading, "label": label, "text": body,
                        "sha256": sha256(body)})
            i = j
        i += 1
    return out


def build_node(extract_dir, reg):
    ref_doc = json.loads((extract_dir / "node-reference.json").read_text())
    text = ref_doc["text"]
    src_url = ref_doc["source"]
    sections = split_sections(text)
    examples = json_blocks(text)
    methods, used = [], set()
    in_methods = True
    for name, line, lines in sections:
        if not name.startswith("gen_"):
            continue
        parts = blocks_by_label(lines)
        # params
        params = []
        if name not in NODE_PARAMS_NONE:
            for item in parse_items(parts.get("Parameters", [])):
                base, flags = type_parts(item["type"])
                sch = field_schema(item, closed=True)
                sch = apply_overrides(name, sch, f"params.{item['name']}", used)
                desc = sch.pop("description", item["desc"]) if isinstance(sch, dict) else item["desc"]
                if list(sch) == ["allOf"]:
                    sch = sch["allOf"][0]
                params.append({"name": item["name"], "required": "optional" not in flags,
                               "description": desc, "schema": sch})
        # result
        returns_text = " ".join(x.strip() for x in parts.get("Returns", []) if x.strip() and not x.strip().startswith("-"))
        if name in NODE_RESULT_OVERRIDES:
            rschema = NODE_RESULT_OVERRIDES[name]
        else:
            fields = parse_items(parts.get("Response Fields", [])) or parse_rows(parts.get("Response Fields", [])) \
                or parse_items(parts.get("Returns", []))
            if not fields:
                raise ValueError(f"no result fields parsed for {name}")
            rschema = object_schema(fields, closed=True)
            if name == "gen_getLogs":
                rschema = {"type": "array", "items": rschema}
            rschema = apply_overrides(name, rschema, "result", used)
        method = {
            "name": name,
            "summary": first_paragraph(lines)[:200],
            "description": first_paragraph(lines),
            "paramStructure": "by-position",
            "params": params,
            "result": {"name": "result", "description": returns_text, "schema": rschema},
            "errors": error_list("\n".join(lines)),
            "tags": [{"name": "debug" if name.startswith("gen_dbg_") else "genlayer"}],
            "x-source": f"{src_url}#L{line}",
            "x-schema-origin": "from the reference",
        }
        if name in ("gen_subscribe", "gen_unsubscribe"):
            method["x-transport"] = "websocket"
        if name == "gen_subscribe":
            nf = parse_rows(parts.get("Notification Fields", []))
            res = object_schema(nf, closed=True)
            # event is a decoded payload: open apart from the documented raw.
            res["properties"]["event"]["additionalProperties"] = True
            method["x-notification"] = {
                "method": "gen_subscription",
                "params": {"type": "object", "additionalProperties": False, "required": ["subscription", "result"],
                           "properties": {"subscription": ref("uuid"), "result": res}},
            }
        method["examples"] = node_examples(name, [e for e in examples if e["heading"] == name])
        methods.append(method)
    unused = sorted(set(NODE_FIELD_OVERRIDES) - used)
    if unused:
        raise ValueError(f"field overrides that matched nothing: {unused}")

    ops = node_ops()
    doc = {
        "openrpc": "1.3.2",
        "info": {
            "title": "GenLayer Node JSON-RPC (gen_* and gen_dbg_*)",
            "version": f"docs-{PINS['docs']['rev'][:7]}",
            "description": ("Generated from the GenLayer Node API reference. The node is closed source, so every "
                            "schema here is only as true as the reference: it is marked \"from the reference\". "
                            "eth_* methods are proxied to the GenLayer Chain and follow the Ethereum JSON-RPC "
                            "specification; zks_* forwarding is optional. Neither is specified here."),
            "license": {"name": "CC-BY-4.0 (reference text) / MIT (tooling)"},
            "x-source": src_url,
        },
        "servers": [{"name": "local node", "url": "http://localhost:9151"},
                    {"name": "local node (WebSocket)", "url": "ws://localhost:9151/ws"}],
        "methods": methods,
        "components": {},
        "x-proxied-methods": {"prefix": "eth_", "spec": "https://ethereum.org/en/developers/docs/apis/json-rpc/",
                              "named_in_reference": ["eth_blockNumber", "eth_getBalance", "eth_sendRawTransaction", "eth_call"]},
        "x-ops-endpoints": ops,
    }
    return doc, examples


def node_examples(name, blocks):
    out, last_req = [], None
    for b in blocks:
        try:
            v = json.loads(b["text"])
        except ValueError:
            continue
        if isinstance(v, dict) and v.get("method") == name:
            last_req = (b, v)
        elif isinstance(v, dict) and "result" in v and last_req:
            rb, rv = last_req
            params = rv.get("params", [])
            out.append({"name": f"{rb['label']} (docs line {rb['line']})",
                        "params": [{"name": f"p{i}", "value": p} for i, p in enumerate(params)],
                        "result": {"name": "result", "value": v["result"]},
                        "x-response-line": b["line"]})
    return out


def node_ops():
    cond = {"type": "object", "additionalProperties": False,
            "required": ["state", "occurrences", "consecutive_failures"],
            "properties": {"state": ref("healthState"), "occurrences": {"type": "integer"},
                           "consecutive_failures": {"type": "integer"},
                           "since": {"type": "string"}, "updated_at": {"type": "string"}, "last_ok": {"type": "string"},
                           "reason": {"type": "string"}, "impact": {"type": "string"}, "action": {"type": "string"},
                           "details": {"type": "object"}}}
    return {
        "note": "HTTP GET endpoints on the ops port (default 9153), not JSON-RPC. Kept so every JSON block of the reference is checked.",
        "GET /balance": {
            "200": {"type": "object", "additionalProperties": False, "required": ["balance_hex", "balance_wei", "balance_gen"],
                    "properties": {"balance_hex": ref("hexData0x"), "balance_wei": ref("decimalString"),
                                   "balance_gen": {"type": "string", "pattern": "^[0-9]+\\.[0-9]{3}$"}}},
            "503": {"type": "object", "required": ["message"], "properties": {"message": {"type": "string"}}},
        },
        "GET /health": {
            "200": {"type": "object", "additionalProperties": False,
                    "required": ["status", "network", "node_version", "protocol_version", "genvm_version", "conditions"],
                    "properties": {"status": ref("healthState"), "network": {"type": "string"},
                                   "node_version": {"type": "string"}, "protocol_version": {"type": "string"},
                                   "genvm_version": {"type": "string"}, "validator_address": ref("address"),
                                   "validator_moniker": {"type": "string"},
                                   "conditions": {"type": "object", "additionalProperties": cond}}},
        },
    }


# --------------------------------------------------------------------------
# Studio registry parser
# --------------------------------------------------------------------------

def ann_schema(node, default_none=False):
    """Python annotation AST -> JSON schema."""
    if node is None:
        return {}
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        parts = []
        for side in (node.left, node.right):
            s = ann_schema(side)
            parts.extend(s["anyOf"] if list(s) == ["anyOf"] else [s])
        return {"anyOf": parts}
    if isinstance(node, ast.Constant) and node.value is None:
        return {"type": "null"}
    if isinstance(node, ast.Name):
        base = {"str": {"type": "string"}, "int": {"type": "integer"}, "bool": {"type": "boolean"},
                "dict": {"type": "object"}, "list": {"type": "array"}, "float": {"type": "number"}}[node.id]
        return {"anyOf": [base, {"type": "null"}]} if default_none else base
    if isinstance(node, ast.Subscript):
        outer = node.value.id
        if outer == "list":
            return {"type": "array", "items": ann_schema(node.slice)}
        if outer == "dict":
            return {"type": "object", "additionalProperties": ann_schema(node.slice.elts[1])}
    raise ValueError(ast.dump(node))


def registry_methods(reg_text):
    tree = ast.parse(reg_text)
    out = []
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in fn.decorator_list:
            if isinstance(dec, ast.Call) and getattr(dec.func, "attr", None) == "method":
                name = dec.args[0].value if dec.args else next(k.value.value for k in dec.keywords if k.arg == "name")
                desc = next((k.value.value for k in dec.keywords if k.arg == "description"), None)
                args = fn.args.args
                defaults = [None] * (len(args) - len(fn.args.defaults)) + list(fn.args.defaults)
                params = []
                for a, d in zip(args, defaults):
                    if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "Depends":
                        continue
                    params.append({"name": a.arg, "annotation": ast.unparse(a.annotation) if a.annotation else None,
                                   "schema": ann_schema(a.annotation, default_none=isinstance(d, ast.Constant) and d.value is None),
                                   "required": d is None,
                                   "default": (ast.literal_eval(d) if d is not None else None)})
                out.append({"name": name, "line": fn.lineno - len(fn.decorator_list), "handler": fn.name,
                            "returns": ast.unparse(fn.returns) if fn.returns else None,
                            "returns_schema": ann_schema(fn.returns), "params": params, "description": desc,
                            "docstring": ast.get_docstring(fn)})
    return out


STUDIO_CALL_REQUEST = {
    "type": "object", "required": ["type", "from", "to", "data"],
    "description": "Studio reads keys with params.get(): unknown keys are ignored (object is open).",
    "properties": {
        "type": ref("callType"), "from": ref("address"), "to": ref("address"), "data": ref("hexData"),
        "value": ref("hexData"), "status": ref("stateStatus"),
        "transaction_hash_variant": ref("transactionHashVariant"),
        "origin_address": ref("address"), "salt_nonce": {}, "saltNonce": {},
        "sim_config": {"type": "object"}, "fees": {"type": "object"},
    },
}
STUDIO_TXID_OBJECT = {"type": "object", "anyOf": [{"required": ["txId"]}, {"required": ["tx_id"]}],
                      "properties": {"txId": ref("hash32"), "tx_id": ref("hash32"),
                                     "timestamp": {"type": "integer", "minimum": 0}}}
STUDIO_STATUS_OBJECT = {"type": "object", "required": ["status", "statusCode"],
                        "properties": {"status": ref("studioTxStatusName"), "statusCode": ref("txStatusCode")}}

# Studio param refinements: the annotation says `dict` or `str`; the code that
# reads it (endpoints.py at the pinned tag) says what goes inside.
STUDIO_PARAM_OVERRIDES = {
    ("gen_call", "params"): STUDIO_CALL_REQUEST,
    ("sim_call", "params"): STUDIO_CALL_REQUEST,
    ("sim_estimateTransactionFees", "params"): STUDIO_CALL_REQUEST,
    ("eth_call", "params"): {"type": "object"},
    ("gen_getTransactionLifecycle", "params"): STUDIO_TXID_OBJECT,
    ("gen_estimateLatestAppealCharge", "params"): STUDIO_TXID_OBJECT,
    ("gen_getTransactionStatus", "transaction_hash"): {"anyOf": [ref("hash32"), STUDIO_TXID_OBJECT]},
    ("gen_getContractSchema", "contract_address"): ref("address"),
    ("gen_getContractCode", "contract_address"): ref("address"),
    ("gen_getContractNonce", "contract_address"): ref("address"),
    ("gen_getContractSchemaForCode", "contract_code_hex"): {"type": "string", "description": "Hex of the code; a non-hex string is read as UTF-8 source."},
    ("sim_fundAccount", "account_address"): ref("address"),
    ("sim_cancelTransaction", "transaction_hash"): ref("hash32"),
    ("eth_getBalance", "account_address"): ref("address"),
    ("eth_getTransactionCount", "address"): ref("address"),
    ("eth_getTransactionByHash", "transaction_hash"): ref("hash32"),
    ("eth_getTransactionReceipt", "transaction_hash"): ref("hash32"),
    ("gen_getStudioTransactionByHash", "transaction_hash"): ref("hash32"),
    ("gen_getTransactionStatusDetails", "transaction_hash"): ref("hash32"),
    ("eth_sendRawTransaction", "signed_rollup_transaction"): ref("hexData0x"),
}

# Studio results, from the code that builds the value and the saved responses.
# Keys: method -> (schema, origin note). Methods not listed keep the schema of
# their return annotation.
def studio_results(reg):
    lifecycle = {"type": "object",
                 "required": ["storedStatus", "storedStatusCode", "projectedStatus", "projectedStatusCode", "resolutionAction",
                              "resolutionActionCode", "resolutionSource", "resolutionSourceCode", "decisionId",
                              "decisionActive", "evaluatedAt"],
                 "properties": {"storedStatus": ref("txStatusName"), "storedStatusCode": ref("txStatusCode"),
                                "projectedStatus": ref("txStatusName"), "projectedStatusCode": ref("txStatusCode"),
                                "resolutionAction": ref("resolutionActionName"), "resolutionActionCode": {"type": "integer"},
                                "resolutionSource": ref("resolutionSourceName"), "resolutionSourceCode": {"type": "integer"},
                                "decisionId": {"anyOf": [ref("decimalString"), {"type": "null"}]},
                                "decisionActive": {"type": "boolean"}, "evaluatedAt": {"type": "integer"}}}
    return {
        "ping": ({"type": "string"}, "endpoints.ping; studionet answers \"OK\""),
        "eth_chainId": (ref("hexQuantity"), "endpoints.get_chain_id"),
        "net_version": (ref("decimalString"), "endpoints.get_net_version"),
        "eth_blockNumber": (ref("hexQuantity"), "endpoints.get_block_number"),
        "eth_gasPrice": (ref("hexQuantity"), "endpoints.get_gas_price"),
        "eth_maxPriorityFeePerGas": ({"const": "0x0"}, "handler body"),
        "eth_syncing": ({"const": False}, "handler body"),
        "eth_getBalance": (ref("hexQuantity"), "endpoints.get_balance returns hex(balance); the registry annotation says int"),
        "eth_getTransactionCount": (ref("hexQuantity"), "endpoints.get_transaction_count"),
        "eth_getCode": ({"const": "0x"}, "handler body"),
        "eth_estimateGas": (ref("hexQuantity"), "endpoints.get_gas_estimate"),
        "eth_getBlockByNumber": ({"anyOf": [{"type": "object", "required": ["number", "hash", "transactions"]}, {"type": "null"}]}, "endpoints.get_block_by_number"),
        "eth_getTransactionReceipt": ({"anyOf": [{"type": "object"}, {"type": "null"}]}, "registry annotation"),
        "eth_getTransactionByHash": ({"type": "object", "required": ["hash", "status", "from_address", "to_address"]}, "endpoints.get_transaction_by_hash + studionet"),
        "gen_getStudioTransactionByHash": ({"type": "object", "required": ["tx_id", "status", "sender", "recipient"]},
                                           "transactions_processor.get_studio_transaction_by_hash renames hash->tx_id, from_address->sender, to_address->recipient; studionet"),
        "eth_sendRawTransaction": (ref("hash32"), "transaction id"),
        "sim_getFinalityWindowTime": ({"type": "integer"}, "endpoints.get_finality_window_time returns int; the registry annotation says dict"),
        "sim_setFinalityWindowTime": ({"type": "null"}, "endpoints.set_finality_window_time returns None; the registry annotation says dict"),
        "sim_countValidators": ({"type": "integer", "minimum": 0}, "registry annotation"),
        "sim_getFeeConfig": ({"type": "object", "required": ["defaultFees"]}, "endpoints.get_studio_fee_config + studionet"),
        "sim_lintContract": ({"type": "object", "required": ["results", "summary"],
                              "properties": {"results": {"type": "array"}, "summary": {"type": "object", "required": ["by_severity", "total"]}}},
                             "endpoints.sim_lint_contract + studionet"),
        "gen_getContractCode": (ref("base64"), "endpoints.get_contract_code returns the base64 string; the registry annotation says dict"),
        "gen_getContractSchema": (ref("contractSchemaStudio"), "GenVM schema output + studionet"),
        "gen_getContractSchemaForCode": (ref("contractSchemaStudio"), "GenVM schema output"),
        "gen_getContractNonce": ({"type": "integer", "minimum": 0}, "registry annotation"),
        "gen_call": ({"type": "string", "pattern": "^[0-9a-fA-F]*$",
                      "description": "Hex of the GenVM result payload without 0x and without the result-code byte (endpoints._execute_gen_call_with_admission)."},
                     "endpoints code + studionet"),
        "gen_getTransactionStatus": ({"anyOf": [ref("studioTxStatusName"), STUDIO_STATUS_OBJECT],
                                      "description": "A bare status name when called with a hash string; {status, statusCode} when called with {txId}."},
                                     "endpoints.get_transaction_status + studionet"),
        "gen_getTransactionStatusDetails": (STUDIO_STATUS_OBJECT, "endpoints + studionet"),
        "gen_getTransactionLifecycle": (lifecycle, "endpoints.get_transaction_lifecycle + studionet"),
        "gen_estimateLatestAppealCharge": ({"type": "object", "required": ["decisionId", "bond", "funding", "appealDeadline"],
                                            "properties": {k: ref("decimalString") for k in ("decisionId", "bond", "funding", "appealDeadline")}},
                                           "endpoints.estimate_latest_appeal_charge"),
        "sim_restoreSnapshot": ({"type": "boolean"}, "registry annotation"),
    }


STUDIO_ERRORS = [
    {"code": -32602, "message": "Invalid params (binding, validation, or domain error such as CanNotAppeal)"},
    {"code": -32001, "message": "Not found"},
    {"code": -32603, "message": "Internal error"},
    {"code": -32000, "message": "Application error (admin gating, hosted-mode block)"},
    {"code": -32029, "message": "Rate limit exceeded"},
]


def build_studio(extract_dir, reg, responses):
    reg_url = reg["source"]
    found = registry_methods(reg["text"])
    results = studio_results(reg)
    operator = [m for m in found if m["name"].startswith(("admin_", "dev_"))]
    methods, used = [], set()
    for m in found:
        if m in operator:
            continue
        params = []
        for p in m["params"]:
            key = (m["name"], p["name"])
            sch = STUDIO_PARAM_OVERRIDES.get(key, p["schema"])
            if key in STUDIO_PARAM_OVERRIDES:
                used.add(key)
            entry = {"name": p["name"], "required": p["required"], "schema": sch}
            if p["annotation"]:
                entry["x-python-annotation"] = p["annotation"]
            if not p["required"] and p["default"] is not None:
                entry["x-default"] = p["default"]
            params.append(entry)
        if m["name"] in results:
            rs, origin = results[m["name"]]
        else:
            rs, origin = m["returns_schema"], "registry annotation"
        group = "genlayer" if m["name"].startswith("gen_") else "simulator" if m["name"].startswith("sim_") else "ethereum-compat"
        method = {
            "name": m["name"],
            "summary": (m["description"] or m["docstring"] or "").split("\n")[0],
            "paramStructure": "either",
            "params": params,
            "result": {"name": "result", "schema": rs, "x-python-annotation": m["returns"]},
            "errors": STUDIO_ERRORS,
            "tags": [{"name": group}],
            "x-source": f"{reg_url}#L{m['line']}",
            "x-schema-origin": f"from code and live responses ({origin})",
        }
        ex = [e for e in responses["exchanges"] if e["request"]["method"] == m["name"] and "result" in e["response"]]
        method["examples"] = [{"name": f"studionet call {e['n']} ({e['at']})",
                               "params": [{"name": f"p{i}", "value": v} for i, v in enumerate(e["request"]["params"])],
                               "result": {"name": "result", "value": e["response"]["result"]}}
                              for e in ex if len(json.dumps(e["response"]["result"])) < 4000]
        methods.append(method)
    unused = sorted(set(STUDIO_PARAM_OVERRIDES) - used)
    if unused:
        raise ValueError(f"studio param overrides that matched nothing: {unused}")
    counts = {}
    for m in found:
        pfx = m["name"].split("_")[0] if "_" in m["name"] else m["name"]
        counts[pfx] = counts.get(pfx, 0) + 1
    doc = {
        "openrpc": "1.3.2",
        "info": {
            "title": "GenLayer Studio JSON-RPC (gen_*, sim_*, and Ethereum-compatible methods)",
            "version": PINS["studio"]["tag"],
            "description": ("Generated from Studio's method registry. Parameter schemas come from the Python "
                            "annotations of each handler (FastAPI Depends parameters are not user parameters); "
                            "result schemas from the code that builds the value and from saved studionet responses. "
                            "Params may be sent by position or by name. Result objects are open: they are taken "
                            "from code and samples, not from a closed field list."),
            "license": {"name": "MIT"},
            "x-source": reg_url,
            "x-registry-counts": counts,
        },
        "servers": [{"name": "studionet", "url": "https://studio.genlayer.com/api"},
                    {"name": "localnet", "url": "http://localhost:4000/api"}],
        "methods": methods,
        "components": {},
        "x-operator-only-methods": {
            "note": "Registered but not specified: admin_* need ADMIN_API_KEY (blocked in hosted mode without it, endpoints.require_admin_access); dev_* is a developer diagnostic.",
            "methods": [{"name": m["name"], "x-source": f"{reg_url}#L{m['line']}"} for m in operator],
        },
    }
    return doc


# --------------------------------------------------------------------------
# SDK call table (hand-written from the pinned sources; build checks every
# entry against data/extract/sdk-occurrences.json)
# --------------------------------------------------------------------------

A = "0x88566E608c243C5EF0Fb56208A58670F8cb4486C"   # a contract address
Z = "0x0000000000000000000000000000000000000000"   # zeroAddress default sender
TX = "0x68197c44973e4bdab14d53143ab2f7259ceb7a50428effabf3a491bdfa38f997"
DATA = "0xd8960e066d6574686f646c6765745f6a6f625f636f756e7400"
FEES = {"distribution": {"leaderTimeunitsAllocation": "100"}, "feeValue": "0"}
READ = {"type": "read", "to": A, "from": Z, "data": DATA, "transaction_hash_variant": "latest-nonfinal"}
WRITE = {"type": "write", "to": A, "from": Z, "data": DATA, "transaction_hash_variant": "latest-nonfinal"}
WRITE_FEES = dict(WRITE, fees=FEES, value="0x1")
STORAGE_HEX = "0x2320"   # toHex(code) of any source
STORAGE_B64 = "IyB7ICJEZXBlbmRzIjogInB5LWdlbmxheWVyOnRlc3QiIH0K"

# route: studio = only sent when the chain is Studio; node = only sent to a
# non-Studio node; both = sent whatever the chain; wallet = sent to the user's
# wallet provider, not to a GenLayer endpoint (listed, not checked).
SDK_CALLS = [
    # genlayer-js v2.2.0
    ("genlayer-js", "src/accounts/actions.ts", 13, "sim_fundAccount", "studio", [A, 1000], "fundAccount (localnet only)"),
    ("genlayer-js", "src/accounts/actions.ts", 41, "eth_getTransactionCount", "both", [A, "pending"], "getCurrentNonce"),
    ("genlayer-js", "src/client/client.ts", 59, "eth_chainId", "wallet", [], "assertChainMatch asks the wallet provider"),
    ("genlayer-js", "src/contracts/actions.ts", 177, "gen_getContractCode", "studio", [A], "getContractCode on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 177, "gen_getContractCode", "node", [{"address": A}], "getContractCode on a node"),
    ("genlayer-js", "src/contracts/actions.ts", 187, "gen_getContractSchema", "studio", [A], "getContractSchema on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 195, "gen_getContractCode", "node", [{"address": A}], "getContractSchema step 1 on a node"),
    ("genlayer-js", "src/contracts/actions.ts", 199, "gen_getContractSchema", "node", [{"code": STORAGE_B64}], "getContractSchema step 2 on a node"),
    ("genlayer-js", "src/contracts/actions.ts", 208, "gen_getContractSchemaForCode", "studio", [STORAGE_HEX], "getContractSchemaForCode on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 217, "gen_getContractSchema", "node", [{"code": STORAGE_B64}], "getContractSchemaForCode on a node"),
    ("genlayer-js", "src/contracts/actions.ts", 258, "gen_call", "both", [READ], "readContract"),
    ("genlayer-js", "src/contracts/actions.ts", 325, "sim_call", "studio", [WRITE_FEES], "simulateWriteContract with includeReceipt on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 325, "gen_call", "both", [WRITE_FEES], "simulateWriteContract"),
    ("genlayer-js", "src/contracts/actions.ts", 594, "sim_estimateTransactionFees", "studio", [WRITE_FEES], "estimateTransactionFees on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 607, "gen_call", "both", [WRITE_FEES], "estimateTransactionFees simulation"),
    ("genlayer-js", "src/contracts/actions.ts", 709, "gen_estimateLatestAppealCharge", "studio", [{"txId": TX}], "canAppeal on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 1603, "sim_getFeeConfig", "studio", [], "readCurrentFeePolicy on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 2368, "gen_getTransactionLifecycle", "studio", [{"txId": TX}], "_readLifecycleIdentity on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 2451, "gen_estimateLatestAppealCharge", "studio", [{"txId": TX}], "_readAppealContext on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 2548, "eth_getTransactionReceipt", "studio", [TX], "revert reason lookup on Studio"),
    ("genlayer-js", "src/contracts/actions.ts", 2593, "eth_gasPrice", "both", [], "write path, injected provider lane"),
    ("genlayer-js", "src/contracts/actions.ts", 2616, "eth_sendTransaction", "wallet", [{"from": Z, "to": A, "data": "0x"}], "write path"),
    ("genlayer-js", "src/contracts/actions.ts", 2667, "eth_gasPrice", "both", [], "deploy path, injected provider lane"),
    ("genlayer-js", "src/contracts/actions.ts", 2690, "eth_sendTransaction", "wallet", [{"from": Z, "to": A, "data": "0x"}], "deploy path"),
    ("genlayer-js", "src/contracts/actions.ts", 2786, "eth_gasPrice", "both", [], "appeal path"),
    ("genlayer-js", "src/contracts/actions.ts", 2829, "eth_gasPrice", "both", [], "transaction path"),
    ("genlayer-js", "src/contracts/actions.ts", 2858, "eth_sendTransaction", "wallet", [{"from": Z, "to": A, "data": "0x"}], "transaction path"),
    ("genlayer-js", "src/staking/actions.ts", 175, "eth_gasPrice", "both", [], "staking"),
    ("genlayer-js", "src/staking/actions.ts", 180, "eth_sendTransaction", "wallet", [{"from": Z, "to": A, "data": "0x"}], "staking"),
    ("genlayer-js", "src/transactions/actions.ts", 348, "gen_getTransactionLifecycle", "studio", [{"txId": TX, "timestamp": 1796518897}], "getTransactionLifecycle on Studio"),
    ("genlayer-js", "src/transactions/actions.ts", 584, "gen_dbg_traceTransaction", "both", [{"txID": TX, "round": 0}], "debugTraceTransaction"),
    ("genlayer-js", "src/transactions/actions.ts", 612, "personal_sign", "wallet", ["0x00", Z], "cancelTransaction signature"),
    ("genlayer-js", "src/transactions/actions.ts", 618, "sim_cancelTransaction", "studio", [TX, "0x" + "00" * 65], "cancelTransaction"),
    ("genlayer-js", "src/transactions/actions.ts", 672, "eth_estimateGas", "both", [{"from": Z, "to": A, "data": "0x", "value": "0x0"}], "estimateTransactionGas"),
    ("genlayer-js", "src/vesting/actions.ts", 176, "eth_gasPrice", "both", [], "vesting"),
    ("genlayer-js", "src/vesting/actions.ts", 181, "eth_sendTransaction", "wallet", [{"from": Z, "to": A, "data": "0x"}], "vesting"),
    ("genlayer-js", "src/wallet/connect.ts", 47, "eth_chainId", "wallet", [], "connect"),
    ("genlayer-js", "src/wallet/connect.ts", 50, "wallet_addEthereumChain", "wallet", [], "connect"),
    ("genlayer-js", "src/wallet/connect.ts", 54, "wallet_switchEthereumChain", "wallet", [], "connect"),
    ("genlayer-js", "src/wallet/connect.ts", 60, "wallet_getSnaps", "wallet", [], "connect"),
    ("genlayer-js", "src/wallet/connect.ts", 65, "wallet_requestSnaps", "wallet", [], "connect"),
    ("genlayer-js", "src/wallet/metamaskClient.ts", 26, "wallet_getSnaps", "wallet", [], "metamask"),
    # genlayer-js type declarations (GenLayerMethod union, src/types/clients.ts):
    # what the SDK tells TypeScript users they may send.
    ("genlayer-js", "src/types/clients.ts", 34, "sim_fundAccount", "declared-studio", [A, 1000], "declared"),
    ("genlayer-js", "src/types/clients.ts", 35, "eth_getTransactionByHash", "declared-studio", [TX], "declared"),
    ("genlayer-js", "src/types/clients.ts", 36, "eth_call", "declared-studio", [{"to": A, "data": "0x"}, "latest"], "declared"),
    ("genlayer-js", "src/types/clients.ts", 37, "eth_sendRawTransaction", "declared-studio", ["0x02"], "declared"),
    ("genlayer-js", "src/types/clients.ts", 38, "gen_getContractSchema", "declared-studio", [A], "declared"),
    ("genlayer-js", "src/types/clients.ts", 39, "gen_getContractSchemaForCode", "declared-studio", [STORAGE_HEX], "declared"),
    ("genlayer-js", "src/types/clients.ts", 40, "gen_getContractCode", "declared-studio", [A], "declared"),
    ("genlayer-js", "src/types/clients.ts", 41, "gen_getTransactionLifecycle", "declared-studio", [{"txId": TX, "timestamp": 1}], "declared"),
    ("genlayer-js", "src/types/clients.ts", 42, "gen_estimateLatestAppealCharge", "declared-studio", [{"txId": TX}], "declared"),
    ("genlayer-js", "src/types/clients.ts", 43, "sim_getTransactionsForAddress", "declared-studio", [A, "all"], "declared with an optional second param `filter`"),
    ("genlayer-js", "src/types/clients.ts", 44, "eth_getTransactionCount", "declared-studio", [A, "latest"], "declared"),
    ("genlayer-js", "src/types/clients.ts", 45, "eth_estimateGas", "declared-studio", [{"to": A}], "declared"),
    ("genlayer-js", "src/types/clients.ts", 46, "gen_call", "declared-studio", [READ], "declared"),
    ("genlayer-js", "src/types/clients.ts", 47, "sim_call", "declared-studio", [WRITE], "declared"),
    ("genlayer-js", "src/types/clients.ts", 48, "sim_estimateTransactionFees", "declared-studio", [WRITE_FEES], "declared"),
    ("genlayer-js", "src/types/clients.ts", 49, "sim_cancelTransaction", "declared-studio", [TX, "0x00", "k"], "declared with an optional third param adminKey"),
    ("genlayer-js", "src/types/clients.ts", 50, "sim_getFeeConfig", "declared-studio", [], "declared"),
    # genlayer-py 38dc2be
    ("genlayer-py", "genlayer_py/accounts/actions.py", 27, "sim_fundAccount", "studio", [A, 1000], "fund_account"),
    ("genlayer-py", "genlayer_py/chains/actions.py", 32, "sim_getConsensusContract", "studio", ["ConsensusMain"], "initialize_consensus_smart_contract"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 69, "gen_getContractSchema", "studio", [A], "get_contract_schema (raises off Studio)"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 87, "gen_getContractSchemaForCode", "studio", [STORAGE_HEX], "get_contract_schema_for_code (raises off Studio)"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 126, "gen_call", "both", [READ], "read_contract (not gated; reads the result as a hex string)"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 462, "gen_estimateLatestAppealCharge", "studio", [{"txId": TX}], "get_appeal_quote on Studio"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 647, "sim_call", "both", [dict(WRITE_FEES, sim_config={})], "simulate_write_contract (not gated)"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 871, "sim_getFeeConfig", "studio", [], "fee policy fallback when no fee_manager_contract"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1028, "sim_estimateTransactionFees", "both", [WRITE_FEES], "estimate_transaction_fees (not gated)"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1041, "sim_call", "both", [WRITE_FEES], "estimate_transaction_fees fallback"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1195, "eth_estimateGas", "both", [{"from": Z, "nonce": "0x0", "data": "0x", "to": A, "value": "0x0", "gasPrice": 0, "chainId": 61999}], "_prepare_transaction"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1244, "eth_getTransactionReceipt", "both", [TX], "_receipt_revert_reason"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1283, "eth_sendRawTransaction", "both", ["0x02"], "_send_transaction"),
    ("genlayer-py", "genlayer_py/contracts/actions.py", 1332, "eth_sendRawTransaction", "both", ["0x02", {}], "_send_transaction with sim_config"),
    ("genlayer-py", "genlayer_py/transactions/actions.py", 616, "eth_getTransactionByHash", "both", [TX], "get_transaction"),
    ("genlayer-py", "genlayer_py/transactions/actions.py", 669, "gen_getTransactionLifecycle", "studio", [{"txId": TX, "timestamp": 1}], "get_transaction_lifecycle on Studio"),
    ("genlayer-py", "genlayer_py/transactions/actions.py", 703, "eth_getTransactionByHash", "both", [TX], "get_transaction"),
    ("genlayer-py", "genlayer_py/transactions/actions.py", 844, "gen_dbg_traceTransaction", "both", [{"txID": TX, "round": 0}], "debug_trace_transaction"),
]
# Literal occurrences that are not request sites: a Set listing wallet methods.
SDK_NON_CALLS = {("genlayer-js", "src/client/client.ts", 86)}


def build_sdk_calls(extract_dir):
    occ = json.loads((extract_dir / "sdk-occurrences.json").read_text())
    found = {(o["sdk"], o["file"], o["line"], o["method"]) for o in occ["occurrences"]}
    table = []
    covered = set()
    for sdk, f, line, method, route, params, note in SDK_CALLS:
        # A call may span lines: the literal sits on `line` or up to 3 lines below.
        hit = next(((sdk, f, l, method) for l in range(line, line + 4) if (sdk, f, l, method) in found), None)
        if hit is None:
            raise ValueError(f"SDK table entry not found in source: {sdk} {f}:{line} {method}")
        covered.add(hit)
        table.append({"sdk": sdk, "file": f, "line": hit[2], "method": method, "route": route,
                      "params": params, "note": note})
    missing = sorted(o for o in found if o not in covered and o[:3] not in SDK_NON_CALLS)
    if missing:
        raise ValueError(f"SDK request sites missing from SDK_CALLS: {missing}")
    return {"pins": occ["pins"], "js_provider_methods": occ["js_provider_methods"],
            "routes": {"studio": "sent only when the chain is Studio (localnet/studionet)",
                       "node": "sent only to a non-Studio node",
                       "both": "sent whatever the chain",
                       "wallet": "sent to the user's wallet provider, not to a GenLayer endpoint (not checked)",
                       "declared-studio": "a GenLayerMethod type declaration in src/types/clients.ts, checked against Studio"},
            "calls": table}


def build(out):
    out = pathlib.Path(out)
    extract_dir = HERE / "data" / "extract"
    reg = json.loads((extract_dir / "studio-registry.json").read_text())
    responses = json.loads((HERE / "data" / "studionet-responses.json").read_text())
    (out / "data").mkdir(parents=True, exist_ok=True)
    node_doc, examples = build_node(extract_dir, reg)
    files = {
        SHARED: shared_schema(reg),
        "genlayer-node.openrpc.json": node_doc,
        "genlayer-studio.openrpc.json": build_studio(extract_dir, reg, responses),
        "data/node-examples.json": {"source": json.loads((extract_dir / "node-reference.json").read_text())["source"],
                                    "count": len(examples), "blocks": examples},
        "data/sdk-calls.json": build_sdk_calls(extract_dir),
    }
    for name, obj in files.items():
        (out / name).write_text(dump(obj))
    print("build: wrote", ", ".join(sorted(files)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["extract", "build", "all"])
    ap.add_argument("--src", help="directory holding docs/, studio/, js/, py/ git clones")
    ap.add_argument("--out", default=str(HERE))
    a = ap.parse_args()
    if a.stage in ("extract", "all"):
        if not a.src:
            sys.exit("extract needs --src")
        extract(a.src)
    if a.stage in ("build", "all"):
        build(a.out)


if __name__ == "__main__":
    main()
