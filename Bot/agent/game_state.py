from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GameState:

    hand_number: int
    stage: str

    own_cards: tuple[str, ...]
    community_cards: tuple[str, ...]

    # Empty until opponent cards are visibly revealed.
    opponent_cards: tuple[str, ...]

    own_chips: int
    opponent_chips: int | None

    pot: int

    small_blind: int
    big_blind: int

    own_round_bet: int | None
    opponent_round_bet: int | None

    to_call: int | None

    minimum_bet_to: int | None
    maximum_bet_to: int | None

    is_our_turn: bool

    legal_actions: tuple[str, ...]

    # win, loss, tie, or None
    outcome: str | None

    match_over: bool

    card_confidence: float | None
    ocr_confidence: float

    visible_history: tuple[str, ...]
    raw_text: str

    observed_at: str

    def to_dict(self) -> dict:

        return asdict(self)

    def signature(self) -> tuple:
        """
        Used to detect state changes and prevent duplicate actions.
        """

        return (
            self.hand_number,
            self.stage,
            self.own_cards,
            self.community_cards,
            self.opponent_cards,
            self.own_chips,
            self.opponent_chips,
            self.pot,
            self.own_round_bet,
            self.opponent_round_bet,
            self.to_call,
            self.minimum_bet_to,
            self.maximum_bet_to,
            self.is_our_turn,
            self.legal_actions,
            self.outcome,
            self.match_over,
        )

    def decision_features(self) -> dict:
        """
        Only information observable before taking a decision.

        Final outcomes and showdown cards are intentionally excluded.
        """

        return {
            "hand_number": self.hand_number,
            "stage": self.stage,
            "own_cards": list(self.own_cards),
            "community_cards": list(self.community_cards),
            "own_chips": self.own_chips,
            "opponent_chips": self.opponent_chips,
            "pot": self.pot,
            "small_blind": self.small_blind,
            "big_blind": self.big_blind,
            "own_round_bet": self.own_round_bet,
            "opponent_round_bet": self.opponent_round_bet,
            "to_call": self.to_call,
            "minimum_bet_to": self.minimum_bet_to,
            "maximum_bet_to": self.maximum_bet_to,
            "legal_actions": list(self.legal_actions),
            "visible_history": list(self.visible_history),
            "card_confidence": self.card_confidence,
            "ocr_confidence": self.ocr_confidence,
        }