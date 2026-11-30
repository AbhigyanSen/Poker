# engine/game_state.py

from dataclasses import dataclass, field

from engine.card import Card
from engine.enums import GameStage


@dataclass
class GameState:
    hand_number: int = 0
    version: int = 0

    stage: GameStage = GameStage.WAITING

    community_cards: list[Card] = field(default_factory=list)

    current_player_id: str | None = None
    current_bet: int = 0

    winner_ids: list[str] = field(default_factory=list)
    payouts: dict[str, int] = field(default_factory=dict)

    hand_results: dict[str, str] = field(default_factory=dict)

    last_pot: int = 0
    showdown: bool = False

    logs: list[str] = field(default_factory=list)

    def add_log(self, message: str) -> None:
        self.logs.append(message)

    def increment_version(self) -> None:
        self.version += 1

    def reset_for_new_hand(self) -> None:
        self.hand_number += 1

        self.stage = GameStage.PRE_FLOP
        self.community_cards.clear()

        self.current_player_id = None
        self.current_bet = 0

        self.winner_ids.clear()
        self.payouts.clear()
        self.hand_results.clear()

        self.last_pot = 0
        self.showdown = False

        self.logs.clear()

    @property
    def is_completed(self) -> bool:
        return self.stage == GameStage.COMPLETED