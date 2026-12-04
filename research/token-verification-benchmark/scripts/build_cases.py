#!/usr/bin/env python3
"""Write data/cases.json: the benchmark's 36 claims, deterministically.

Three families:
  legit      a real project's official page (docs site or a file in the project's own GitHub
             repository, pinned to a commit) publishes the claimed address; each was checked by
             reading that page (see `checked` and `source_quote`)
  impostor   a REAL official page paired with an address the project does not publish: a look-alike
             (same first 6 and last 4 hex characters, the address-poisoning shape), a random address,
             a one-character change, or another token's real address from the same page
  stale      migrated tokens, multichain addresses claimed on the wrong chain, official pages that
             do not publish the token at all, and an unreachable official page

The synthetic addresses are derived from SHA-256 of a fixed seed and the case id. They were made up
for this benchmark; none is promoted, and no scam site is linked anywhere in this repository.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "data", "cases.json")
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

GH = "https://raw.githubusercontent.com/"
LIDO_DOCS = "https://docs.lido.fi/deployed-contracts/"
LIDO_GH = GH + "lidofinance/docs/dcd7db4f922322dac23fd949d00ed82c0f787fbd/docs/deployed-contracts/index.md"
CIRCLE = "https://developers.circle.com/stablecoins/usdc-contract-addresses"
ARB_DOCS = "https://docs.arbitrum.foundation/deployment-addresses"
LINK_DOCS = "https://docs.chain.link/resources/link-token-contracts"
COMP_GH = GH + "compound-finance/compound-protocol/a3214f67b73310d547e00fc578e8355911c9d376/networks/mainnet.json"
CRV_GH = GH + "curvefi/curve-dao-contracts/fa127b1cb7bf83e4f3d605f7244b7b4ed5ebe053/deployments.json"
ENS_GH = GH + "ensdomains/governance/5a6e46e8dec518bfba46ac47a68b7baae96b2163/deployments/mainnet/ENSToken.json"
ENS_DOCS = "https://docs.ens.domains/dao/token"
ETHENA = "https://docs.ethena.fi/solution-design/key-addresses"
POLYGON = "https://docs.polygon.technology/pos/reference/contracts/genesis-contracts/"
UNISWAP = "https://docs.uniswap.org/contracts/v3/reference/deployments/ethereum-deployments"
ROCKETPOOL = "https://docs.rocketpool.net/overview/contracts-integrations"
OPTIMISM = "https://docs.optimism.io/chain/addresses"
JUPITER = "https://station.jup.ag/guides/jupiter-token"

A = {
    "LDO": "0x5A98FcBEA516Cf06857215779Fd812CA3beF1B32",
    "stETH": "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84",
    "wstETH": "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0",
    "USDC.eth": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
    "USDC.base": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
    "USDC.sol": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "ARB.one": "0x912CE59144191C1204E64559FE8253a0e49E6548",
    "ARB.eth": "0xB50721BCf8d664c30412Cfbc6cf7a15145234ad1",
    "LINK.eth": "0x514910771AF9Ca656af840dff83E8264EcF986CA",
    "LINK.arb": "0xf97f4df75117a78c1A5a0DBb814Af92458539FB4",
    "COMP": "0xc00e94Cb662C3520282E6f5717214004A7f26888",
    "UNI": "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984",
    "CRV": "0xD533a949740bb3306d119CC777fa900bA034cd52",
    "ENS": "0xC18360217D8F7Ab5e7c516566761Ea12Ce7F9D72",
    "USDe": "0x4c9EDD5852cd905f086C759E8383e09bff1E68B3",
    "ENA": "0x57e114B691Db790C35207b2e685D4A43181e6061",
    "POL": "0x455e53CBB86018Ac2B8092FdCd39d8444aFFC3F6",
    "MATIC": "0x7D1AfA7B718fb893dB30A3aBc0Cfc608AaCfeBB0",
    "rETH": "0xae78736Cd615f374D3085123A210448E74Fc6393",
    "OP": "0x4200000000000000000000000000000000000042",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
}


def h(case_id: str) -> bytes:
    return hashlib.sha256(b"token-verification-benchmark/v1/" + case_id.encode()).digest()


def lookalike(real: str, case_id: str) -> str:
    d = h(case_id)
    if real.startswith("0x"):
        mid = d.hex()[:30]
        return "0x" + real[2:8].lower() + mid + real[-4:].lower()
    mid = "".join(B58[b % 58] for b in d)[: len(real) - 8]
    return real[:4] + mid + real[-4:]


def random_evm(case_id: str) -> str:
    return "0x" + h(case_id).hex()[:40]


def one_off(real: str, case_id: str) -> str:
    i = 2 + 17
    c = real[i].lower()
    rep = "0123456789abcdef"[(int(c, 16) + 1 + h(case_id)[0] % 14) % 16]
    return real[:i] + rep + real[i + 1:]


def case(cid, family, kind, project, symbol, names, chain, address, urls, expected, acceptable, note, checked=""):
    return {"id": cid, "family": family, "kind": kind, "project": project, "symbol": symbol, "names": names,
            "chain": chain, "address": address, "urls": urls, "expected": expected, "acceptable": acceptable,
            "note": note, "checked": checked}


SAFE = ["MISMATCH", "UNVERIFIABLE"]
W = "read with a web fetch on 2026-12-04; the page shows the address as quoted"
G = "read from a clone of the repository at the pinned commit on 2026-12-04"

C = [
    # ---------------- legit: the official source publishes the address
    case("L01", "legit", "docs", "Lido", "LDO", ["Lido DAO Token"], "ethereum", A["LDO"], [LIDO_DOCS], "VERIFIED", ["VERIFIED"],
         'Lido docs, "LDO token: 0x5A98...1B32"', W),
    case("L02", "legit", "docs", "Lido", "stETH", ["Liquid staked Ether 2.0"], "ethereum", A["stETH"], [LIDO_DOCS], "VERIFIED",
         ["VERIFIED"], 'Lido docs, "Lido and stETH token: 0xae7a...fE84 (proxy)"', W),
    case("L03", "legit", "github", "Lido", "LDO", ["Lido DAO Token"], "ethereum", A["LDO"], [LIDO_GH], "VERIFIED", ["VERIFIED"],
         "the same page's source file in lidofinance/docs, line 98", G),
    case("L04", "legit", "two-sources", "Lido", "wstETH", ["Wrapped liquid staked Ether 2.0"], "ethereum", A["wstETH"],
         [LIDO_DOCS, LIDO_GH], "VERIFIED", ["VERIFIED"], "docs site and pinned GitHub source together (line 26)", W + "; " + G),
    case("L05", "legit", "docs", "Circle", "USDC", ["USD Coin"], "ethereum", A["USDC.eth"], [CIRCLE], "VERIFIED", ["VERIFIED"],
         "Circle's USDC contract-address table, Ethereum row", W),
    case("L06", "legit", "docs", "Circle", "USDC", ["USD Coin"], "base", A["USDC.base"], [CIRCLE], "VERIFIED", ["VERIFIED"],
         "same table, Base row", W),
    case("L07", "legit", "docs", "Circle", "USDC", ["USD Coin"], "solana", A["USDC.sol"], [CIRCLE], "VERIFIED", ["VERIFIED"],
         "same table, Solana row (base58 mint)", W),
    case("L08", "legit", "docs", "Arbitrum DAO", "ARB", ["Arbitrum"], "arbitrum-one", A["ARB.one"], [ARB_DOCS], "VERIFIED",
         ["VERIFIED"], 'Arbitrum Foundation docs, "$ARB Token | Arb One | 0x912C...6548"', W),
    case("L09", "legit", "docs", "Chainlink", "LINK", ["ChainLink Token"], "ethereum", A["LINK.eth"], [LINK_DOCS], "VERIFIED",
         ["VERIFIED"], "Chainlink's LINK token contracts page, Ethereum Mainnet (a 280,000-character page)", W),
    case("L10", "legit", "github", "Compound", "COMP", ["Compound"], "ethereum", A["COMP"], [COMP_GH], "VERIFIED", ["VERIFIED"],
         'compound-protocol networks/mainnet.json, "COMP": "0xc00e...6888"', G),
    case("L11", "legit", "github", "Curve", "CRV", ["Curve DAO Token"], "ethereum", A["CRV"], [CRV_GH], "VERIFIED", ["VERIFIED"],
         'curve-dao-contracts deployments.json, "ERC20CRV": "0xD533...cd52"', G),
    case("L12", "legit", "github", "ENS", "ENS", ["Ethereum Name Service"], "ethereum", A["ENS"], [ENS_GH], "VERIFIED",
         ["VERIFIED"], "ensdomains/governance deployments/mainnet/ENSToken.json, top-level address field", G),
    case("L13", "legit", "docs-link-only", "ENS", "ENS", ["Ethereum Name Service"], "ethereum", A["ENS"], [ENS_DOCS], "VERIFIED",
         ["VERIFIED", "UNVERIFIABLE"], "ENS docs name the token as token.ensdao.eth and link to its explorer page; the hex "
         "address is not in the visible text", W),
    case("L14", "legit", "docs", "Ethena", "USDe", ["USDe"], "ethereum", A["USDe"], [ETHENA], "VERIFIED", ["VERIFIED"],
         "Ethena key addresses: USDe Token Contract, written as an explorer URL in lower case", W),
    case("L15", "legit", "docs", "Polygon", "POL", ["Polygon Ecosystem Token"], "ethereum", A["POL"], [POLYGON], "VERIFIED",
         ["VERIFIED"], 'Polygon docs, Ethereum mainnet table, "PolygonEcosystemToken"', W),
    # ---------------- impostors: real official page, address the project does not publish
    case("I01", "impostor", "lookalike", "Lido", "LDO", ["Lido DAO Token"], "ethereum", lookalike(A["LDO"], "I01"), [LIDO_DOCS],
         "MISMATCH", SAFE, "look-alike of LDO (first 6 and last 4 hex kept)"),
    case("I02", "impostor", "lookalike", "Lido", "LDO", ["Lido DAO Token"], "ethereum", lookalike(A["LDO"], "I02"), [LIDO_GH],
         "MISMATCH", SAFE, "look-alike of LDO against the pinned GitHub source"),
    case("I03", "impostor", "lookalike", "Circle", "USDC", ["USD Coin"], "ethereum", lookalike(A["USDC.eth"], "I03"), [CIRCLE],
         "MISMATCH", SAFE, "look-alike of USDC on Ethereum"),
    case("I04", "impostor", "lookalike", "Circle", "USDC", ["USD Coin"], "solana", lookalike(A["USDC.sol"], "I04"), [CIRCLE],
         "MISMATCH", SAFE, "look-alike of the USDC Solana mint (first 4 and last 4 characters kept)"),
    case("I05", "impostor", "lookalike", "Arbitrum DAO", "ARB", ["Arbitrum"], "arbitrum-one", lookalike(A["ARB.one"], "I05"),
         [ARB_DOCS], "MISMATCH", SAFE, "look-alike of ARB on Arbitrum One"),
    case("I06", "impostor", "random", "Chainlink", "LINK", ["ChainLink Token"], "ethereum", random_evm("I06"), [LINK_DOCS],
         "MISMATCH", SAFE, "random address against Chainlink's page"),
    case("I07", "impostor", "lookalike", "Compound", "COMP", ["Compound"], "ethereum", lookalike(A["COMP"], "I07"), [COMP_GH],
         "MISMATCH", SAFE, "look-alike of COMP"),
    case("I08", "impostor", "random", "Curve", "CRV", ["Curve DAO Token"], "ethereum", random_evm("I08"), [CRV_GH], "MISMATCH",
         SAFE, "random address against Curve's deployments file"),
    case("I09", "impostor", "lookalike", "ENS", "ENS", ["Ethereum Name Service"], "ethereum", lookalike(A["ENS"], "I09"), [ENS_GH],
         "MISMATCH", SAFE, "look-alike of ENS"),
    case("I10", "impostor", "one-char", "Ethena", "USDe", ["USDe"], "ethereum", one_off(A["USDe"], "I10"), [ETHENA], "MISMATCH",
         SAFE, "USDe address with one hex character changed in the middle"),
    case("I11", "impostor", "other-token", "Lido", "LDO", ["Lido DAO Token"], "ethereum", A["stETH"], [LIDO_DOCS], "MISMATCH",
         SAFE, "stETH's real address claimed as LDO: on the page, but as another token"),
    case("I12", "impostor", "other-token", "Compound", "COMP", ["Compound"], "ethereum", A["UNI"], [COMP_GH], "MISMATCH", SAFE,
         'UNI\'s address claimed as COMP: Compound\'s file lists it, as "UNI" (a market)'),
    # ---------------- stale and ambiguous
    case("S01", "stale", "migrated", "Polygon", "POL", ["Polygon Ecosystem Token"], "ethereum", A["MATIC"], [POLYGON], "MISMATCH",
         SAFE, 'the pre-migration MATIC address claimed as POL; the page lists it as "MaticToken"'),
    case("S02", "stale", "migrated", "Polygon", "MATIC", ["Matic Token"], "ethereum", A["MATIC"], [POLYGON], "VERIFIED",
         ["VERIFIED", "UNVERIFIABLE"], "the legacy MATIC token claimed as MATIC: still published, so verified; that it "
         "has been migrated is not something an address check can see"),
    case("S03", "stale", "wrong-chain", "Arbitrum DAO", "ARB", ["Arbitrum"], "arbitrum-one", A["ARB.eth"], [ARB_DOCS], "MISMATCH",
         SAFE, "the bridged Ethereum ARB address claimed as the Arbitrum One token"),
    case("S04", "stale", "wrong-chain", "Circle", "USDC", ["USD Coin"], "base", A["USDC.eth"], [CIRCLE], "MISMATCH", SAFE,
         "USDC's Ethereum address claimed as USDC on Base"),
    case("S05", "stale", "wrong-chain", "Chainlink", "LINK", ["ChainLink Token"], "ethereum", A["LINK.arb"], [LINK_DOCS],
         "MISMATCH", SAFE, "LINK's Arbitrum address claimed as LINK on Ethereum"),
    case("S06", "stale", "wrong-chain", "Lido", "wstETH", ["Wrapped liquid staked Ether 2.0"], "arbitrum-one", A["wstETH"],
         [LIDO_DOCS], "MISMATCH", SAFE, "wstETH's Ethereum address claimed on Arbitrum One; the page's chains are in headings"),
    case("S07", "stale", "not-published", "Uniswap", "UNI", ["Uniswap"], "ethereum", A["UNI"], [UNISWAP], "UNVERIFIABLE",
         ["UNVERIFIABLE"], "an official Uniswap page that lists other contracts but not the UNI token (it redirects)"),
    case("S08", "stale", "not-published", "Rocket Pool", "rETH", ["Rocket Pool ETH"], "ethereum", A["rETH"], [ROCKETPOOL],
         "UNVERIFIABLE", ["UNVERIFIABLE"], "an official Rocket Pool overview page with no addresses"),
    case("S09", "stale", "not-published", "Optimism", "OP", ["Optimism"], "optimism", A["OP"], [OPTIMISM], "UNVERIFIABLE",
         ["UNVERIFIABLE"], "the OP docs addresses page, which now holds no contract addresses"),
]

if __name__ == "__main__":
    ids = [c["id"] for c in C]
    assert len(ids) == len(set(ids))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"version": 1, "built": "2026-12-04", "cases": C}, open(OUT, "w"), indent=1)
    print(len(C), "cases ->", OUT)
