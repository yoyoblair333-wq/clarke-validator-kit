#!/usr/bin/env python3
"""Read tokenomics constants out of the Clarke Hardhat artifacts, offline.

Usage: python3 scripts/read_bytecode.py /path/to/genlayer-networks

1. Copies the deployedBytecode of the four artifacts used here to data/bytecode/*.hex, with
   the artifact's sha256 and path in data/bytecode/provenance.json.
2. Runs every zero-argument getter whose name is in CONSTANT_GETTERS on that bytecode with
   scripts/minievm.py, with no storage (a getter that reads storage aborts and is listed as
   "storage-backed").
3. Lists the storage-backed tokenomics getters with their ABI file:line, so a later on-chain
   read knows what to call.
4. Runs StakingInflation.epochInflation(e) for e = 0..3649. The function reads two storage
   words. The second one is the word returned by inflationReductionFactor(), and the result is
   divided by it. It is set to 1 here (curve value with no reduction); the first word is set to 0.
   The probes recorded in the output show what changes when those words change.

No network access, no RPC, no transactions.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from keccak import keccak256  # noqa: E402
from minievm import Abort, load_code, run  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "data")
ARTIFACTS = {
    "Staking": "clarke/abi/Staking.sol/Staking.json",
    "StakingInflation": "clarke/abi/staking/StakingInflation.sol/StakingInflation.json",
    "StakingConfig": "clarke/abi/staking/StakingConfig.sol/StakingConfig.json",
    "Slash": "clarke/abi/Slash.sol/Slash.json",
}
CONSTANT_GETTERS = {
    "Staking": ["INFLATION_BASE", "INFLATION_INITIAL", "INFLATION_FINAL", "INFLATION_MID",
                "INFLATION_STEEPNESS", "INFLATION_STAKER_BPS", "INFLATION_VALIDATOR_BPS",
                "INFLATION_DEVELOPER_BPS", "INFLATION_DEEPTHOUGHT_BPS",
                "DEFAULT_VALIDATOR_MIN_STAKE", "DEFAULT_DELEGATOR_MIN_STAKE",
                "SLASH_CALLER_INCENTIVE_BPS"],
    "StakingConfig": ["MAX_SAFE_VALIDATORS", "VALIDATOR_UNBONDING_PERIOD", "DELEGATOR_UNBONDING_PERIOD"],
    "Slash": ["PRECISION"],
}
# storage-backed getters of interest: (artifact json relative path, getter name)
STORAGE_GETTERS = [
    ("clarke/abi/staking/StakingInflation.sol/StakingInflation.json", n) for n in
    ["inflationReductionFactor", "inflationSupply", "burnThreshold", "burning", "incentivePercentage",
     "burnedDevInflationSurplus", "inflationEpoch", "epochInflation"]
] + [
    ("clarke/abi/staking/StakingConfig.sol/StakingConfig.json", n) for n in
    ["validatorMinStake", "delegatorMinStake", "daoFeeBps", "epochMinDuration", "epochZeroMinDuration",
     "reductionFactor", "VALIDATOR_UNBONDING_PERIOD", "DELEGATOR_UNBONDING_PERIOD"]
] + [
    ("clarke/abi/Slash.sol/Slash.json", n) for n in ["slashPercentages", "maxSlashPercentagePerEpoch", "delayInEpochs"]
] + [
    ("clarke/abi/transactions/Idleness.sol/Idleness.json", n) for n in ["strikesMax", "banPeriod"]
] + [
    ("clarke/abi/NFTMinter.sol/NFTMinter.json", n) for n in ["developerFeeBps", "pendingSurplusForBurn"]
]
N_EPOCHS = 3650


def sel(sig):
    return keccak256(sig.encode())[:4]


def abi_line(path, name):
    lines = open(path, encoding="utf-8").read().split("\n")
    for i, line in enumerate(lines):
        # a function entry is "name" followed directly by its "outputs" list
        if line.strip() == '"name": "%s",' % name and lines[i + 1].strip().startswith('"outputs"'):
            return i + 1
    return None


def main(repo):
    os.makedirs(os.path.join(OUT, "bytecode"), exist_ok=True)
    prov, code = {}, {}
    for name, rel in ARTIFACTS.items():
        p = os.path.join(repo, rel)
        raw = open(p, "rb").read()
        art = json.loads(raw)
        bc = art["deployedBytecode"]
        open(os.path.join(OUT, "bytecode", name + ".hex"), "w").write(bc + "\n")
        prov[name] = {"artifact": "genlayer-networks/" + rel, "artifact_sha256": hashlib.sha256(raw).hexdigest(),
                      "deployedBytecode_sha256": hashlib.sha256(bc.encode()).hexdigest(),
                      "deployedLinkReferences": art.get("deployedLinkReferences", {})}
        code[name] = load_code(bc)
    json.dump(prov, open(os.path.join(OUT, "bytecode", "provenance.json"), "w"), indent=1)

    consts = []
    for cname, names in CONSTANT_GETTERS.items():
        art = json.load(open(os.path.join(repo, ARTIFACTS[cname])))
        abi = {e["name"]: e for e in art["abi"] if e.get("type") == "function"}
        for n in names:
            e = abi[n]
            rec = {"contract": cname, "getter": n, "selector": sel(n + "()").hex(),
                   "abi_line": "genlayer-networks/%s:%s" % (ARTIFACTS[cname], abi_line(os.path.join(repo, ARTIFACTS[cname]), n)),
                   "type": e["outputs"][0]["type"]}
            try:
                out = run(code[cname], sel(n + "()"))
                v = int.from_bytes(out, "big")
                if rec["type"].startswith("int") and v >> 255:
                    v -= 1 << 256
                rec["value"] = str(v)
                rec["read"] = "constant in bytecode"
            except Abort as ex:
                rec["value"] = None
                rec["read"] = "storage-backed (%s)" % ex
            consts.append(rec)

    storage = []
    for rel, n in STORAGE_GETTERS:
        art = json.load(open(os.path.join(repo, rel)))
        e = [x for x in art["abi"] if x.get("type") == "function" and x["name"] == n][0]
        storage.append({"getter": n, "abi_line": "genlayer-networks/%s:%s" % (rel, abi_line(os.path.join(repo, rel), n)),
                        "inputs": [i["type"] for i in e["inputs"]], "outputs": [o["type"] for o in e["outputs"]],
                        "value_in_repo": None})

    si = code["StakingInflation"]
    log = []
    run(si, sel("inflationReductionFactor()"), storage={}, sload_log=log)
    slot_rf = log[-1]
    log2 = []
    try:
        run(si, sel("epochInflation(uint256)") + (10).to_bytes(32, "big"), storage={}, sload_log=log2)
    except Abort:
        pass
    other = [k for k in log2 if k != slot_rf]
    slot_a = other[0]
    ei = sel("epochInflation(uint256)")

    def EI(e, st):
        return int.from_bytes(run(si, ei + e.to_bytes(32, "big"), storage=dict(st)), "big")

    base = {slot_a: 0, slot_rf: 1}
    series = [str(EI(e, base)) for e in range(N_EPOCHS)]
    probes = {
        "slot_reduction_factor": hex(slot_rf),
        "slot_other": hex(slot_a),
        "inflationReductionFactor_returns_slot_value_7": int.from_bytes(run(si, sel("inflationReductionFactor()"), storage={slot_rf: 7}), "big") == 7,
        "epoch10_rf1": str(EI(10, base)),
        "epoch10_rf2": str(EI(10, {slot_a: 0, slot_rf: 2})),
        "epoch10_rf1e18": str(EI(10, {slot_a: 0, slot_rf: 10 ** 18})),
        "epoch10_otherslot1_rf1": str(EI(10, {slot_a: 1, slot_rf: 1})),
    }
    try:
        EI(10, {slot_a: 0, slot_rf: 0})
        probes["epoch10_rf0"] = "returned"
    except Abort as ex:
        probes["epoch10_rf0"] = "abort: " + str(ex)
    json.dump({"constants": consts, "storage_backed": storage}, open(os.path.join(OUT, "clarke_constants.json"), "w"), indent=1)
    json.dump({"function": "StakingInflation.epochInflation(uint256)", "storage": "reduction-factor word = 1, other word = 0",
               "unit": "wei (1e-18 GEN)", "epochs": "0..%d" % (N_EPOCHS - 1), "values": series, "probes": probes},
              open(os.path.join(OUT, "epoch_inflation_bytecode.json"), "w"), indent=0)
    print("constants:", sum(1 for c in consts if c["value"] is not None), "of", len(consts), "read; epochs:", len(series))
    print(json.dumps(probes, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tok52/genlayer-networks")
