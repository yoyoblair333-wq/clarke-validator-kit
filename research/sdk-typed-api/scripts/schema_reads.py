"""M7 step 1: read-only schema reads for the 22 complete docs contracts (stdlib only; no transactions).

Usage: python3 -I scripts/schema_reads.py <kit root> <out.jsonl>
For each complete block in docs/docs-contracts-deployed/data/blocks.json, calls
gen_getContractSchemaForCode on Studionet with the block as written; if that fails and a corrected
block exists in docs/docs-contracts-deployed/corrections/, reads the corrected one. Cap: 30 requests.
"""
import base64, json, os, sys, time, urllib.request
kit, out = sys.argv[1], sys.argv[2]
RPC = "https://studio.genlayer.com/api"; CAP = 30; n = 0
D = os.path.join(kit, "docs/docs-contracts-deployed")
def call(code):
    global n
    n += 1; assert n <= CAP, "read cap reached"
    body = json.dumps({"jsonrpc": "2.0", "id": n, "method": "gen_getContractSchemaForCode",
                       "params": ["0x" + code.encode().hex()]}).encode()
    req = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "glkit-research"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read())
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "body": e.read()[:500].decode("utf8", "replace")}
blocks = [b for b in json.load(open(os.path.join(D, "data/blocks.json"))) if b["kind"] == "complete"]
with open(out, "w") as f:
    for b in blocks:
        for variant, path in (("as_written", f"blocks/{b['id']}.py"), ("corrected", f"corrections/{b['id']}.py")):
            p = os.path.join(D, path)
            if not os.path.exists(p): continue
            r = call(open(p).read())
            rec = {"block": b["id"], "variant": variant, "file": "docs/docs-contracts-deployed/" + path, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "response": r}
            f.write(json.dumps(rec) + "\n"); print(b["id"], variant, "ok" if "result" in r else ("ERR " + json.dumps(r)[:120]))
            if "result" in r: break
print("requests", n)
