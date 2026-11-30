"""Train the learner's Q-models from logged decisions.

    python -m learning.train
"""

import argparse
import json
import os
import pickle

import numpy as np

from .learner import ACTIONS, DEFAULT_DATA, DEFAULT_MODEL, FEATURE_NAMES


def load(path):
    X, A, R = [], [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            X.append(d["features"])
            A.append(d["action"])
            R.append(d["reward_bb"])
    return np.array(X, dtype=float), np.array(A), np.array(R, dtype=float)


def train(data_path=DEFAULT_DATA, model_path=DEFAULT_MODEL, min_samples=200, quiet=False):
    from sklearn.ensemble import HistGradientBoostingRegressor

    X, A, R = load(data_path)
    # clip huge swings so a few lucky all-ins don't dominate the fit
    R = np.clip(R, -100, 100)
    models, report = {}, {}
    for a in ACTIONS:
        if a == "fold":
            continue  # folding is worth exactly 0, nothing to learn
        mask = A == a
        n = int(mask.sum())
        report[a] = {"samples": n, "mean_reward_bb": round(float(R[mask].mean()), 3) if n else None}
        if n < min_samples:
            continue
        m = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05,
                                          max_leaf_nodes=31, min_samples_leaf=40,
                                          l2_regularization=1.0)
        m.fit(X[mask], R[mask])
        models[a] = m
    os.makedirs(os.path.dirname(os.path.abspath(model_path)), exist_ok=True)
    with open(model_path, "wb") as f:
        pickle.dump({"models": models, "features": FEATURE_NAMES}, f)
    if not quiet:
        print(f"Trained on {len(R)} decisions from {data_path}")
        for a, r in report.items():
            print(f"  {a:<11} samples={r['samples']:<7} avg reward={r['mean_reward_bb']} bb")
        print(f"Saved model -> {model_path}")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    a = ap.parse_args()
    train(a.data, a.model)
