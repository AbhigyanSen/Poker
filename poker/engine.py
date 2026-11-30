"""Poker table engine (the referee).

Supports No-Limit Hold'em and Pot-Limit Omaha with 4/5/6 hole cards,
2 to 6 seats, side pots, uncalled-bet refunds and all-in run-outs.

Bots never touch this object directly in a match: they only receive
`view_for(token)`, which contains their own hole cards and public info.
"""

from __future__ import annotations

import json
import random
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from . import cards as C
from .evaluator import best_hand, hand_name

VARIANTS = {
    # name: (hole cards, betting structure, omaha rules)
    "NLH": (2, "NL", False),
    "PLO4": (4, "PL", True),
    "PLO5": (5, "PL", True),
    "PLO6": (6, "PL", True),
}

STREETS = ("preflop", "flop", "turn", "river")


class ActionError(ValueError):
    pass


@dataclass
class Seat:
    name: str
    token: str
    stack: int
    human: bool = False
    buyins: int = 1
    hole: list = field(default_factory=list)
    street_bet: int = 0
    total_bet: int = 0
    in_hand: bool = False
    folded: bool = False
    all_in: bool = False
    acted: bool = False
    can_raise: bool = True
    stack_start: int = 0

    @property
    def live(self) -> bool:
        return self.in_hand and not self.folded


