"""Hand evaluator. Higher score = better hand.

score = category << 20 | five 4-bit kicker slots.
Hold'em: best 5 of hole + board (any combination).
Omaha:   exactly 2 hole cards + exactly 3 board cards.
"""

from itertools import combinations

CATEGORY_NAMES = (
    "High card", "One pair", "Two pair", "Three of a kind", "Straight",
    "Flush", "Full house", "Four of a kind", "Straight flush",
)


def _pack(category: int, kickers) -> int:
    score = category
    ks = list(kickers)[:5]
    ks += [0] * (5 - len(ks))
    for k in ks:
        score = (score << 4) | k
    return score


def _straight_high(rank_set) -> int:
    """Highest card of a straight within rank_set, or 0. Handles A-2-3-4-5."""
    for high in range(14, 5, -1):
        if all((high - i) in rank_set for i in range(5)):
            return high
    if {14, 2, 3, 4, 5} <= rank_set:
        return 5
    return 0


def evaluate(cards) -> int:
    """Score the best 5-card hand that can be made from 5 to 7 cards."""
    ranks = [c >> 2 for c in cards]
    suits = [c & 3 for c in cards]

    flush_ranks = None
    for s in range(4):
        if suits.count(s) >= 5:
            flush_ranks = sorted((r for r, su in zip(ranks, suits) if su == s), reverse=True)
            break

    if flush_ranks:
        sf = _straight_high(set(flush_ranks))
        if sf:
            return _pack(8, [sf])

    counts = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    # groups ordered by (count, rank) descending
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    distinct_desc = sorted(counts, reverse=True)

    top_rank, top_count = groups[0]

    if top_count == 4:
        kicker = max(r for r in distinct_desc if r != top_rank)
        return _pack(7, [top_rank, kicker])

    if top_count == 3:
        rest = [r for r, c in groups[1:] if c >= 2]
        if rest:
            return _pack(6, [top_rank, max(rest)])

    if flush_ranks:
        return _pack(5, flush_ranks[:5])

    st = _straight_high(set(ranks))
    if st:
        return _pack(4, [st])

    if top_count == 3:
        kickers = [r for r in distinct_desc if r != top_rank][:2]
        return _pack(3, [top_rank] + kickers)

    pairs = sorted((r for r, c in groups if c == 2), reverse=True)
    if len(pairs) >= 2:
        p1, p2 = pairs[0], pairs[1]
        kicker = max(r for r in distinct_desc if r not in (p1, p2))
        return _pack(2, [p1, p2, kicker])
    if len(pairs) == 1:
        kickers = [r for r in distinct_desc if r != pairs[0]][:3]
        return _pack(1, [pairs[0]] + kickers)

    return _pack(0, distinct_desc[:5])


def best_holdem(hole, board) -> int:
    return evaluate(list(hole) + list(board))


def best_omaha(hole, board) -> int:
    best = -1
    board_combos = list(combinations(board, 3))
    for h in combinations(hole, 2):
        for b in board_combos:
            s = evaluate(h + b)
            if s > best:
                best = s
    return best


def best_hand(hole, board, omaha: bool) -> int:
    return best_omaha(hole, board) if omaha else best_holdem(hole, board)


def category(score: int) -> int:
    return score >> 20


def hand_name(score: int) -> str:
    return CATEGORY_NAMES[category(score)]
