"""Bot "brains". A brain receives the JSON view of the table (only its own
cards + public info) and returns {"action": ..., "amount": ...}.

  random   - picks any legal move (baseline / sanity check)
  station  - always calls, never raises (classic weak player)
  equity   - the clever rule-based bot: Monte Carlo equity, pot odds,
             range reading, value bets, semi-bluffs and bluffs
  learner  - the machine-learning bot (see learning/)
"""

from __future__ import annotations

import random

from .equity import estimate_equity


class Brain:
    name = "base"

    def act(self, view: dict) -> dict:
        raise NotImplementedError

    def on_hand_end(self, summary: dict, my_seat: int) -> None:
        """Called once per finished hand (used by the learner)."""


# ---------------------------------------------------------------- helpers
def raise_to_for_fraction(view: dict, fraction: float) -> int:
    """Total street bet for a raise of `fraction` x pot (after calling)."""
    lg = view["legal"]
    to_call = lg["to_call"]
    pot_after_call = view["pot"] + to_call
    target = view["current_bet"] + int(round(fraction * pot_after_call))
    return max(lg["min_raise_to"], min(lg["max_raise_to"], target))


def passive(view: dict) -> dict:
    lg = view["legal"]
    return {"action": "check"} if lg["can_check"] else {"action": "fold"}


def opponent_aggression(view: dict) -> dict:
    """Raises made this hand by each opponent who is still in."""
    me = view["you"]["seat"]
    live = {s["seat"] for s in view["seats"] if s and s["in_hand"] and not s["folded"]}
    agg = {}
    for a in view["actions"]:
        if a["seat"] is not None and a["seat"] != me and a["seat"] in live:
            if a["action"] in ("raise", "allin"):
                agg[a["seat"]] = agg.get(a["seat"], 0) + 1
    return {seat: agg.get(seat, 0) for seat in live if seat != me}


def is_last_to_act(view: dict) -> bool:
    """Rough position check: are we the last live player before the button?"""
    me = view["you"]["seat"]
    seats = view["seats"]
    n = len(seats)
    order = [(view["button"] + k) % n for k in range(1, n + 1)]
    live = [i for i in order if seats[i] and seats[i]["in_hand"] and not seats[i]["folded"]]
    return bool(live) and live[-1] == me


# ----------------------------------------------------------------- brains
def pct(x: float) -> str:
    return f"{round(100 * x)}%"


class RandomBrain(Brain):
    name = "random"

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def act(self, view):
        lg = view["legal"]
        options = []
        if lg["can_check"]:
            options.append({"action": "check"})
        if lg["can_call"]:
            options += [{"action": "call"}, {"action": "fold"}]
        if lg["can_raise"]:
            options.append({"action": "raise",
                            "amount": self.rng.randint(lg["min_raise_to"], lg["max_raise_to"])})
        move = self.rng.choice(options)
        move["reason"] = "I pick a random legal move. I'm here as a weak practice opponent."
        return move


class CallingStationBrain(Brain):
    name = "station"

    def act(self, view):
        lg = view["legal"]
        if lg["can_call"]:
            return {"action": "call",
                    "reason": "I always call and never raise or fold, whatever my cards are."}
        return {"action": "check", "reason": "Nobody has bet, so I check (pass for free)."}


