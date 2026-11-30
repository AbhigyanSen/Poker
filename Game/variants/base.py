# variants/base.py

from abc import ABC, abstractmethod

from engine.game_engine import GameEngine


class PokerVariant(ABC):
    """
    Base interface for supported poker variants.

    Currently acts as an engine factory.

    Additional variants will require their own compatible
    game engines, betting rules and hand evaluators.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def code(self) -> str:
        ...

    @property
    @abstractmethod
    def hole_card_count(self) -> int:
        ...

    @property
    @abstractmethod
    def community_card_count(self) -> int:
        ...

    @property
    @abstractmethod
    def min_players(self) -> int:
        ...

    @property
    @abstractmethod
    def max_players(self) -> int:
        ...

    @abstractmethod
    def create_engine(
        self,
        table_id: str,
        small_blind: int,
        big_blind: int,
    ) -> GameEngine:
        ...

    def get_metadata(self) -> dict:

        return {
            "name": self.name,
            "code": self.code,
            "hole_card_count": self.hole_card_count,
            "community_card_count": self.community_card_count,
            "min_players": self.min_players,
            "max_players": self.max_players,
        }