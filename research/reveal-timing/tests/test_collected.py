import json
import shutil
import subprocess

import pytest
from eth_hash.auto import keccak

from reveal import collected as c
from reveal.inputs import HERE


def test_synthetic_null_is_not_flagged():
    r = c.analyse(c.synthetic(seed=3), n_sim=400)
    assert r["rounds_complete"] == 600
    assert r["last_revealer"]["p_mc"] > 0.05
    assert r["last_revealer"]["flagged_holm_0.05"] == 0


def test_habitual_late_revealer_is_found():
    r = c.analyse(c.synthetic(late=3, late_strength=0.5, seed=3), n_sim=400)
    assert r["last_revealer"]["p_mc"] < 0.01
    assert r["last_revealer"]["flagged_holm_0.05"] == 1


def test_copying_last_revealer_would_show():
    r = c.analyse(c.synthetic(copy_last=True, seed=3), n_sim=100)
    m = r["last_and_majority"]
    assert m["last_in_majority"] == m["contested_rounds"]
    assert m["last_in_majority"] > m["expected_if_random"] + 20
    r0 = c.analyse(c.synthetic(seed=3), n_sim=100)["last_and_majority"]
    assert abs(r0["last_in_majority"] - r0["expected_if_random"]) < 15


def test_address_array_decoding_and_rounds():
    obj = c.synthetic(n_rounds=5, seed=2)
    rounds, rot, act = c.build_rounds(obj)
    assert len(rounds) == 5 and len(act) == 5 and not rot
    for r in rounds:
        assert len(r["committee"]) == 5
        assert {x[0] for x in r["commits"]} == set(r["committee"])
        assert c.complete(r)


def test_rotation_and_withheld_reveal_are_parsed():
    tx = "0x" + "ab" * 32
    pad = "0x" + "0" * 24
    vals = ["0x" + format(i, "040x") for i in range(1, 7)]
    committee = vals[:5]
    data = "0x" + format(32, "064x") + format(5, "064x") + "".join(format(int(v, 16), "064x") for v in committee)
    logs = [[10, 0, "TransactionActivated", [tx, pad + vals[0][2:]], "0x"],
            [11, 0, "TransactionReceiptProposed", [tx], data],
            [12, 0, "TransactionLeaderRotated", [tx, pad + vals[2][2:]], "0x"]]
    for i, v in enumerate(committee):
        logs.append([13, i, "VoteCommitted", [tx, pad + v[2:]], "0x"])
    for i, v in enumerate(committee[:4]):
        logs.append([14, i, "VoteRevealed", [tx, pad + v[2:]], "0x" + format(1, "064x") + "0" * 128])
    obj = {"consensus": logs, "meta": {}, "gaps": []}
    rounds, rot, act = c.build_rounds(obj)
    assert rot[0]["new_leader"] == vals[2] and rot[0]["new_leader"] in rot[0]["committee_before"]
    w = c.withheld(rounds)
    assert w == {"rounds_with_unrevealed": 1, "unrevealed_seats": 1, "of_which_others_already_had_majority": 1}
    assert not c.complete(rounds[0])


def test_collector_topics_are_the_event_signatures():
    js = (HERE / "collector" / "collect.js").read_text()
    sigs = {"VoteCommitted(bytes32,address,bool)": "VoteCommitted",
            "VoteRevealed(bytes32,address,uint8,bool,uint8)": "VoteRevealed",
            "AllVotesCommitted(bytes32,uint8)": "AllVotesCommitted",
            "TransactionActivated(bytes32,address)": "TransactionActivated",
            "TransactionReceiptProposed(bytes32,address[])": "TransactionReceiptProposed",
            "TransactionLeaderRotated(bytes32,address)": "TransactionLeaderRotated",
            "TransactionLeaderTimeout(bytes32)": "TransactionLeaderTimeout",
            "AppealStarted(bytes32,address,uint256,address[])": "AppealStarted",
            "NewTransaction(bytes32,address,address)": "NewTransaction"}
    for sig, name in sigs.items():
        assert f"'0x{keccak(sig.encode()).hex()}': '{name}'" in js


NODE_TEST = r"""
const { collect } = require(process.argv[2]);
const logs = [];
const tx = '0x' + 'cd'.repeat(32), pad = '0x' + '0'.repeat(24);
const v = (i) => (i + 1).toString(16).padStart(40, '0');
for (let i = 0; i < 5; i++) logs.push({ address: 'c', blockNumber: '0x64', logIndex: '0x' + i.toString(16),
  topics: ['0xc5dd23f5cc17858ca1e3d0f06cbcc78820753b0dd2fea89d03d0d842192c1531', tx, pad + v(i)], data: '0x' });
for (let i = 0; i < 5; i++) logs.push({ address: 'c', blockNumber: '0x65', logIndex: '0x' + (4 - i).toString(16),
  topics: ['0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a', tx, pad + v(i)],
  data: '0x' + '1'.padStart(64, '0') + (i === 4 ? '1' : '0').padStart(64, '0') + '0'.padStart(64, '0') });
let calls = { getLogs: 0, block: 0, fail: 1 };
const fetch = async (url, o) => {
  const b = JSON.parse(o.body);
  const ok = (result) => ({ json: async () => ({ jsonrpc: '2.0', id: 1, result }) });
  if (b.method === 'eth_chainId') return ok('0x107d');
  if (b.method === 'eth_blockNumber') return ok('0x12c');
  if (b.method === 'eth_getBlockByNumber') { calls.block++; return ok({ timestamp: '0x' + (1000 + parseInt(b.params[0], 16)).toString(16) }); }
  if (b.method === 'eth_getLogs') {
    calls.getLogs++;
    const f = parseInt(b.params[0].fromBlock, 16), t = parseInt(b.params[0].toBlock, 16);
    if (calls.fail && t - f > 100) { calls.fail = 0; return { json: async () => ({ error: { message: 'range too large' } }) }; }
    const isCons = b.params[0].address === 'cons';
    return ok(isCons ? logs.filter((l) => parseInt(l.blockNumber, 16) >= f && parseInt(l.blockNumber, 16) <= t) : []);
  }
  throw new Error('unexpected method ' + b.method);
};
collect({ rpc: 'x', consensus: 'cons', staking: 'stak', fromBlock: '0', toBlock: 'latest', fetch, sleep: async () => {}, chunk: 200 })
  .then((r) => { r.calls = calls; console.log(JSON.stringify(r)); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_collector_end_to_end_against_mock_rpc(tmp_path):
    script = tmp_path / "t.js"
    script.write_text(NODE_TEST)
    out = subprocess.run(["node", str(script), str(HERE / "collector" / "collect.js")],
                         capture_output=True, text=True, check=True, timeout=60).stdout
    r = json.loads(out)
    assert r["format"] == "reveal-timing-collector/1" and r["meta"]["complete"]
    assert len(r["consensus"]) == 10 and r["errors"]          # one oversized range was retried
    assert r["block_timestamps"] == {"100": 1100, "101": 1101}
    rounds, _, _ = c.build_rounds(r)
    assert len(rounds) == 1 and c.complete(rounds[0])
    # reveal order follows log index inside the block, not the order the RPC listed them
    assert [x[0][-1] for x in rounds[0]["reveals"]] == ["5", "4", "3", "2", "1"]
    assert rounds[0]["reveals"][0][4] == 1101
