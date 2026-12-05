"""The Bradbury-like stake snapshot (data/sources/bradbury_stake_epoch9.json) and its weights."""
import json
import os

from .core import pq_weight

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "sources", "bradbury_stake_epoch9.json")
WEI = 10 ** 18


def load():
    d = json.load(open(PATH))
    vs = d["validators"]
    stakes = {v["id"]: v["self_stake_gen"] * WEI for v in vs}
    sqrt_w = {i: pq_weight(s, 0) for i, s in stakes.items()}
    linear_w = {i: s for i, s in stakes.items()}            # control: weight proportional to stake
    return d, stakes, sqrt_w, linear_w
