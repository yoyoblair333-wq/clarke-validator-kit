"""The collector page and the round-level analysis of its files.

No chain data are needed: a synthetic collector file is generated from the selection model
(using the real validators' addresses and stakes) and run through jury.collected, and the
page's JavaScript is run in Node against a mocked RPC."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from jury import collected as C
from jury import fairness as F
from jury.inputs import HERE, epoch_data, registry
from jury.sampling import draw_committees

JS = HERE / "collector" / "collect.js"


def _word(x: int) -> str:
    return f"{x:064x}"


def _addr_word(a: str) -> str:
    return a.lower().replace("0x", "").rjust(64, "0")


def enc_array(addrs, head_words=()):
    head = list(head_words)
    off = 32 * (len(head) + 1)
    return "0x" + "".join(head) + _word(off) + _word(len(addrs)) + "".join(_addr_word(a) for a in addrs)


def synth(tmp: Path, rng, bias_id=None, bias=1.0, appeal_rate=0.02):
    ed, reg = epoch_data(), registry()
    addr = {reg.anon[n]: reg.wallet[n].lower() for n in reg.names}
    models = F.build(ed)
    cons, stak, block = [], [], 10_000
    for m in models:
        stak.append([block, 0, "EpochAdvance", [], "0x" + _word(m.epoch)])
        block += 1
        w = m.weight.copy()
        if bias_id is not None:
            w[[ed.ids[i] == bias_id for i in m.pool]] *= bias
        for c in draw_committees(w, 5, m.proposals, rng):
            tx = "0x" + rng.bytes(32).hex()
            com = [addr[ed.ids[m.pool[i]]] for i in c]
            lead = com[rng.integers(5)]
            cons.append([block, 0, "TransactionActivated", [tx, "0x" + _addr_word(lead)], "0x"])
            cons.append([block, 1, "TransactionReceiptProposed", [tx], enc_array(com)])
            if rng.random() < appeal_rate:
                ex = np.zeros(len(w), bool)
                ex[c] = True
                ap = draw_committees(m.weight, 7, 1, rng, exclude_mask=ex)[0]
                cons.append([block, 2, "AppealStarted", [tx, "0x" + _addr_word("0x" + "ab" * 20)],
                             enc_array([addr[ed.ids[m.pool[i]]] for i in ap], [_word(4200)])])
            block += 1
    doc = {"format": C.FORMAT, "meta": {"from_block": 10_000, "to_block": block, "complete": True,
                                        "chain_id_reported": 4221, "consensus": "0x0", "staking": "0x0"},
           "errors": [], "gaps": [], "consensus": cons, "staking": stak}
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "synthetic.json").write_text(json.dumps(doc))
    return ed, reg


def test_decoders():
    a = ["0x" + "11" * 20, "0x" + "22" * 20]
    assert C.decode_address_array(enc_array(a), 0) == a
    assert C.decode_address_array(enc_array(a, [_word(7)]), 1) == a
    assert C.decode_uint("0x" + _word(4221), 0) == 4221


def test_no_files_means_clear_status(tmp_path):
    ed, reg = epoch_data(), registry()
    r = C.run(ed, reg, np.random.default_rng(0), directory=tmp_path)
    assert r["status"] == "no collected data"


def test_synthetic_model_data_pass(tmp_path):
    rng = np.random.default_rng(10)
    ed, reg = synth(tmp_path, rng)
    r = C.run(ed, reg, np.random.default_rng(11), directory=tmp_path, reps=300)
    assert r["status"] == "ok" and r["complete"]
    assert r["epochs_tested"] == [4, 5, 6, 7, 8, 9, 10]
    assert r["leader_in_committee_share"] == 1.0
    assert r["unknown_addresses"] == 0
    assert r["appeal_seats_overlapping_earlier_rounds"] == 0
    for role in ("seats", "leaders", "members_excluding_leader"):
        assert r[role]["flagged_holm_0.05"] == 0
    assert abs(r["leader_given_seat"]["rate"] - 0.2) < 0.01
    assert r["appeal_test"]["appeals_tested"] > 20
    assert r["appeal_test"]["p_mc"] > 0.001


def test_synthetic_bias_is_caught(tmp_path):
    rng = np.random.default_rng(12)
    ed, reg = synth(tmp_path, rng, bias_id="V20", bias=1.7, appeal_rate=0)
    r = C.run(ed, reg, np.random.default_rng(13), directory=tmp_path, reps=200)
    assert r["seats"]["flagged_holm_0.05"] >= 1


def test_collector_topics_are_the_abi_signatures():
    keccak = pytest.importorskip("eth_hash.auto").keccak
    src = JS.read_text()
    sigs = {
        "TransactionActivated": "TransactionActivated(bytes32,address)",
        "TransactionReceiptProposed": "TransactionReceiptProposed(bytes32,address[])",
        "AppealStarted": "AppealStarted(bytes32,address,uint256,address[])",
        "TransactionLeaderRotated": "TransactionLeaderRotated(bytes32,address)",
        "NewTransaction": "NewTransaction(bytes32,address,address)",
        "EpochAdvance": "EpochAdvance(uint256)",
        "ValidatorPrime": "ValidatorPrime(address,uint256,uint256,uint256,uint256,uint256)",
        "ValidatorDeposit": "ValidatorDeposit(address,uint256)",
        "ValidatorSlash": "ValidatorSlash(address,uint256,uint256,uint256)",
    }
    for name, sig in sigs.items():
        topic = "0x" + keccak(sig.encode()).hex()
        assert re.search(rf"'{topic}': '{name}'", src), name


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_collector_js_against_mocked_rpc():
    script = r"""
    const c = require(process.argv[1]);
    const logs = [];
    const fetchMock = async (url, opt) => {
      const body = JSON.parse(opt.body);
      let result;
      if (body.method === 'eth_chainId') result = '0x107d';
      else if (body.method === 'eth_blockNumber') result = '0x' + (1200).toString(16);
      else {
        const f = body.params[0];
        const from = parseInt(f.fromBlock, 16), to = parseInt(f.toBlock, 16);
        if (to - from > 100 && !global.failedOnce) { global.failedOnce = true; return { json: async () => ({ error: { message: 'range too large' } }) }; }
        result = [];
        for (let b = from; b <= to; b += 100) result.push({ blockNumber: '0x' + b.toString(16), logIndex: '0x0',
          topics: [f.topics[0][0], '0x' + 'aa'.repeat(32)], data: '0x', address: f.address });
      }
      return { json: async () => ({ jsonrpc: '2.0', id: 1, result }) };
    };
    c.collect({ fetch: fetchMock, fromBlock: 1000, toBlock: 'latest', chunk: 400, pauseMs: 0, sleep: async () => {} })
      .then((r) => { console.log(JSON.stringify({ fmt: r.format, n: r.consensus.length, s: r.staking.length,
        complete: r.meta.complete, errors: r.errors.length, chain: r.meta.chain_id_reported, first: r.consensus[0] })); });
    """
    out = subprocess.run(["node", "-e", script, str(JS)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["fmt"] == "jury-fairness-collector/1"
    assert r["n"] == 3 and r["s"] == 3          # blocks 1000, 1100, 1200 per contract
    assert r["complete"] and r["errors"] == 1 and r["chain"] == 4221
    assert r["first"][2] == "TransactionActivated"
