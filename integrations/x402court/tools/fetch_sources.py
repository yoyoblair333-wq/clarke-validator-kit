#!/usr/bin/env python3
"""Save the x402 excerpts this project relies on, pinned to one commit, with SHA-256.

    git clone https://github.com/coinbase/x402 /tmp/x402src/repo          (any empty directory)
    git -C /tmp/x402src/repo checkout 0e6e8c55d86b4f14234fb6e49a4052074fb93e57
    python tools/fetch_sources.py /tmp/x402src/repo

Writes data/sources/<id>.txt (the exact lines, nothing added) and data/sources/sources.json
(repo, commit, path, line range, SHA-256 of the whole file and of the excerpt). The two web
articles were read with a fetch tool that returns quoted text, not the raw page (the proxy here
refuses a direct download); they are stored as that quoted text and labelled secondary.
tests/test_sources.py recomputes every excerpt hash.
"""
import hashlib
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
OUT = HERE / "data" / "sources"
REPO_URL = "https://github.com/coinbase/x402"
COMMIT = "0e6e8c55d86b4f14234fb6e49a4052074fb93e57"

# id -> (path in repo, first line, last line, what it supports)
EXCERPTS = {
    "x402-http-v2-headers": ("specs/transports-v2/http.md", 7, 192,
        "v2 HTTP transport: 402 + PAYMENT-REQUIRED, PAYMENT-SIGNATURE, PAYMENT-RESPONSE, all base64 JSON; error to status mapping"),
    "x402-http-v1-x-payment": ("specs/transports-v1/http.md", 44, 50,
        "v1 used the X-PAYMENT header; v2 renamed it PAYMENT-SIGNATURE"),
    "x402-v2-types": ("specs/x402-specification-v2.md", 66, 270,
        "PaymentRequired, PaymentRequirements, ResourceInfo, Extensions {info, schema}, PaymentPayload, SettlementResponse (with extensions), VerifyResponse"),
    "x402-v2-errors-security": ("specs/x402-specification-v2.md", 589, 624,
        "error codes; replay protection by EIP-3009 nonce and validity window"),
    "x402-exact-evm-eip3009": ("specs/schemes/exact/scheme_exact_evm.md", 1, 90,
        "exact scheme on EVM: EIP-3009 payload, verification and settlement via transferWithAuthorization"),
    "x402-auth-capture": ("specs/schemes/auth-capture/scheme_auth_capture.md", 1, 113,
        "auth-capture scheme: escrow flow with capture/void/refund/reclaim; refunds need server consent"),
    "x402-auth-capture-evm-operators": ("specs/schemes/auth-capture/scheme_auth_capture_evm.md", 17, 74,
        "operator types; a custom operator MAY impose arbitration out of band, not relayed or validated by the facilitator"),
    "x402-offer-receipt": ("specs/extensions/extension-offer-and-receipt.md", 1, 20,
        "offer/receipt extension lists dispute evidence as a use case"),
    "x402-offer-receipt-fields": ("specs/extensions/extension-offer-and-receipt.md", 266, 318,
        "receipt payload fields: version, network, resourceUrl, payer, issuedAt, transaction; no response-content hash"),
    "x402-python-http-constants": ("python/x402/http/constants.py", 1, 17,
        "official Python SDK header constants (identical in the PyPI wheel x402 2.30.0 used here)"),
}

WEB = {
    "news-internet-court-2026-07-10": {
        "url": "https://cryptobriefing.com/genlayer-okx-metamask-back-internet-court-a-new-ai-agent-dispute-standard/",
        "read": "2026-12-04, via a fetch tool (direct download refused by the egress proxy)",
        "supports": "Internet Court launch, backers, and the mention of x402 among existing agentic-commerce technologies",
        "text": (
            'Article dated "Fri 10 Jul 2026 · 08:02 EDT".\n'
            '"initiative is backed by companies including GenLayer Labs, Matter Labs, OKX, MetaMask, and 0G Labs."\n'
            '"27 companies across the blockchain, AI, and digital payments sectors."\n'
            '"the platform combines existing technologies for identity, payments, escrow, execution, and dispute resolution into a single framework."\n'
            "Names Coinbase's x402 as an existing technology that supports \"individual aspects of agentic commerce\"; does not explain how x402 works within Internet Court.\n"
            '"Internet Court aims to provide that missing layer through decentralized adjudication rather than traditional court systems."\n'
        ),
    },
    "news-x402-no-dispute-2026-10-28": {
        "url": "https://cryptobriefing.com/genlayer-x402-ai-agent-payment-disputes/",
        "read": "2026-12-04, via a fetch tool (direct download refused by the egress proxy)",
        "supports": "GenLayer's CEO argues x402 has no dispute mechanism; no GenLayer refund integration is described",
        "text": (
            'Article dated "Wed 28 Oct 2026 · 12:05 EDT".\n'
            "GenLayer Labs CEO Albert Castellana published a CoinDesk column arguing that the x402 payment standard has no dispute mechanism.\n"
            "Once a stablecoin payment settles onchain, there is no issuer to call and no chargeback.\n"
            "Urges x402's top members to build \"machine-native recourse\". The article contains no escrow, refund flow, code or repository from GenLayer.\n"
        ),
    },
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main(repo: str) -> int:
    head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != COMMIT:
        print(f"repo is at {head}, expected {COMMIT}")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    index = {"repo": REPO_URL, "commit": COMMIT, "excerpts": {}, "web": {}}
    for sid, (path, a, b, what) in EXCERPTS.items():
        raw = (pathlib.Path(repo) / path).read_bytes()
        lines = raw.decode("utf-8").splitlines(keepends=True)
        ex = "".join(lines[a - 1:b]).encode("utf-8")
        (OUT / f"{sid}.txt").write_bytes(ex)
        index["excerpts"][sid] = {
            "path": path, "lines": [a, b], "url": f"{REPO_URL}/blob/{COMMIT}/{path}#L{a}-L{b}",
            "file_sha256": sha(raw), "excerpt_sha256": sha(ex), "supports": what,
        }
    for sid, w in WEB.items():
        t = w["text"].encode("utf-8")
        (OUT / f"{sid}.txt").write_bytes(t)
        index["web"][sid] = {k: v for k, v in w.items() if k != "text"} | {"excerpt_sha256": sha(t), "kind": "secondary (news)"}
    (OUT / "sources.json").write_text(json.dumps(index, indent=1) + "\n")
    print(f"wrote {len(EXCERPTS)} repo excerpts and {len(WEB)} web notes to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/x402src/repo"))
