# engine/table.py

from dataclasses import dataclass, field

from engine.player import Player


@dataclass
class Table:
    table_id: str
    players: list[Player] = field(default_factory=list)

    small_blind: int = 5
    big_blind: int = 10
    dealer_index: int = 0
    max_players: int = 2

    def __post_init__(self) -> None:
        if self.max_players != 2:
            raise ValueError("Phase 1 supports heads-up poker only.")

        if not 0 < self.small_blind < self.big_blind:
            raise ValueError("Invalid blind configuration.")

        if len(self.players) > self.max_players:
            raise ValueError("Too many players.")

        ids = [player.player_id for player in self.players]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate player IDs.")

    def add_player(self, player: Player) -> None:
        if self.is_full:
            raise ValueError("Table is full.")

        if any(p.player_id == player.player_id for p in self.players):
            raise ValueError("Player already exists.")

        self.players.append(player)

    def get_player(self, player_id: str) -> Player:
        for player in self.players:
            if player.player_id == player_id:
                return player

        raise ValueError("Player not found.")

    def get_opponent(self, player_id: str) -> Player:
        self.get_player(player_id)

        for player in self.players:
            if player.player_id != player_id:
                return player

        raise ValueError("Opponent not found.")

    @property
    def is_full(self) -> bool:
        return len(self.players) == self.max_players

    @property
    def dealer(self) -> Player:
        return self.players[self.dealer_index]

    @property
    def small_blind_player(self) -> Player:
        # In heads-up poker, the dealer posts the small blind.
        return self.dealer

    @property
    def big_blind_player(self) -> Player:
        return self.players[(self.dealer_index + 1) % 2]

    def rotate_dealer(self) -> None:
        self.dealer_index = (self.dealer_index + 1) % 2

    @property
    def can_start_hand(self) -> bool:
        return self.is_full and all(p.chips > 0 for p in self.players)