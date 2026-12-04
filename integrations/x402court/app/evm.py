"""Local anvil helpers: anvil's public dev accounts, Foundry artifacts, deploy, transact, and
decoding custom-error reverts. Local test chain only (chain id 31337); no real funds."""
import json
import pathlib

from eth_account import Account
from eth_utils import keccak
from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "evm" / "out"
# anvil's documented public development mnemonic: every account it derives is public knowledge.
ANVIL_MNEMONIC = "test test test test test test test test test test test junk"
ROLES = {"owner": 0, "relayer_1": 1, "relayer_2": 2, "relayer_3": 3, "buyer": 4, "seller": 5, "facilitator": 6}

Account.enable_unaudited_hdwallet_features()


def dev_account(role_or_index):
    i = ROLES[role_or_index] if isinstance(role_or_index, str) else int(role_or_index)
    return Account.from_mnemonic(ANVIL_MNEMONIC, account_path=f"m/44'/60'/0'/0/{i}")


def connect(rpc: str) -> Web3:
    w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
    if w3.eth.chain_id != 31337:
        raise RuntimeError(f"refusing to run: chain id {w3.eth.chain_id} is not anvil's 31337")
    return w3


def artifact(name: str) -> dict:
    return json.loads((OUT / f"{name}.sol" / f"{name}.json").read_text())


def contract(w3: Web3, name: str, address: str):
    return w3.eth.contract(address=Web3.to_checksum_address(address), abi=artifact(name)["abi"])


def _sign_send(w3: Web3, acct, tx: dict) -> dict:
    tx.setdefault("from", acct.address)
    tx.setdefault("nonce", w3.eth.get_transaction_count(acct.address, "pending"))
    tx.setdefault("chainId", 31337)
    tx.setdefault("gas", int(w3.eth.estimate_gas(tx) * 1.3) + 20_000)
    tx.setdefault("maxFeePerGas", w3.eth.gas_price * 2 + 1)
    tx.setdefault("maxPriorityFeePerGas", 1)
    signed = acct.sign_transaction(tx)
    h = w3.eth.send_raw_transaction(signed.raw_transaction)
    r = w3.eth.wait_for_transaction_receipt(h, timeout=60)
    if r["status"] != 1:
        raise RuntimeError(f"transaction {h.hex()} reverted")
    return r


def deploy(w3: Web3, name: str, args: list, acct):
    a = artifact(name)
    c = w3.eth.contract(abi=a["abi"], bytecode=a["bytecode"]["object"])
    tx = c.constructor(*args).build_transaction({"from": acct.address})
    r = _sign_send(w3, acct, {"data": tx["data"], "from": acct.address})
    return w3.eth.contract(address=r["contractAddress"], abi=a["abi"]), r


def transact(w3: Web3, fn, acct) -> dict:
    """Send a contract call from `acct`; returns the receipt. Reverts raise ContractCustomError
    (decode with revert_name)."""
    tx = fn.build_transaction({"from": acct.address, "nonce": w3.eth.get_transaction_count(acct.address, "pending")})
    return _sign_send(w3, acct, {k: tx[k] for k in ("to", "data", "from", "nonce")} | {"value": tx.get("value", 0)})


def error_selectors(*names: str) -> dict:
    out = {}
    for n in names:
        for e in artifact(n)["abi"]:
            if e.get("type") == "error":
                sig = f"{e['name']}({','.join(i['type'] for i in e['inputs'])})"
                out["0x" + keccak(text=sig)[:4].hex()] = (e["name"], [i["type"] for i in e["inputs"]])
    return out


def revert_name(exc: Exception, names=("X402RefundEscrow", "VerdictInbox", "MockStable3009")) -> str:
    """Custom-error name (with decoded arguments) of a reverted call, e.g. VerdictNotFinal(0x..)."""
    data = None
    if isinstance(exc, ContractCustomError):
        data = exc.data if isinstance(exc.data, str) else (exc.args[1] if len(exc.args) > 1 else exc.args[0])
    elif isinstance(exc, ContractLogicError):
        data = getattr(exc, "data", None)
    if not isinstance(data, str) or not data.startswith("0x"):
        return type(exc).__name__ + ": " + str(exc)[:160]
    sels = error_selectors(*names)
    sel = data[:10]
    if sel not in sels:
        return "revert " + data[:74]
    from eth_abi import decode
    name, types = sels[sel]
    args = decode(types, bytes.fromhex(data[10:])) if types else ()
    shown = ["0x" + a.hex() if isinstance(a, bytes) else str(a) for a in args]
    return f"{name}({', '.join(shown)})"


def call_reverts(fn, acct) -> str:
    """Simulate a call (eth_call from `acct`); return the revert name, or "" if it would succeed."""
    try:
        fn.call({"from": acct.address})
        return ""
    except (ContractCustomError, ContractLogicError) as e:
        return revert_name(e)
