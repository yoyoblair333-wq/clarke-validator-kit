"""Regression check: the simulator must keep reproducing the observed testnet settlements.
Run: SIM=/path/to/genlayer-fee-distribution-simulator pytest -q
"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.environ.get('SIM', os.path.join(HERE, '../../../feesim/src'))


def run():
    subprocess.run([sys.executable, os.path.join(HERE, 'compare.py'), SIM, os.path.join(HERE, 'data', 'settlements.compact.json')], check=True, capture_output=True)
    return json.load(open(os.path.join(HERE, 'results', 'comparison.json')))['results']


def test_all_compared_settlements_match_except_known_idle_gap():
    r = [x for x in run() if 'match' in x]
    assert len(r) == 236
    mismatches = [x for x in r if not x['match']]
    assert all(x['scenario'] == 'all validators idle' for x in mismatches), mismatches
    assert len(mismatches) == 3


def test_invariants_hold_on_every_rebuilt_settlement():
    assert all(x['invariants'] == 'pass' for x in run() if 'match' in x)


def test_appeals_and_burns_match_exactly():
    r = [x for x in run() if 'match' in x]
    hard = [x for x in r if x['scenario'] in ('appeal (unsuccessful)', 'agree + minority burned', 'majority timeout')]
    assert len(hard) == 20 and all(x['match'] for x in hard)