class EquityBrain(Brain):
    """Aggressive, equity-driven player.

    aggression: higher -> bigger bets and more raises
    bluff:      how often to bluff with weak hands
    """

    name = "equity"

    def __init__(self, aggression: float = 1.0, bluff: float = 0.12,
                 time_budget: float = 0.10, max_iters: int = 2000, seed=None):
        self.aggression = aggression
        self.bluff = bluff
        self.time_budget = time_budget
        self.max_iters = max_iters
        self.rng = random.Random(seed)
        self.last_equity = None

    def equity(self, view) -> float:
        omaha = view["hole_count"] > 2
        agg = opponent_aggression(view)
        # each raise by an opponent narrows what they probably hold
        mins = [min(0.55, 0.12 * a + (0.05 if a else 0.0)) for a in agg.values()]
        eq = estimate_equity(
            view["you"]["hole"], view["board"], len(agg), omaha,
            opp_min_strength=mins, time_budget=self.time_budget,
            max_iters=self.max_iters, rng=self.rng,
        )
        self.last_equity = eq
        return eq

    def act(self, view, equity: float | None = None):
        lg = view["legal"]
        eq = self.equity(view) if equity is None else equity
        n_opp = max(1, view["live_opponents"])
        street = view["street"]
        to_call = lg["to_call"]
        pot = view["pot"]
        pot_odds = to_call / (pot + to_call) if to_call else 0.0
        late = is_last_to_act(view)
        opp_txt = "1 opponent" if n_opp == 1 else f"{n_opp} opponents"
        raised = sum(opponent_aggression(view).values())
        read = " They have been raising, so I assume they hold strong cards." if raised else ""

        # thresholds shrink as more opponents are in (equity is split more ways)
        value = {1: 0.66, 2: 0.50, 3: 0.40}.get(n_opp, 0.34)
        decent = value - 0.14
        size = 0.55 + 0.25 * self.aggression * self.rng.random()  # 0.55..0.80 pot

        def raise_(frac, why):
            amt = raise_to_for_fraction(view, frac)
            return {"action": "raise", "amount": amt, "reason": why}

        win = f"Against {opp_txt}, I estimate I win about {pct(eq)} of the time.{read}"

        if to_call == 0:
            if lg["can_raise"] and eq >= value:
                return raise_(size, f"{win} That's a strong hand, so I bet to build a bigger pot I expect to win.")
            if lg["can_raise"] and eq >= decent and street != "river" and self.rng.random() < 0.45 * self.aggression:
                return raise_(0.5, f"{win} Decent but not great. A medium bet may win the pot right now, "
                                   "and I can still improve on the next cards (a semi-bluff).")
            if lg["can_raise"] and self.rng.random() < self.bluff * (1.5 if late else 0.7):
                return raise_(0.5, f"{win} My hand is weak, but I bluff: if they fold, I win the pot anyway. "
                                   "Bluffing sometimes keeps me unpredictable.")
            return {"action": "check",
                    "reason": f"{win} Not strong enough to bet, and checking is free, so I see the next card."}

        need = f"Calling costs {to_call} to win a pot of {pot}, so I need to win at least {pct(pot_odds)} of the time."
        if lg["can_raise"] and eq >= value + 0.05:
            return raise_(size + 0.2, f"{win} That's very strong, so instead of just calling I raise to win more chips.")
        if eq >= pot_odds + 0.03:
            return {"action": "call",
                    "reason": f"{need} {win} That's enough, so calling is profitable in the long run."}
        if (lg["can_raise"] and street in ("flop", "turn") and late
                and self.rng.random() < self.bluff * 0.5):
            return raise_(0.8, f"{need} I only win about {pct(eq)}, but I'm acting last, so I bluff-raise "
                               "to try to make them fold.")
        return {"action": "fold",
                "reason": f"{need} I only win about {pct(eq)}, so calling would lose chips over time. I fold."}


def make_brain(kind: str, **kw) -> Brain:
    kind = kind.lower()
    if kind == "random":
        return RandomBrain(**kw)
    if kind == "station":
        return CallingStationBrain()
    if kind == "equity":
        return EquityBrain(**kw)
    if kind == "maniac":
        return EquityBrain(aggression=2.0, bluff=0.35, **kw)
    if kind == "nit":
        return EquityBrain(aggression=0.4, bluff=0.02, **kw)
    if kind == "learner":
        from learning.learner import LearnerBrain
        return LearnerBrain(**kw)
    raise ValueError(f"Unknown brain {kind!r} (random, station, equity, maniac, nit, learner)")
