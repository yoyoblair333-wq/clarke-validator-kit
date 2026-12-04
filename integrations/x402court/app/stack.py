"""Deploys the EVM side on a local anvil chain: the mock EIP-3009 token, Verdict Relay's
VerdictInbox (copied unchanged from integrations/verdict-relay) and X402RefundEscrow."""
import hashlib

from . import evm

PRICE = 250_000          # x402 `amount`: 0.25 tUSD at 6 decimals; test token units, no value
TOKEN_NAME = "Test Stable"
TOKEN_VERSION = "1"
GL_CHAIN_ID = 61999      # GenLayer studionet
METHOD = "judge"


def deploy(w3, gl_contract: str, spec: bytes, dispute_window=600, verdict_window=3600, bind_grace=300,
           confirmation_delay=120, challenge_window=60, skew=60) -> dict:
    owner, seller, buyer = evm.dev_account("owner"), evm.dev_account("seller"), evm.dev_account("buyer")
    relayers = [evm.dev_account(f"relayer_{i}") for i in (1, 2, 3)]
    tok, r1 = evm.deploy(w3, "MockStable3009", [TOKEN_NAME], owner)
    inbox, r2 = evm.deploy(w3, "VerdictInbox", [owner.address, [r.address for r in relayers], 2,
                                                confirmation_delay, challenge_window, skew], owner)
    spec_hash = hashlib.sha256(spec).digest()
    esc, r3 = evm.deploy(w3, "X402RefundEscrow", [tok.address, seller.address, PRICE, spec_hash, dispute_window,
                                                  verdict_window, bind_grace, inbox.address, GL_CHAIN_ID,
                                                  w3.to_checksum_address(gl_contract), METHOD], owner)
    evm.transact(w3, tok.functions.mint(buyer.address, 100 * PRICE), owner)
    return {
        "token": tok.address, "inbox": inbox.address, "escrow": esc.address,
        "seller": seller.address, "buyer": buyer.address, "relayers": [r.address for r in relayers],
        "threshold": 2, "price": PRICE, "spec_sha256": spec_hash.hex(), "gl_contract": gl_contract,
        "windows": {"dispute": dispute_window, "verdict": verdict_window, "bind_grace": bind_grace,
                    "confirmation_delay": confirmation_delay, "challenge_window": challenge_window},
        "deploy_txs": {"token": r1["transactionHash"].hex(), "inbox": r2["transactionHash"].hex(), "escrow": r3["transactionHash"].hex()},
    }
