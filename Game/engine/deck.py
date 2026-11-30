# engine/deck.py

from random import SystemRandom

from engine.card import Card
from engine.enums import Rank, Suit


class Deck:

    def __init__(self) -> None:
        self.cards: list[Card] = []
        self._random = SystemRandom()
        self.reset()

    def reset(self) -> None:
        self.cards = [
            Card(rank=rank, suit=suit)
            for suit in Suit
            for rank in Rank
        ]

    def shuffle(self) -> None:
        self._random.shuffle(self.cards)

    def draw(self, count: int = 1) -> list[Card]:
        if count < 1:
            raise ValueError("Draw count must be positive.")

        if count > len(self.cards):
            raise ValueError("Not enough cards remaining in deck.")

        return [self.cards.pop() for _ in range(count)]

    def burn(self) -> None:
        self.draw(1)

    @property
    def remaining(self) -> int:
        return len(self.cards)

    def __len__(self) -> int:
        return len(self.cards)