class Table:
    def __init__(
        self,
        table_id: str = "local",
        variant: str = "NLH",
        max_seats: int = 2,
        small_blind: int = 1,
        big_blind: int = 2,
        starting_stack: int = 200,
        auto_rebuy: bool = True,
        action_timeout: float = 10.0,
        max_hands: int | None = None,
        seed: int | None = None,
        log_path: str | None = None,
    ):
        if variant not in VARIANTS:
            raise ValueError(f"Unknown variant {variant}; choose from {list(VARIANTS)}")
        if not 2 <= max_seats <= 6:
            raise ValueError("max_seats must be 2..6")
        if not 0 < small_blind <= big_blind:
            raise ValueError("blinds must satisfy 0 < small_blind <= big_blind")
        self.table_id = table_id
        self.variant = variant
        self.hole_count, self.structure, self.omaha = VARIANTS[variant]
        self.max_seats = max_seats
        self.sb = small_blind
        self.bb = big_blind
        self.starting_stack = starting_stack
        self.auto_rebuy = auto_rebuy
        self.action_timeout = action_timeout
        self.max_hands = max_hands
        self.rng = random.Random(seed)
        self.log_path = log_path

        self.seats: list[Seat | None] = [None] * max_seats
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.version = 0

        self.hand_no = 0
        self.button = -1
        self.hand_active = False
        self.board: list[int] = []
        self.deck: list[int] = []
        self.street = "waiting"
        self.current_bet = 0
        self.last_raise = 0
        self.to_act: int | None = None
        self.anchor = 0
        self.turn_started = 0.0
        self.actions: list[dict] = []
        self.history: deque = deque(maxlen=200)
        self.last_hand_ended = 0.0
        # interactive play
        self.human_timeout = 120.0      # humans get longer to act
        self.hold_until = 0.0           # bots wait while a human may be commenting
        self.hold_seat: int | None = None
        self.paused = False
        self.bot_delay = 0.0            # bots "think" this long before acting (for watching)
        self.closed = False
        self.comment_first_window = 2.0  # seconds to start typing a comment
        self.comment_idle_window = 10.0  # seconds of idle typing before bots continue

    # ------------------------------------------------------------------ seats
    def join(self, name: str, human: bool = False) -> tuple[int, str]:
        with self.lock:
            for i, s in enumerate(self.seats):
                if s is None:
                    token = secrets.token_urlsafe(16)
                    self.seats[i] = Seat(name=name, token=token, stack=self.starting_stack,
                                         human=human)
                    self._bump()
                    return i, token
            raise ActionError("Table is full")

    def seat_of(self, token: str) -> int:
        for i, s in enumerate(self.seats):
            if s is not None and secrets.compare_digest(s.token, token):
                return i
        raise ActionError("Unknown token")

    def occupied(self) -> list[int]:
        return [i for i, s in enumerate(self.seats) if s is not None]

    @property
    def is_full(self) -> bool:
        return all(s is not None for s in self.seats)

    @property
    def finished(self) -> bool:
        if self.closed:
            return True
        return self.max_hands is not None and self.hand_no >= self.max_hands and not self.hand_active

    # ---------------------------------------------------------------- helpers
    def _bump(self):
        self.version += 1
        self.changed.notify_all()

    def _next(self, start: int, pred) -> int | None:
        n = self.max_seats
        for k in range(1, n + 1):
            i = (start + k) % n
            s = self.seats[i]
            if s is not None and pred(s):
                return i
        return None

    def _pot(self) -> int:
        return sum(s.total_bet for s in self.seats if s is not None)

    def _log(self, seat: int | None, action: str, amount: int = 0, reason: str | None = None):
        self.actions.append({
            "street": self.street,
            "seat": seat,
            "name": self.seats[seat].name if seat is not None else None,
            "human": self.seats[seat].human if seat is not None else False,
            "action": action,
            "amount": amount,
            "reason": reason,
        })

    def _commit(self, seat: Seat, amount: int):
        amount = min(amount, seat.stack)
        seat.stack -= amount
        seat.street_bet += amount
        seat.total_bet += amount
        if seat.stack == 0:
            seat.all_in = True

    # ------------------------------------------------------------- hand flow
    def can_start(self) -> bool:
        if self.hand_active or self.finished:
            return False
        ready = [s for s in self.seats if s is not None and (s.stack > 0 or self.auto_rebuy)]
        return len(ready) >= 2

    def start_hand(self):
        with self.lock:
            if not self.can_start():
                raise ActionError("Cannot start a hand now")
            for s in self.seats:
                if s is None:
                    continue
                if s.stack == 0 and self.auto_rebuy:
                    s.stack = self.starting_stack
                    s.buyins += 1
                s.hole, s.street_bet, s.total_bet = [], 0, 0
                s.in_hand = s.stack > 0
                s.folded = s.all_in = s.acted = False
                s.can_raise = True
                s.stack_start = s.stack

            self.hand_no += 1
            self.hand_active = True
            self.board, self.actions = [], []
            self.street = "preflop"
            self.button = self._next(self.button, lambda s: s.in_hand)
            in_hand = [i for i, s in enumerate(self.seats) if s is not None and s.in_hand]

            if len(in_hand) == 2:  # heads-up: button posts the small blind
                sb_i = self.button
            else:
                sb_i = self._next(self.button, lambda s: s.in_hand)
            bb_i = self._next(sb_i, lambda s: s.in_hand)
            self.sb_seat, self.bb_seat = sb_i, bb_i

            self._commit(self.seats[sb_i], self.sb)
            self._log(sb_i, "small_blind", self.seats[sb_i].street_bet)
            self._commit(self.seats[bb_i], self.bb)
            self._log(bb_i, "big_blind", self.seats[bb_i].street_bet)

            self.deck = C.FULL_DECK[:]
            self.rng.shuffle(self.deck)
            for _ in range(self.hole_count):
                for i in in_hand:
                    self.seats[i].hole.append(self.deck.pop())

            self.current_bet = self.bb
            self.last_raise = self.bb
            self.anchor = bb_i  # action starts left of the big blind
            self._settle_or_continue()
            self.turn_started = time.time()
            self._bump()

    def _needs_action(self, s: Seat) -> bool:
        if not s.live or s.all_in:
            return False
        if s.street_bet < self.current_bet:
            return True
        if s.acted:
            return False
        # Unacted, but is there anyone left to bet against?
        return any(o is not None and o is not s and o.live and not o.all_in for o in self.seats)

    def _settle_or_continue(self):
        """Advance the hand until someone must act, or the hand ends."""
        while True:
            live = [i for i, s in enumerate(self.seats) if s is not None and s.live]
            if len(live) == 1:
                self._finish(showdown=False)
                return
            if any(self._needs_action(self.seats[i]) for i in live):
                self.to_act = self._next(self.anchor, self._needs_action)
                return
            if self.street == "river":
                self._finish(showdown=True)
                return
            self._next_street()  # also covers all-in run-outs

    def _next_street(self):
        idx = STREETS.index(self.street)
        self.street = STREETS[idx + 1]
        self.deck.pop()  # burn
        n = 3 if self.street == "flop" else 1
        for _ in range(n):
            self.board.append(self.deck.pop())
        for s in self.seats:
            if s is not None:
                s.street_bet = 0
                s.acted = False
                s.can_raise = True
        self.current_bet = 0
        self.last_raise = self.bb
        self.anchor = self.button  # post-flop action starts left of the button
        self._log(None, "deal_" + self.street, 0)

    # ---------------------------------------------------------------- actions
    def legal(self, seat_i: int) -> dict:
        s = self.seats[seat_i]
        to_call = max(0, self.current_bet - s.street_bet)
        call_amt = min(to_call, s.stack)
        others_can_bet = any(
            o is not None and o.live and not o.all_in and j != seat_i
            for j, o in enumerate(self.seats)
        )
        all_in_to = s.street_bet + s.stack
        raise_ok = s.can_raise and s.stack > to_call and others_can_bet
        min_to = max_to = None
        if raise_ok:
            min_to = self.current_bet + max(self.last_raise, self.bb)
            if self.structure == "NL":
                max_to = all_in_to
            else:  # pot limit: raise by the pot size after calling
                pot_after_call = self._pot() + to_call
                max_to = min(all_in_to, self.current_bet + pot_after_call)
            min_to = min(min_to, all_in_to)  # short all-in is allowed
            max_to = max(max_to, min_to)
        return {
            "to_call": call_amt,
            "can_check": to_call == 0,
            "can_call": to_call > 0,
            "can_fold": to_call > 0,
            "can_raise": raise_ok,
            "min_raise_to": min_to,
            "max_raise_to": max_to,
        }

    def act(self, token: str, action: str, amount: int | None = None,
            reason: str | None = None) -> dict:
        with self.lock:
            i = self.seat_of(token)
            if not self.seats[i].human and self.bots_blocked():
                raise ActionError("waiting: a human is commenting or the game is paused")
            result = self._apply(i, action, amount, reason)
            if self.seats[i].human:
                # give the human a short window to explain the move
                self.hold_seat = i
                self.hold_until = time.time() + self.comment_first_window
            return result

    # ------------------------------------------------------ interactive play
    def bots_blocked(self) -> bool:
        return self.paused or time.time() < self.hold_until

    def typing(self, token: str) -> None:
        """Human pressed a key in the comment box: keep bots waiting (idle timer)."""
        with self.lock:
            i = self.seat_of(token)
            if self.hold_seat == i and time.time() < self.hold_until:
                self.hold_until = time.time() + self.comment_idle_window

    def comment(self, token: str, text: str) -> None:
        """Attach the human's explanation to their last move, then release the bots."""
        with self.lock:
            i = self.seat_of(token)
            text = (text or "").strip()[:300]
            if text:
                pools = [self.actions] + ([self.history[-1]["actions"]] if self.history else [])
                done = False
                for pool in pools:
                    for a in reversed(pool):
                        if a["seat"] == i and a["action"] not in ("small_blind", "big_blind"):
                            a["reason"] = text
                            done = True
                            break
                    if done:
                        break
            if self.hold_seat == i:
                self.hold_until = 0.0
                self.hold_seat = None
            self._bump()

    def close(self):
        with self.lock:
            self.closed = True
            self._bump()

    def set_options(self, paused: bool | None = None, bot_delay: float | None = None):
        with self.lock:
            if paused is not None:
                self.paused = bool(paused)
            if bot_delay is not None:
                self.bot_delay = max(0.0, min(10.0, float(bot_delay)))
            self._bump()

    def _apply(self, i: int, action: str, amount: int | None, reason: str | None = None) -> dict:
        if not self.hand_active:
            raise ActionError("No hand in progress")
        if self.to_act != i:
            raise ActionError("Not your turn")
        s = self.seats[i]
        lg = self.legal(i)
        action = (action or "").lower()
        if action == "bet":
            action = "raise"
        if action == "allin":
            action = "raise" if lg["can_raise"] else ("call" if lg["can_call"] else "check")
            amount = lg["max_raise_to"] if action == "raise" else None

        if action == "fold":
            if not lg["can_fold"]:
                action = "check"  # folding for free is silly; treat as check
            else:
                s.folded = True
                self._log(i, "fold", 0, reason)
        if action == "check":
            if not lg["can_check"]:
                raise ActionError("Cannot check: there is a bet to call")
            self._log(i, "check", 0, reason)
        elif action == "call":
            if not lg["can_call"]:
                raise ActionError("Nothing to call")
            self._commit(s, lg["to_call"])
            self._log(i, "call", lg["to_call"], reason)
        elif action == "raise":
            if not lg["can_raise"]:
                raise ActionError("Raising is not allowed now")
            if amount is None:
                raise ActionError("Raise needs an amount (total bet for this street)")
            amount = int(amount)
            all_in_to = s.street_bet + s.stack
            if not (lg["min_raise_to"] <= amount <= lg["max_raise_to"]):
                raise ActionError(
                    f"Raise must be between {lg['min_raise_to']} and {lg['max_raise_to']}"
                )
            raise_size = amount - self.current_bet
            self._commit(s, amount - s.street_bet)
            full = raise_size >= self.last_raise
            if full:
                self.last_raise = raise_size
            for j, o in enumerate(self.seats):
                if o is None or j == i or not o.live or o.all_in:
                    continue
                if full:
                    o.acted, o.can_raise = False, True
                else:  # short all-in does not reopen raising for players who already acted
                    if o.acted:
                        o.can_raise = False
                    o.acted = False
            self.current_bet = max(self.current_bet, s.street_bet)
            self._log(i, "raise" if amount < all_in_to else "allin", s.street_bet, reason)
        elif action != "fold":
            raise ActionError(f"Unknown action {action!r}")

        s.acted = True
        self.anchor = i
        self._settle_or_continue()
        self.turn_started = time.time()
        self._bump()
        return {"ok": True}

    def check_timeout(self) -> bool:
        """Auto check/fold a player who is too slow. Returns True if it acted."""
        with self.lock:
            if not self.hand_active or self.to_act is None or self.paused:
                return False
            i = self.to_act
            limit = self.human_timeout if self.seats[i].human else self.action_timeout
            started = max(self.turn_started, self.hold_until)
            if time.time() - started < limit + self.bot_delay:
                return False
            lg = self.legal(i)
            self._apply(i, "check" if lg["can_check"] else "fold", None, "Took too long, so the dealer acted automatically.")
            return True

    # -------------------------------------------------------------- showdown
    def _finish(self, showdown: bool):
        seats = [(i, s) for i, s in enumerate(self.seats) if s is not None and s.in_hand]
        live = [i for i, s in seats if s.live]

        # Refund any uncalled part of the biggest bet.
        bets = sorted((s.total_bet for _, s in seats), reverse=True)
        top = bets[0]
        second = bets[1] if len(bets) > 1 else 0
        if top > second:
            for i, s in seats:
                if s.total_bet == top:
                    refund = top - second
                    s.total_bet -= refund
                    s.stack += refund
                    if s.stack > 0:
                        s.all_in = False
                    break

        total = sum(s.total_bet for _, s in seats)
        winnings = {i: 0 for i, _ in seats}
        scores: dict[int, int] = {}
        pots_out = []

        if len(live) == 1:
            winnings[live[0]] = total
            pots_out.append({"amount": total, "winners": [live[0]]})
        else:
            for i in live:
                scores[i] = best_hand(self.seats[i].hole, self.board, self.omaha)
            levels = sorted({self.seats[i].total_bet for i in live})
            prev = 0
            awarded = 0
            for lvl in levels:
                amount = sum(min(s.total_bet, lvl) - min(s.total_bet, prev) for _, s in seats)
                prev = lvl
                if amount == 0:
                    continue
                eligible = [i for i in live if self.seats[i].total_bet >= lvl]
                best = max(scores[i] for i in eligible)
                winners = [i for i in eligible if scores[i] == best]
                # odd chips go to the first winner left of the button
                order = sorted(winners, key=lambda j: (j - self.button - 1) % self.max_seats)
                share, odd = divmod(amount, len(order))
                for k, w in enumerate(order):
                    winnings[w] += share + (1 if k < odd else 0)
                awarded += amount
                pots_out.append({"amount": amount, "winners": order})
            leftover = total - awarded  # dead money above every live player's level
            if leftover:
                best_i = max(live, key=lambda j: scores[j])
                winnings[best_i] += leftover
                pots_out[-1]["amount"] += leftover

        for i, w in winnings.items():
            self.seats[i].stack += w
        assert sum(winnings.values()) == total, "chip conservation failed"

        players = []
        for i, s in seats:
            shown = showdown and s.live
            players.append({
                "seat": i,
                "name": s.name,
                "stack_start": s.stack_start,
                "stack_end": s.stack,
                "net": s.stack - s.stack_start,
                "folded": s.folded,
                "shown_cards": C.to_strs(s.hole) if shown else None,
                "hand": hand_name(scores[i]) if shown else None,
            })
        summary = {
            "hand_no": self.hand_no,
            "variant": self.variant,
            "button": self.button,
            "board": C.to_strs(self.board),
            "showdown": showdown and len(live) > 1,
            "pots": pots_out,
            "players": players,
            "actions": list(self.actions),
        }
        self.history.append(summary)
        if self.log_path:
            private = dict(summary)
            private["all_hole_cards"] = {s.name: C.to_strs(s.hole) for _, s in seats}
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(private) + "\n")

        self.hand_active = False
        self.street = "complete"
        self.to_act = None
        self.last_hand_ended = time.time()

    # ------------------------------------------------------------------ views
    def _public_seats(self, reveal: bool = False) -> list:
        out = []
        for i, s in enumerate(self.seats):
            if s is None:
                out.append(None)
                continue
            d = {
                "seat": i,
                "name": s.name,
                "stack": s.stack,
                "street_bet": s.street_bet,
                "total_bet": s.total_bet,
                "in_hand": s.in_hand,
                "folded": s.folded,
                "all_in": s.all_in,
                "buyins": s.buyins,
                "human": s.human,
            }
            if reveal:
                d["hole"] = C.to_strs(s.hole)
            out.append(d)
        return out

    def view_for(self, token: str) -> dict:
        """What one bot is allowed to see: its own cards + public info."""
        with self.lock:
            i = self.seat_of(token)
            s = self.seats[i]
            my_turn = self.hand_active and self.to_act == i
            live_opp = sum(
                1 for j, o in enumerate(self.seats) if o is not None and o.live and j != i
            )
            return {
                "table_id": self.table_id,
                "version": self.version,
                "variant": self.variant,
                "hole_count": self.hole_count,
                "structure": self.structure,
                "small_blind": self.sb,
                "big_blind": self.bb,
                "hand_no": self.hand_no,
                "hand_active": self.hand_active,
                "finished": self.finished,
                "street": self.street,
                "board": C.to_strs(self.board),
                "pot": self._pot(),
                "current_bet": self.current_bet,
                "button": self.button,
                "to_act": self.to_act,
                "seats": self._public_seats(),
                "actions": list(self.actions),
                "you": {
                    "seat": i,
                    "name": s.name,
                    "hole": C.to_strs(s.hole) if s.in_hand else [],
                    "stack": s.stack,
                    "street_bet": s.street_bet,
                    "total_bet": s.total_bet,
                },
                "live_opponents": live_opp,
                "your_hand": (hand_name(best_hand(s.hole, self.board, self.omaha))
                              if s.in_hand and len(self.board) >= 3 else None),
                "hold": time.time() < self.hold_until,
                "paused": self.paused,
                "bot_delay": self.bot_delay,
                "your_turn": my_turn,
                "legal": self.legal(i) if my_turn else None,
                "last_hand": self.history[-1] if self.history else None,
                "max_hands": self.max_hands,
                "scoreboard": self.scoreboard(),
            }

    def spectator_view(self) -> dict:
        """God view for humans watching (shows every card)."""
        with self.lock:
            return {
                "table_id": self.table_id,
                "version": self.version,
                "variant": self.variant,
                "hole_count": self.hole_count,
                "structure": self.structure,
                "hand_no": self.hand_no,
                "max_hands": self.max_hands,
                "finished": self.finished,
                "hand_active": self.hand_active,
                "street": self.street,
                "board": C.to_strs(self.board),
                "pot": self._pot(),
                "button": self.button,
                "to_act": self.to_act,
                "seats": self._public_seats(reveal=True),
                "actions": list(self.actions),
                "last_hand": self.history[-1] if self.history else None,
                "scoreboard": self.scoreboard(),
                "small_blind": self.sb,
                "big_blind": self.bb,
                "current_bet": self.current_bet,
                "hold": time.time() < self.hold_until,
                "paused": self.paused,
                "bot_delay": self.bot_delay,
            }

    def scoreboard(self) -> list:
        """Net result per player in chips and in big blinds per 100 hands."""
        rows = []
        for s in self.seats:
            if s is None:
                continue
            chips = s.stack + (s.total_bet if self.hand_active else 0)
            net = chips - s.buyins * self.starting_stack
            hands = max(1, self.hand_no)
            rows.append({
                "name": s.name,
                "net_chips": net,
                "bb_per_100": round(net / self.bb / hands * 100, 2),
                "buyins": s.buyins,
            })
        return sorted(rows, key=lambda r: -r["net_chips"])
