# services/room_manager.py

from dataclasses import dataclass, field
from datetime import datetime, timezone
from secrets import token_hex
from threading import RLock

from config import GameConfig
from engine.game_engine import GameEngine
from engine.player import Player
from variants.base import PokerVariant
from variants.texas_holdem import TexasHoldemVariant


@dataclass
class GameRoom:

    room_id: str
    engine: GameEngine

    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    lock: RLock = field(
        default_factory=RLock,
        repr=False,
        compare=False,
    )

    @property
    def is_full(self) -> bool:

        return self.engine.table.is_full

    @property
    def player_count(self) -> int:

        return len(self.engine.table.players)


class RoomManager:

    def __init__(
        self,
        config: GameConfig,
        variant: PokerVariant | None = None,
    ) -> None:

        self.config = config

        self.variant = (
            variant
            if variant is not None
            else TexasHoldemVariant()
        )

        self._rooms: dict[str, GameRoom] = {}
        self._lock = RLock()

    @staticmethod
    def normalize_room_id(room_id: str) -> str:

        return room_id.strip().upper()

    def _generate_room_id(self) -> str:

        return token_hex(6).upper()

    def create_room(
        self,
        initial_player: Player,
    ) -> GameRoom:

        with self._lock:

            if len(self._rooms) >= self.config.max_rooms:

                raise ValueError(
                    "Maximum room capacity reached."
                )

            room_id = self._generate_room_id()

            while room_id in self._rooms:

                room_id = self._generate_room_id()

            engine = self.variant.create_engine(
                table_id=room_id,
                small_blind=self.config.small_blind,
                big_blind=self.config.big_blind,
            )

            engine.add_player(initial_player)

            room = GameRoom(
                room_id=room_id,
                engine=engine,
            )

            self._rooms[room_id] = room

            return room

    def get_room(self, room_id: str) -> GameRoom:

        room_id = self.normalize_room_id(room_id)

        with self._lock:

            room = self._rooms.get(room_id)

            if room is None:

                raise ValueError("Game room not found.")

            return room

    def room_exists(self, room_id: str) -> bool:

        room_id = self.normalize_room_id(room_id)

        with self._lock:

            return room_id in self._rooms

    @property
    def room_count(self) -> int:

        with self._lock:

            return len(self._rooms)