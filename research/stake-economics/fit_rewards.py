"""Test the documented inflation routing on Bradbury: reward_i = flat + c * sqrt(stake_i two epochs earlier).
reward for epoch e is stake[e] - stake[e-1] (validators with a deposit or slash in that step are skipped).
Usage: python3 fit_rewards.py (numpy)"""
import json, numpy as np
d = json.load(open("data/bradbury_epochs.json")); ep = d["epochs"]; rows = d["rows"]
for i in range(2, 8):                                  # epochs 5..10
    for lag in (1, 2):
        X, Y = [], []
        for name, st, _ in rows:
            r = st[i] - st[i - 1]
            if r <= 5000 or st[i - lag] < 40000 or name == "Nodes.Guru": continue
            X.append(st[i - lag] ** 0.5); Y.append(r)
        X, Y = np.array(X), np.array(Y); A = np.vstack([np.ones_like(X), X]).T
        (a, b), *_ = np.linalg.lstsq(A, Y, rcond=None); err = np.abs(A @ np.array([a, b]) - Y) / Y
        print(f"epoch {ep[i]} lag {lag}: n={len(Y)} flat={a:8.0f} per validator ({a*len(Y)/Y.sum():.1%} of pool) max rel err={err.max():.4f}")
