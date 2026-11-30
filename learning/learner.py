"""The machine-learning bot (your original idea, made workable).

How it learns
-------------
1. For every decision it records a feature vector (equity, pot odds, street,
   stack sizes, position...) and the action it chose.
2. When the hand ends, each decision gets a reward:
       reward = (chips at end of hand - chips right before that decision) / big blind
   Folding therefore scores exactly 0. That avoids the trap of punishing a fold
   for chips that were already in the pot.
3. `learning/train.py` fits one regression model per action that predicts its
   average reward ("Q-value") from the features.
4. When playing, the bot picks the action with the highest predicted reward,
   and explores a random action `epsilon` of the time so it keeps learning.

Until a model exists it copies the EquityBrain (a "teacher") plus exploration,
so the first data set is already reasonable.

Note: learning from "only hands we won" (as the client's code does) is biased:
it teaches the bot that whatever happened in lucky hands was good. Using the
reward of every hand, wins and losses, is what averages the luck out.
"""

from __future__ import annotations

import json
import os
import pickle
import random

import numpy as np

from bots.brains import Brain, EquityBrain, is_last_to_act, opponent_aggression, raise_to_for_fraction

ACTIONS = ("fold", "call", "raise_half", "raise_pot")
STREET_IDX = {"preflop": 0, "flop": 1, "turn": 2, "river": 3}
DEFAULT_MODEL = os.path.join(os.path.dirname(__file__), "..", "models", "learner.pkl")
DEFAULT_DATA = os.path.join(os.path.dirname(__file__), "..", "logs", "learner_decisions.jsonl")

FEATURE_NAMES = [
    "equity", "pot_odds", "log_to_call_bb", "log_pot_bb", "spr",
    "preflop", "flop", "turn", "river",
    "num_opponents", "last_to_act", "hole_count", "opp_raises", "facing_bet",
]


def features(view: dict, equity: float) -> list[float]:
    lg = view["legal"]
    bb = view["big_blind"]
    to_call = lg["to_call"]
    pot = view["pot"]
    street = [0.0] * 4
    street[STREET_IDX.get(view["street"], 0)] = 1.0
    stack = view["you"]["stack"]
    return [
        equity,
        to_call / (pot + to_call) if to_call else 0.0,
        float(np.log1p(to_call / bb)),
        float(np.log1p(pot / bb)),
        min(20.0, stack / max(1, pot)),
        *street,
        float(view["live_opponents"]),
        1.0 if is_last_to_act(view) else 0.0,
        float(view["hole_count"]),
        float(sum(opponent_aggression(view).values())),
        1.0 if to_call > 0 else 0.0,
    ]


def legal_abstract(view: dict) -> list[str]:
    lg = view["legal"]
    acts = ["call"]  # "call" also means "check" when nothing to call
    if lg["can_fold"]:
        acts.insert(0, "fold")
    if lg["can_raise"]:
        acts += ["raise_half", "raise_pot"]
    return acts


def to_move(view: dict, abstract: str) -> dict:
    lg = view["legal"]
    if abstract == "fold":
        return {"action": "fold"}
    if abstract == "call":
        return {"action": "call"} if lg["can_call"] else {"action": "check"}
    frac = 0.5 if abstract == "raise_half" else 1.0
    return {"action": "raise", "amount": raise_to_for_fraction(view, frac)}


def from_move(view: dict, move: dict) -> str:
    """Map a concrete move (e.g. from the teacher) back to an abstract action."""
    a = move["action"]
    if a == "fold":
        return "fold" if view["legal"]["can_fold"] else "call"
    if a in ("check", "call"):
        return "call"
    to_call = view["legal"]["to_call"]
    pot_after = view["pot"] + to_call
    frac = (move["amount"] - view["current_bet"]) / max(1, pot_after)
    return "raise_half" if frac < 0.75 else "raise_pot"


class LearnerBrain(Brain):
    name = "learner"

    def __init__(self, model_path: str = DEFAULT_MODEL, data_path: str | None = DEFAULT_DATA,
                 epsilon: float = 0.15, time_budget: float = 0.02, max_iters: int = 200,
                 seed=None):
        self.rng = random.Random(seed)
        self.epsilon = epsilon
        self.data_path = data_path
        self.teacher = EquityBrain(time_budget=time_budget, max_iters=max_iters, seed=seed)
        self.models = None
        if model_path and os.path.exists(model_path):
            with open(model_path, "rb") as f:
                self.models = pickle.load(f)["models"]
        self.pending = []  # decisions of the current hand

    def act(self, view):
        eq = self.teacher.equity(view)
        feats = features(view, eq)
        legal = legal_abstract(view)

        nice = {"fold": "fold", "call": "check/call", "raise_half": "raise half the pot",
                "raise_pot": "raise the full pot"}
        if self.rng.random() < self.epsilon:
            choice = self.rng.choice(legal)
            reason = (f"Exploring: I try a random move ({nice[choice]}) to learn what happens. "
                      f"My win chance is about {round(100 * eq)}%.")
        elif self.models:
            x = np.array([feats])
            q = {a: float(self.models[a].predict(x)[0])
                 for a in legal if a != "fold" and a in self.models}
            if "fold" in legal:
                q["fold"] = 0.0  # folding always returns exactly 0 by definition
            choice = max(q, key=q.get) if q else "call"
            ranked = ", ".join(f"{nice[a]} {v:+.1f}" for a, v in sorted(q.items(), key=lambda kv: -kv[1]))
            reason = (f"My trained model predicts how many big blinds each move wins on average: "
                      f"{ranked}. I choose the best one. Win chance about {round(100 * eq)}%.")
        else:
            # no model yet: imitate the teacher (reuse the equity we already computed)
            move = self.teacher.act(view, equity=eq)
            choice = from_move(view, move)
            if choice not in legal:
                choice = "call"
            reason = "No trained model yet, so I copy the equity bot: " + move.get("reason", "")

        if self.pending and self.pending[-1]["hand_no"] != view["hand_no"]:
            self.pending = []  # stale decisions from a hand we never got the result of
        self.pending.append({
            "hand_no": view["hand_no"],
            "features": feats,
            "action": choice,
            "stack_before": view["you"]["stack"],
            "bb": view["big_blind"],
            "variant": view["variant"],
        })
        move = to_move(view, choice)
        move["reason"] = reason
        return move

    def on_hand_end(self, summary, my_seat):
        if not self.pending or self.pending[0]["hand_no"] != summary["hand_no"]:
            return
        end = next((p["stack_end"] for p in summary["players"] if p["seat"] == my_seat), None)
        if end is not None and self.data_path:
            os.makedirs(os.path.dirname(os.path.abspath(self.data_path)), exist_ok=True)
            with open(self.data_path, "a", encoding="utf-8") as f:
                for d in self.pending:
                    d["reward_bb"] = (end - d["stack_before"]) / d["bb"]
                    f.write(json.dumps(d) + "\n")
        self.pending = []
