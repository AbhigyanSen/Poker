# engine/hand_evaluator.py

from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from engine.card import Card
from engine.enums import HandRank


@dataclass(frozen=True, order=True)
class HandValue:
    rank: HandRank
    tiebreaker: tuple[int, ...]

    @property
    def name(self) -> str:
        return self.rank.name.replace("_", " ").title()


class HandEvaluator:

    @staticmethod
    def _straight_high(values: list[int]) -> int:
        unique = sorted(set(values), reverse=True)

        if 14 in unique:
            unique.append(1)

        for index in range(len(unique) - 4):
            sequence = unique[index:index + 5]

            if sequence[0] - sequence[-1] == 4:
                return sequence[0]

        return 0

    @classmethod
    def evaluate_five(cls, cards: list[Card]) -> HandValue:

        if len(cards) != 5 or len(set(cards)) != 5:
            raise ValueError("Exactly five unique cards are required.")

        values = sorted(
            (card.rank.value for card in cards),
            reverse=True,
        )

        counts = Counter(values)

        groups = sorted(
            counts.items(),
            key=lambda item: (item[1], item[0]),
            reverse=True,
        )

        is_flush = len({card.suit for card in cards}) == 1
        straight_high = cls._straight_high(values)

        # Royal Flush
        if is_flush and straight_high == 14:
            return HandValue(
                HandRank.ROYAL_FLUSH,
                (14,),
            )

        # Straight Flush
        if is_flush and straight_high:
            return HandValue(
                HandRank.STRAIGHT_FLUSH,
                (straight_high,),
            )

        # Four of a Kind
        if groups[0][1] == 4:
            return HandValue(
                HandRank.FOUR_OF_A_KIND,
                (groups[0][0], groups[1][0]),
            )

        # Full House
        if groups[0][1] == 3 and groups[1][1] == 2:
            return HandValue(
                HandRank.FULL_HOUSE,
                (groups[0][0], groups[1][0]),
            )

        # Flush
        if is_flush:
            return HandValue(
                HandRank.FLUSH,
                tuple(values),
            )

        # Straight
        if straight_high:
            return HandValue(
                HandRank.STRAIGHT,
                (straight_high,),
            )

        # Three of a Kind
        if groups[0][1] == 3:
            triple = groups[0][0]

            kickers = sorted(
                (value for value in values if value != triple),
                reverse=True,
            )

            return HandValue(
                HandRank.THREE_OF_A_KIND,
                (triple, *kickers),
            )

        pairs = sorted(
            (value for value, count in counts.items() if count == 2),
            reverse=True,
        )

        # Two Pair
        if len(pairs) == 2:
            kicker = next(value for value in values if value not in pairs)

            return HandValue(
                HandRank.TWO_PAIR,
                (pairs[0], pairs[1], kicker),
            )

        # One Pair
        if len(pairs) == 1:
            pair = pairs[0]

            kickers = sorted(
                (value for value in values if value != pair),
                reverse=True,
            )

            return HandValue(
                HandRank.ONE_PAIR,
                (pair, *kickers),
            )

        # High Card
        return HandValue(
            HandRank.HIGH_CARD,
            tuple(values),
        )

    @classmethod
    def evaluate(cls, cards: list[Card]) -> HandValue:

        if not 5 <= len(cards) <= 7:
            raise ValueError("Hand must contain five to seven cards.")

        if len(cards) != len(set(cards)):
            raise ValueError("Duplicate cards are not allowed.")

        return max(
            cls.evaluate_five(list(combo))
            for combo in combinations(cards, 5)
        )

    @classmethod
    def evaluate_holdem(
        cls,
        hole_cards: list[Card],
        community_cards: list[Card],
    ) -> HandValue:

        if len(hole_cards) != 2:
            raise ValueError("Texas Hold'em requires two private cards.")

        if not 3 <= len(community_cards) <= 5:
            raise ValueError("Three to five community cards are required.")

        return cls.evaluate(hole_cards + community_cards)