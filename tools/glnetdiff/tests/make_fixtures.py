"""Write the planted-change fixture (SPEC 4.1) into tests/fixtures/planted/.

Deployment `bradbury-phase-3` is the base (A); `clarke` (B) is A plus exactly 20
planted changes and five cosmetic-only edits. Both SDK presets are small genlayer-py
and genlayer-js files. The expected 20 reports are in tests/golden/planted_expected.json.
"""
import copy
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glnetdiff.keccak import to_checksum  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "planted")


def addr(n):
    return to_checksum("0x" + ("%040x" % (0xA11CE000 + n)))


def fn(name, ins=(), outs=(), mut="view"):
    return {"type": "function", "name": name, "stateMutability": mut,
            "inputs": [{"name": "a%d" % i, "type": t, "internalType": t} for i, t in enumerate(ins)],
            "outputs": [{"name": "", "type": t, "internalType": t} for t in outs]}


def ev(name, ins=(), idx=None):
    idx = idx or [False] * len(ins)
    return {"type": "event", "name": name, "anonymous": False,
            "inputs": [{"name": "e%d" % i, "type": t, "indexed": x, "internalType": t} for i, (t, x) in enumerate(zip(ins, idx))]}


def er(name, ins=()):
    return {"type": "error", "name": name, "inputs": [{"name": "x%d" % i, "type": t, "internalType": t} for i, t in enumerate(ins)]}


BASE_ARTS = {
    "ConsensusMainWithFees": ("contracts/ConsensusMainWithFees.sol", [fn("addTransaction", ("address", "bytes"), (), "nonpayable"), ev("NewTransaction", ("bytes32",), [True])]),
    "ConsensusData": ("contracts/ConsensusData.sol", [fn("getTx", ("bytes32",), ("uint256",)), fn("count", (), ("uint256",)), ev("TxAdded", ("bytes32",), [False])]),
    "Staking": ("contracts/Staking.sol", [fn("validatorJoin", ("address",), (), "payable"), fn("epoch", (), ("uint256",)), er("NotValidator")]),
    "FeeManager": ("contracts/FeeManager.sol", [fn("calculateMinAppealBond", ("bytes32", "uint256", "uint8"), ("uint256",))]),
    "RoundsStorage": ("contracts/transactions/RoundsStorage.sol", [fn("getRound", ("bytes32",), ("uint256",)), ev("RoundSet", ("uint256",))]),
    "Appeals": ("contracts/transactions/Appeals.sol", [fn("canAppeal", ("bytes32", "uint256"), ("bool",)), fn("oldAppeal", (), (), "nonpayable"), ev("OldEvent", ("address",)), er("OldError")]),
    "OldThing": ("contracts/OldThing.sol", [fn("legacy", (), ("bool",))]),
    "AddressManager": ("contracts/AddressManager.sol", [fn("getAddress", ("string",), ("address",))]),
}
BASE_BOOK = {"AddressManager": 1, "ConsensusMain": 2, "ConsensusMainWithFees": 2, "ConsensusData": 3, "Staking": 4,
             "FeeManager": 5, "RoundsStorage": 6, "Appeals": 7, "OldThing": 8}
PARAMS_A = [("Validator minimum stake", "42,000 GEN"), ("Epoch length", "1 day")]
PARAMS_B = [("Validator minimum stake", "42,000 GEN"), ("Epoch length", "2 days")]


def write(path, obj=None, text=None, indent=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text if text is not None else json.dumps(obj, indent=indent) + "\n")


