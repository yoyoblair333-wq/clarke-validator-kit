"""Static classification of Studio's integration tests for a hosted network (studionet).

python3 -I scripts/classify_integration.py STUDIO_CHECKOUT OUT.json

Reads every tests/integration/**/test_*.py and tests/common/*.py with `ast`. For each test function it
collects, transitively through functions and fixtures defined in the same files (name-based):
  - JSON-RPC method names that appear as string constants (sim_*, gen_*, eth_*, admin_*),
  - static write call sites: `.deploy(`, `.transact(`, `.deploy_contract(`, `.write_contract(`,
    `send_transaction(`, `send_raw_transaction(`, and the strings sim_fundAccount, eth_sendRawTransaction,
    sim_upgradeContractCode (each site counted once; loops and parametrisation not expanded),
  - module-level autouse fixtures, and whether the module signs with genlayer-py's `localnet` chain,
  - markers (error_handling, gasless) and whether it builds an in-process app (TestClient / FastAPI()).
It then applies the frozen rules R1-R6 from PREREG.md. Standard library only.
"""
import ast
import json
import os
import re
import sys

ADMIN = {  # require_admin_access in backend/protocol_rpc/endpoints.py at v0.123.6: blocked when VITE_IS_HOSTED=true
    "sim_clearDbTables", "sim_resetDefaultsLlmProviders", "sim_addProvider", "sim_updateProvider",
    "sim_deleteProvider", "sim_createValidator", "sim_replaceValidators", "sim_createRandomValidator",
    "sim_createRandomValidators", "sim_updateValidator", "sim_deleteValidator", "sim_deleteAllValidators",
    "sim_setFinalityWindowTime", "sim_createSnapshot", "sim_restoreSnapshot", "sim_deleteAllSnapshots",
    "sim_updateTransactionStatus", "admin_createTier", "admin_listTiers", "admin_createApiKey",
    "admin_deactivateApiKey", "admin_getApiKeyUsage", "admin_getApiKeyTransactions",
}
METHOD_RE = re.compile(r"^(sim|gen|eth|admin)_[A-Za-z]+$")
WRITE_ATTRS = {"deploy", "transact", "deploy_contract", "write_contract"}
WRITE_METHODS = {"sim_fundAccount", "eth_sendRawTransaction", "sim_upgradeContractCode"}
WRITE_FUNCS = {"send_transaction", "send_raw_transaction"}
CONDITIONAL_FIXTURES = {"setup_validators", "ensure_validators_exist", "_setup"}


class Info:
    def __init__(self):
        self.methods, self.calls, self.writes, self.inproc = set(), set(), 0, False


def scan_fn(node):
    inf = Info()
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and METHOD_RE.match(n.value):
            inf.methods.add(n.value)
            if n.value in WRITE_METHODS:
                inf.writes += 1
        elif isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Attribute):
                if f.attr in WRITE_ATTRS:
                    inf.writes += 1
                inf.calls.add(f.attr)
            elif isinstance(f, ast.Name):
                if f.id in WRITE_FUNCS:
                    inf.writes += 1
                if f.id in ("TestClient", "FastAPI"):
                    inf.inproc = True
                inf.calls.add(f.id)
    return inf


def main(root, out):
    files = []
    for d, _, fs in os.walk(os.path.join(root, "tests", "integration")):
        files += [os.path.join(d, f) for f in fs if f.endswith(".py")]
    files += [os.path.join(root, "tests", "common", f) for f in os.listdir(os.path.join(root, "tests", "common")) if f.endswith(".py")]
    defs, tests = {}, []
    for p in sorted(files):
        tree = ast.parse(open(p, encoding="utf-8").read())
        rel = os.path.relpath(p, root)
        mod_inproc = any(isinstance(n, ast.Name) and n.id in ("TestClient",) for n in ast.walk(tree))
        mod_localnet = any(isinstance(n, ast.keyword) and n.arg == "chain" and ast.unparse(n.value) == "localnet"
                           for n in ast.walk(tree))
        autouse = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and any("autouse=True" in ast.unparse(d) for d in n.decorator_list)]
        owner = {}
        for c in ast.walk(tree):
            if isinstance(c, ast.ClassDef):
                for b in c.body:
                    owner[id(b)] = c.name
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inf = scan_fn(node)
                if not node.name.startswith("test_"):
                    # helpers and fixtures; skip names that shadow SDK methods
                    if node.name not in WRITE_ATTRS:
                        prev = defs.get(node.name)
                        defs[node.name] = inf if prev is None else merge(prev, inf)
                elif os.path.basename(p).startswith("test_"):
                    marks = set()
                    for dec in node.decorator_list:
                        s = ast.unparse(dec)
                        m = re.match(r"pytest\.mark\.(\w+)", s)
                        if m:
                            marks.add(m.group(1))
                    for n in tree.body:  # module-level pytestmark
                        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "pytestmark" for t in n.targets):
                            marks |= set(re.findall(r"pytest\.mark\.(\w+)", ast.unparse(n.value)))
                    args = [a.arg for a in node.args.args]
                    tests.append(dict(file=rel, name=node.name, marks=sorted(marks), fixtures=args + autouse,
                                      info=inf, mod_inproc=mod_inproc, mod_localnet=mod_localnet,
                                      in_class=owner.get(id(node))))
    rows = []
    for t in tests:
        inf = t["info"]
        methods, writes, inproc = set(inf.methods), inf.writes, inf.inproc or t["mod_inproc"]
        cond_methods = set()
        seen, stack = set(), list(inf.calls) + t["fixtures"]
        while stack:
            c = stack.pop()
            if c in seen or c not in defs:
                continue
            seen.add(c)
            d = defs[c]
            if c in CONDITIONAL_FIXTURES:
                # these fixtures call admin methods only when the network has fewer than 5 validators
                # (or when TEST_WITH_MOCK_LLMS=true); their other methods are reads
                cond_methods |= d.methods & ADMIN
                methods |= d.methods - ADMIN
            else:
                methods |= d.methods
                writes += d.writes
            inproc = inproc or d.inproc
            stack += list(d.calls)
        admin = sorted(methods & ADMIN)
        cond_admin = sorted(cond_methods - set(admin))
        if t["file"].endswith("test_validators.py"):
            cat = "R2_admin"
        elif set(t["marks"]) & {"error_handling", "gasless"}:
            cat = "R1_deselected_by_ci_markers"
        elif inproc and not (methods - {"eth_chainId"}) and writes == 0:
            cat = "R3_in_process"
        elif admin:
            cat = "R2_admin"
        elif writes == 0:
            cat = "R4_read_only"
        else:
            cat = "R5_writes"
        node_id = "::".join([t["file"]] + ([t["in_class"]] if t["in_class"] else []) + [t["name"]])
        rows.append(dict(id=node_id, file=t["file"], test=t["name"], marks=t["marks"],
                         methods=sorted(methods), admin=admin, conditional_admin=cond_admin,
                         static_write_sites=writes, in_process=inproc,
                         signs_with_localnet_chain=t["mod_localnet"], category=cat))
    json.dump(rows, open(out, "w"), indent=1)
    from collections import Counter
    print(len(rows), "tests", dict(Counter(r["category"] for r in rows)))


def merge(a, b):
    a.methods |= b.methods
    a.calls |= b.calls
    a.writes = max(a.writes, b.writes)
    a.inproc = a.inproc or b.inproc
    return a


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
