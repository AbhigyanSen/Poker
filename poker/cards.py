"""Cards are small ints: card = rank * 4 + suit, rank 2..14 (A=14), suit 0..3."""

RANKS = "23456789TJQKA"
SUITS = "cdhs"  # clubs, diamonds, hearts, spades

FULL_DECK = [r * 4 + s for r in range(2, 15) for s in range(4)]


def rank_of(card: int) -> int:
    return card >> 2


def suit_of(card: int) -> int:
    return card & 3


def to_str(card: int) -> str:
    return RANKS[rank_of(card) - 2] + SUITS[suit_of(card)]


def from_str(text: str) -> int:
    text = text.strip()
    if len(text) != 2:
        raise ValueError(f"Bad card: {text!r}")
    r, s = text[0].upper(), text[1].lower()
    if r not in RANKS or s not in SUITS:
        raise ValueError(f"Bad card: {text!r}")
    return (RANKS.index(r) + 2) * 4 + SUITS.index(s)


def to_strs(cards) -> list[str]:
    return [to_str(c) for c in cards]


def from_strs(texts) -> list[int]:
    return [from_str(t) for t in texts]
