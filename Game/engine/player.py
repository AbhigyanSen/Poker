# engine/player.py

from dataclasses import dataclass, field

from engine.card import Card
from engine.enums import PlayerStatus


@dataclass
class Player:
    player_id: str
    name: str
    chips: int = 1000

    hole_cards: list[Card] = field(default_factory=list)
    status: PlayerStatus = PlayerStatus.ACTIVE

    current_bet: int = 0
    total_contribution: int = 0

    def __post_init__(self) -> None:
        if type(self.chips) is not int or self.chips < 0:
            raise ValueError("Chips must be a non-negative integer.")

        if self.chips == 0:
            self.status = PlayerStatus.ELIMINATED

    def reset_for_new_hand(self) -> None:
        self.hole_cards.clear()
        self.current_bet = 0
        self.total_contribution = 0

        self.status = (
            PlayerStatus.ACTIVE
            if self.chips > 0
            else PlayerStatus.ELIMINATED
        )

    def reset_for_new_round(self) -> None:
        self.current_bet = 0

    def receive_cards(self, cards: list[Card]) -> None:
        self.hole_cards.extend(cards)

    def commit_chips(self, amount: int) -> int:
        if type(amount) is not int or amount < 0:
            raise ValueError("Bet amount must be a non-negative integer.")

        if self.status != PlayerStatus.ACTIVE:
            raise ValueError("Player cannot commit chips.")

        if amount > self.chips:
            raise ValueError("Insufficient chips.")

        self.chips -= amount
        self.current_bet += amount
        self.total_contribution += amount

        if self.chips == 0:
            self.status = PlayerStatus.ALL_IN

        return amount

    def refund_chips(self, amount: int) -> None:
        if (
            type(amount) is not int
            or amount < 0
            or amount > self.total_contribution
        ):
            raise ValueError("Invalid refund amount.")

        self.chips += amount
        self.total_contribution -= amount
        self.current_bet = max(0, self.current_bet - amount)

        if self.status == PlayerStatus.ALL_IN and self.chips > 0:
            self.status = PlayerStatus.ACTIVE

    def receive_winnings(self, amount: int) -> None:
        if type(amount) is not int or amount < 0:
            raise ValueError("Invalid winnings amount.")

        self.chips += amount

    def fold(self) -> None:
        self.status = PlayerStatus.FOLDED

    @property
    def is_active(self) -> bool:
        return self.status == PlayerStatus.ACTIVE

    @property
    def is_all_in(self) -> bool:
        return self.status == PlayerStatus.ALL_IN

    @property
    def is_folded(self) -> bool:
        return self.status == PlayerStatus.FOLDED

    def to_public_dict(self, reveal_cards: bool = False) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "chips": self.chips,
            "status": self.status.value,
            "current_bet": self.current_bet,
            "total_contribution": self.total_contribution,
            "hole_cards": (
                [card.to_dict() for card in self.hole_cards]
                if reveal_cards
                else [None] * len(self.hole_cards)
            ),
        }