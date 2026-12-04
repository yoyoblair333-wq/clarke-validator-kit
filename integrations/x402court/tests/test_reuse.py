"""Reuse is by copy or by import, never by rewrite: the copied Solidity is byte-identical to
verdict-relay's, glshield is inlined unchanged, and the verdict string the court returns hashes
the way verdict-relay's relayer and the escrow both expect."""
import hashlib
import json
import shutil
import subprocess

import pytest

from conftest import ROOT

VR = ROOT.parent / "verdict-relay"


@pytest.mark.parametrize("ours,theirs", [("evm/src/VerdictInbox.sol", "evm/src/VerdictInbox.sol"),
                                         ("evm/test/utils/Base.sol", "evm/test/utils/Base.sol")])
def test_copies_are_byte_identical(ours, theirs):
    assert hashlib.sha256((ROOT / ours).read_bytes()).hexdigest() == hashlib.sha256((VR / theirs).read_bytes()).hexdigest()


def test_glshield_inlined_unchanged():
    built = (ROOT / "contracts" / "refund_court.py").read_text()
    assert (ROOT.parent / "glshield" / "glshield.py").read_text().strip() in built
    assert (ROOT / "src" / "courtlib.py").read_text().strip() in built


@pytest.mark.skipif(not shutil.which("node") or not (VR / "relayer" / "node_modules").exists(), reason="node or relayer deps missing")
def test_relayer_canonical_result_matches_escrow_expectation():
    claim = "7f53b8c5629b1abfc81868fae5382734303cb46455347b24acf564ebe759182c"
    js = ("import { makeVerdict } from './src/verdict.ts';"
          "const a = makeVerdict({glChainId: 61999, glContract: '0x" + "11" * 20 + "', txId: '0x" + "22" * 32 + "', method: 'judge',"
          " value: '" + claim + ":refund', finalizedAt: 1});"
          "console.log(JSON.stringify({hash: a.verdict.resultHash, bytes: a.result}));")
    p = subprocess.run(["node", "--input-type=module", "-e", js], cwd=VR / "relayer", capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    want = (claim + ":refund").encode()
    assert out["bytes"] == "0x" + want.hex()
    from eth_utils import keccak
    assert out["hash"] == "0x" + keccak(want).hex()   # = keccak256(abi.encodePacked(claimText, ":refund")) in the escrow
