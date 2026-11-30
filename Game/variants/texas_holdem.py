# variants/texas_holdem.py

from engine.game_engine import GameEngine
from engine.table import Table

from variants.base import PokerVariant


class TexasHoldemVariant(PokerVariant):
    """
    No-Limit Texas Hold'em.

    Supports two human players using virtual chips.

    Game rules and hand evaluation are implemented
    in the existing engine/ package.
    """

    @property
    def name(self) -> str:

        return "Texas Hold'em"

    @property
    def code(self) -> str:

        return "texas_holdem"

    @property
    def hole_card_count(self) -> int:

        return 2

    @property
    def community_card_count(self) -> int:

        return 5

    @property
    def min_players(self) -> int:

        return 2

    @property
    def max_players(self) -> int:

        return 2

    def create_engine(
        self,
        table_id: str,
        small_blind: int,
        big_blind: int,
    ) -> GameEngine:

        table = Table(
            table_id=table_id,
            players=[],
            small_blind=small_blind,
            big_blind=big_blind,
            max_players=self.max_players,
        )

        return GameEngine(table=table)