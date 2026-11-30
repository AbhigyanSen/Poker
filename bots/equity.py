"""Monte Carlo equity: deal the unknown cards at random many times and
count how often our hand wins. Equity 0.6 = we win 60% of the pot on average.

Opponent ranges: if an opponent has been raising, we skip random hands
that look too weak for that opponent ("range weighting").
"""

import random
import time
from itertools import combinations

from poker.cards import FULL_DECK, from_strs, rank_of, suit_of
from poker.evaluator import evaluate


def preflop_strength(hole) -> float:
    """Rough 0..1 starting-hand strength, works for 2 to 6 hole cards."""
    ranks = sorted((rank_of(c) for c in hole), reverse=True)
    suits = [suit_of(c) for c in hole]
    n = len(hole)
    if n == 2:
        hi, lo = ranks
        score = (hi + lo) / 28.0 * 0.55
        if hi == lo:
            score += 0.30 + lo / 14.0 * 0.15
        if suits[0] == suits[1]:
            score += 0.07
        gap = hi - lo
        if 0 < gap <= 2:
            score += 0.05 - 0.015 * gap
        return min(1.0, score)
    # Omaha-style: pairs, suitedness, connectedness, high cards
    score = sum(ranks) / (14.0 * n) * 0.35
    counts = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    if max(counts.values()) >= 3:
        score -= 0.10  # trips in hand are bad in Omaha
    pairs = [r for r, k in counts.items() if k == 2]
    score += sum(0.05 + r / 14.0 * 0.10 for r in pairs[:2])
    suit_counts = sorted((suits.count(s) for s in set(suits)), reverse=True)
    suited_groups = sum(1 for k in suit_counts if k >= 2)
    score += 0.08 * min(2, suited_groups)
    if suit_counts[0] >= 4:
        score -= 0.06  # too many of one suit kills your own outs
    uniq = sorted(set(ranks), reverse=True)
    connected = sum(1 for a, b in zip(uniq, uniq[1:]) if a - b <= 2)
    score += 0.04 * connected
    if 14 in ranks:
        score += 0.05
    return max(0.0, min(1.0, score))


def _score(hole, board, omaha, board_combos=None):
    if not omaha:
        return evaluate(list(hole) + list(board))
    if board_combos is None:
        board_combos = list(combinations(board, 3))
    best = -1
    for h in combinations(hole, 2):
        for b in board_combos:
            s = evaluate(h + b)
            if s > best:
                best = s
    return best


def estimate_equity(
    hole_strs,
    board_strs,
    num_opponents: int,
    omaha: bool,
    opp_min_strength=None,
    time_budget: float = 0.12,
    max_iters: int = 2000,
    rng: random.Random | None = None,
) -> float:
    """Share of the pot we expect to win against `num_opponents` hands.

    opp_min_strength: optional list (one per opponent) of minimum
    preflop_strength their hands should have (range weighting).
    """
    rng = rng or random
    hole = from_strs(hole_strs)
    board = from_strs(board_strs)
    if num_opponents <= 0:
        return 1.0
    known = set(hole) | set(board)
    deck = [c for c in FULL_DECK if c not in known]
    k = len(hole)
    need_board = 5 - len(board)
    mins = opp_min_strength or [0.0] * num_opponents

    won = 0.0
    iters = 0
    deadline = time.perf_counter() + time_budget
    while iters < max_iters and (iters < 30 or time.perf_counter() < deadline):
        rng.shuffle(deck)
        pos = 0
        opps = []
        for o in range(num_opponents):
            hand = deck[pos:pos + k]
            pos += k
            # range weighting by rejection (a few retries, then accept)
            tries = 0
            while mins[o] > 0 and preflop_strength(hand) < mins[o] and tries < 6:
                if pos + k > len(deck) - need_board:
                    break
                hand = deck[pos:pos + k]
                pos += k
                tries += 1
            opps.append(hand)
        full_board = board + deck[pos:pos + need_board]
        bc = list(combinations(full_board, 3)) if omaha else None
        me = _score(hole, full_board, omaha, bc)
        best_opp = -1
        ties = 0
        for h in opps:
            s = _score(h, full_board, omaha, bc)
            if s > best_opp:
                best_opp, ties = s, 1
            elif s == best_opp:
                ties += 1
        if me > best_opp:
            won += 1.0
        elif me == best_opp:
            won += 1.0 / (ties + 1)
        iters += 1
    return won / max(1, iters)
