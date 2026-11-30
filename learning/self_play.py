"""Full learning loop: play -> record -> train -> evaluate, repeated.

    python -m learning.self_play --variant NLH --rounds 3 --hands 3000

Each round:
  1. The learner (with exploration) plays `--hands` hands vs the opponents.
  2. A model is trained on all data collected so far.
  3. The learner plays `--eval-hands` with no exploration, and we report bb/100.
"""

import argparse
import os

from bots.brains import make_brain
from learning.learner import DEFAULT_DATA, DEFAULT_MODEL, LearnerBrain
from learning.train import train
from sim import run_match


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="NLH", choices=["NLH", "PLO4", "PLO5", "PLO6"])
    ap.add_argument("--opponents", nargs="+", default=["equity"],
                    help="brains to train against, e.g. equity maniac nit station")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--hands", type=int, default=3000)
    ap.add_argument("--eval-hands", type=int, default=2000)
    ap.add_argument("--fresh", action="store_true", help="delete old data and model first")
    a = ap.parse_args()

    if a.fresh:
        for p in (DEFAULT_DATA, DEFAULT_MODEL):
            if os.path.exists(p):
                os.remove(p)

    def opponents(seed):
        return [(f"{k}_{i}", make_brain(k, time_budget=0.02, max_iters=200, seed=seed + i)
                 if k in ("equity", "maniac", "nit") else make_brain(k))
                for i, k in enumerate(a.opponents)]

    for r in range(1, a.rounds + 1):
        print(f"\n=== Round {r}: collecting {a.hands} hands ===")
        learner = LearnerBrain(epsilon=0.15, seed=r)
        run_match(a.variant, [("learner", learner)] + opponents(100 * r), a.hands, seed=r)
        print("Training...")
        train()
        print(f"Evaluating over {a.eval_hands} hands (no exploration)...")
        player = LearnerBrain(epsilon=0.0, data_path=None, seed=1000 + r)
        board = run_match(a.variant, [("learner", player)] + opponents(999), a.eval_hands, seed=1000 + r)
        for row in board:
            print(f"  {row['name']:<12} {row['bb_per_100']:+8.1f} bb/100")


if __name__ == "__main__":
    main()