def deployment(root, name, setname, arts, book, params, indent=2, commit="a" * 40):
    write(os.path.join(root, name, "COMMIT"), text=commit + "\n")
    write(os.path.join(root, name, "testnet_deployments.json"), {"genlayerOrbitTestnet": {setname: book}}, indent=indent)
    for cname, (src, abi) in arts.items():
        write(os.path.join(root, name, "abi", src[len("contracts/"):], cname + ".json"),
              {"_format": "hh-sol-artifact-1", "contractName": cname, "sourceName": src, "abi": abi, "deployedBytecode": "0x"}, indent=indent)
    rows = "\n".join("| %s | %s |" % p for p in params)
    write(os.path.join(root, name, "README.md"), text="# %s\n\n## Parameters\n\n| Parameter | Value |\n| --- | --- |\n%s\n" % (name, rows))


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    net = os.path.join(OUT, "genlayer-networks")
    book_a = {k: addr(v) for k, v in BASE_BOOK.items()}
    deployment(net, "bradbury-phase-3", "deployment_bradbury_phase_3", BASE_ARTS, book_a, PARAMS_A, commit="a" * 40)

    arts = copy.deepcopy(BASE_ARTS)
    fm = arts["FeeManager"][1]
    fm.append(fn("newFee", ("uint256",), (), "nonpayable"))          # 1 E1 function
    fm.append(ev("FeeSet", ("uint256",)))                             # 2 E1 event
    fm.append(er("FeeTooHigh"))                                       # 3 E1 error
    ap = arts["Appeals"][1]
    ap[:] = [e for e in ap if e.get("name") not in ("oldAppeal", "OldEvent", "OldError")]  # 4-6 E2 function/event/error
    rs = arts["RoundsStorage"][1]
    rs[0] = fn("getRound", ("bytes32", "uint256"), ("uint256",))      # 7 E3 function signature
    rs[1] = ev("RoundSet", ("uint256", "address"))                    # 8 E3 event signature
    cd = arts["ConsensusData"][1]
    cd[0] = fn("getTx", ("bytes32",), ("uint256",), "nonpayable")     # 9 E4 mutability
    cd[1] = fn("count", (), ("uint64",))                              # 10 E5 outputs
    cd[2] = ev("TxAdded", ("bytes32",), [True])                       # 11 E6 indexing
    arts["NewThing"] = ("contracts/NewThing.sol", [fn("fresh", (), ("bool",))])  # 12 X1
    del arts["OldThing"]                                              # 13 X2
    # cosmetic-only edits (must produce zero reports)
    fm[0]["inputs"][0]["name"] = "renamedTxId"                        # parameter rename
    arts["Staking"][1].reverse()                                      # entry reorder
    cd[0]["inputs"][0]["internalType"] = "TxId"                       # internalType change
    book_b = dict(book_a)
    book_b["NewThing"] = addr(9)                                      # 14 B1
    del book_b["OldThing"]                                            # 15 B2
    book_b["ConsensusData"] = addr(13)                                # 16 B3
    book_b["Staking"] = addr(14)                                      # 17 B3
    book_b["RoundsStorage"] = book_b["RoundsStorage"].lower()         # address case change (cosmetic)
    deployment(net, "clarke", "deployment_clarke", arts, book_b, PARAMS_B, indent=4, commit="a" * 40)  # 18 P1; indent = reformatting
    index = {"deployments": [
        {"name": "clarke", "path": "clarke", "book": "clarke/testnet_deployments.json", "abi": "clarke/abi",
         "network": "genlayerOrbitTestnet", "set": "deployment_clarke", "addressManager": book_b["AddressManager"], "consensusCommit": "a" * 40},
        {"name": "bradbury-phase-3", "path": "bradbury-phase-3", "book": "bradbury-phase-3/testnet_deployments.json", "abi": "bradbury-phase-3/abi",
         "network": "genlayerOrbitTestnet", "set": "deployment_bradbury_phase_3", "addressManager": book_a["AddressManager"], "consensusCommit": "a" * 40}]}
    write(os.path.join(net, "index.json"), index)

    def py_preset(var, b, fee_abi, appeals_addr):
        return '''from genlayer_py.types import GenLayerChain

FEE_MANAGER_CONTRACT = {"address": "%s", "abi": %s}

%s = GenLayerChain(
    id=4221,
    rpc_urls={"default": {"http": ["https://rpc.example"]}},
    block_explorers={"default": {"name": "x", "url": "https://scan.example"}},
    consensus_main_contract={"address": "%s", "abi": %s, "bytecode": ""},
    consensus_data_contract={"address": "%s", "abi": %s},
    staking_contract={"address": "%s", "abi": %s},
    fee_manager_contract=FEE_MANAGER_CONTRACT,
    rounds_storage_contract={"address": "%s", "abi": []},
    appeals_contract={"address": "%s", "abi": [%s]},
)
''' % (b["FeeManager"], json.dumps(fee_abi), var, b["ConsensusMain"], json.dumps([BASE_ARTS["ConsensusMainWithFees"][1][0]]),
       b["ConsensusData"], json.dumps([BASE_ARTS["ConsensusData"][1][1]]) if var == "testnet_bradbury" else "[]",
       b["Staking"], json.dumps([BASE_ARTS["Staking"][1][1]]), b["RoundsStorage"], appeals_addr,
       json.dumps(BASE_ARTS["Appeals"][1][0]))

    py = os.path.join(OUT, "genlayer-py", "genlayer_py", "chains")
    fee = [BASE_ARTS["FeeManager"][1][0]]
    write(os.path.join(py, "testnet_bradbury.py"), text=py_preset("testnet_bradbury", book_a, fee, book_a["Appeals"]))
    write(os.path.join(py, "testnet_clarke.py"), text=py_preset("testnet_clarke", book_b, fee, addr(77)))  # 20 C1: appeals address not in book

    def ts_preset(var, b, extra):
        fee_abi = [BASE_ARTS["FeeManager"][1][0]] + extra
        return '''import {Address, defineChain} from "viem";
// A comment with an address-like string that is not a preset: none
export const FEE_MANAGER_CONTRACT = {
  address: "%s" as Address,
  abi: %s as const,
};

export const %s: GenLayerChain = defineChain({
  id: 0x107d,
  rpcUrls: { default: { http: ["https://rpc.example"] } },
  blockExplorers: { default: { name: "x", url: "https://scan.example" } },
  consensusMainContract: { address: "%s" as Address, abi: [], bytecode: "" },
  feeManagerContract: FEE_MANAGER_CONTRACT,
  appealsContract: { address: "%s" as Address, abi: [] },
});
''' % (b["FeeManager"], json.dumps(fee_abi, indent=2), var, b["ConsensusMain"], b["Appeals"])

    js = os.path.join(OUT, "genlayer-js@v2", "src", "chains")
    write(os.path.join(js, "testnetBradbury.ts"), text=ts_preset("testnetBradbury", book_a, []))
    write(os.path.join(js, "testnetClarke.ts"), text=ts_preset("testnetClarke", book_b, [fn("ghost", (), ("uint256",))]))  # 19 C2
    print("fixture written to", OUT)


if __name__ == "__main__":
    main()
