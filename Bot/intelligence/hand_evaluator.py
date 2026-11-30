from treys import Card, Evaluator

from config import CARD_CODES


class HandEvaluator:

    def __init__(self):

        self.evaluator = Evaluator()

    @staticmethod
    def encode(card: str) -> int:

        if card not in CARD_CODES:

            raise ValueError(
                f"Invalid poker card: {card}"
            )

        rank = card[0]
        suit = card[1].lower()

        return Card.new(
            rank + suit
        )

    def evaluate(
        self,
        hole_cards: tuple[str, ...],
        community_cards: tuple[str, ...],
    ) -> int:

        if len(hole_cards) != 2:

            raise ValueError(
                "Exactly two private cards are required."
            )

        if not 3 <= len(community_cards) <= 5:

            raise ValueError(
                "Three to five community cards are required."
            )

        cards = (
            hole_cards
            + community_cards
        )

        if len(cards) != len(set(cards)):

            raise ValueError(
                "Duplicate cards are not permitted."
            )

        hand = [
            self.encode(card)
            for card in hole_cards
        ]

        board = [
            self.encode(card)
            for card in community_cards
        ]

        # Lower Treys score means a stronger hand.

        return self.evaluator.evaluate(
            board,
            hand,
        )

    def hand_name(
        self,
        score: int,
    ) -> str:

        rank_class = (
            self.evaluator.get_rank_class(score)
        )

        return self.evaluator.class_to_string(
            rank_class
        )

    def describe(
        self,
        hole_cards: tuple[str, ...],
        community_cards: tuple[str, ...],
    ) -> dict:

        score = self.evaluate(
            hole_cards,
            community_cards,
        )

        return {
            "score": score,
            "hand_name": self.hand_name(score),
        }

    def compare(
        self,
        first_hand: tuple[str, ...],
        second_hand: tuple[str, ...],
        community_cards: tuple[str, ...],
    ) -> str:

        first_score = self.evaluate(
            first_hand,
            community_cards,
        )

        second_score = self.evaluate(
            second_hand,
            community_cards,
        )

        if first_score < second_score:
            return "win"

        if first_score > second_score:
            return "loss"

        return "tie"