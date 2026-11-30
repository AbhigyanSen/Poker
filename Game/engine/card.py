# engine/card.py

from dataclasses import dataclass

from engine.enums import Rank, Suit


@dataclass(frozen=True, slots=True)
class Card:
    rank: Rank
    suit: Suit

    @property
    def rank_symbol(self) -> str:
        symbols = {
            Rank.TEN: "T",
            Rank.JACK: "J",
            Rank.QUEEN: "Q",
            Rank.KING: "K",
            Rank.ACE: "A",
        }

        return symbols.get(self.rank, str(self.rank.value))

    @property
    def suit_symbol(self) -> str:
        symbols = {
            Suit.SPADES: "♠",
            Suit.HEARTS: "♥",
            Suit.DIAMONDS: "♦",
            Suit.CLUBS: "♣",
        }

        return symbols[self.suit]

    @property
    def color(self) -> str:
        return (
            "red"
            if self.suit in (Suit.HEARTS, Suit.DIAMONDS)
            else "black"
        )

    @property
    def code(self) -> str:
        return f"{self.rank_symbol}{self.suit.value}"

    def __str__(self) -> str:
        rank = "10" if self.rank == Rank.TEN else self.rank_symbol
        return f"{rank}{self.suit_symbol}"

    def to_dict(self) -> dict:
        return {
            "rank": self.rank.value,
            "suit": self.suit.value,
            "symbol": str(self),
            "code": self.code,
            "color": self.color,
        }

    @classmethod
    def from_code(cls, code: str) -> "Card":
        code = code.strip().upper()

        if len(code) not in (2, 3):
            raise ValueError(f"Invalid card code: {code}")

        rank_symbol = code[:-1]
        suit_symbol = code[-1]

        rank_mapping = {
            "T": 10,
            "J": 11,
            "Q": 12,
            "K": 13,
            "A": 14,
        }

        if rank_symbol in rank_mapping:
            rank_value = rank_mapping[rank_symbol]
        else:
            rank_value = int(rank_symbol)

        return cls(
            rank=Rank(rank_value),
            suit=Suit(suit_symbol),
        )