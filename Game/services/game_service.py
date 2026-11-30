# services/game_service.py

from uuid import uuid4

from config import GameConfig
from engine.enums import GameStage, PlayerAction
from engine.player import Player

from services.room_manager import GameRoom, RoomManager
from services.session_manager import PlayerSession, SessionManager

from variants.base import PokerVariant


class GameService:

    def __init__(
        self,
        config: GameConfig | None = None,
        variant: PokerVariant | None = None,
    ) -> None:

        self.config = (
            config if config is not None else GameConfig()
        )

        self.room_manager = RoomManager(
            config=self.config,
            variant=variant,
        )

        self.session_manager = SessionManager()

    @staticmethod
    def _validate_player_name(player_name: str) -> str:

        if not isinstance(player_name, str):
            raise ValueError("Invalid player name.")

        player_name = player_name.strip()

        if not player_name:
            raise ValueError("Player name is required.")

        if len(player_name) > 30:
            raise ValueError(
                "Player name cannot exceed 30 characters."
            )

        if not player_name.isprintable():
            raise ValueError(
                "Player name contains invalid characters."
            )

        return player_name

    def _create_player(self, player_name: str) -> Player:

        player_name = self._validate_player_name(
            player_name
        )

        return Player(
            player_id=uuid4().hex,
            name=player_name,
            chips=self.config.starting_chips,
        )

    def _authenticate(
        self,
        room_id: str,
        token: str,
    ) -> tuple[GameRoom, PlayerSession]:

        session = self.session_manager.get_session(
            room_id=room_id,
            token=token,
        )

        room = self.room_manager.get_room(
            room_id=session.room_id,
        )

        return room, session

    @staticmethod
    def _validate_version(
        room: GameRoom,
        expected_version: int,
    ) -> None:

        if type(expected_version) is not int:
            raise ValueError("Invalid game state version.")

        if room.engine.state.version != expected_version:

            raise ValueError(
                "Game state has changed. Refresh and try again."
            )

    def create_room(
        self,
        player_name: str,
    ) -> PlayerSession:

        player = self._create_player(player_name)

        room = self.room_manager.create_room(
            initial_player=player,
        )

        with room.lock:

            session = self.session_manager.create_session(
                room_id=room.room_id,
                player_id=player.player_id,
            )

            return session

    def join_room(
        self,
        room_id: str,
        player_name: str,
    ) -> PlayerSession:

        player_name = self._validate_player_name(
            player_name
        )

        room = self.room_manager.get_room(room_id)

        with room.lock:

            if room.is_full:

                raise ValueError(
                    "This game room is already full."
                )

            if room.engine.state.stage != GameStage.WAITING:

                raise ValueError(
                    "This game has already started."
                )

            existing_names = {
                player.name.casefold()
                for player in room.engine.table.players
            }

            if player_name.casefold() in existing_names:

                raise ValueError(
                    "Please choose a different player name."
                )

            player = self._create_player(player_name)

            room.engine.add_player(player)

            session = self.session_manager.create_session(
                room_id=room.room_id,
                player_id=player.player_id,
            )

            # Start the first hand automatically when
            # both players have joined (human or bot).

            if room.is_full:

                room.engine.start_hand()

            return session

    def resume_room(
        self,
        room_id: str,
        token: str,
    ) -> PlayerSession:

        room, session = self._authenticate(
            room_id=room_id,
            token=token,
        )

        with room.lock:

            room.engine.table.get_player(
                session.player_id
            )

            return session

    def get_view(
        self,
        room_id: str,
        token: str,
    ) -> dict:

        room, session = self._authenticate(
            room_id=room_id,
            token=token,
        )

        with room.lock:

            # Only return the authenticated player's
            # sanitized view of the game state.

            return room.engine.get_player_view(
                player_id=session.player_id,
            )

    def act(
        self,
        room_id: str,
        token: str,
        action: str,
        amount: int | None,
        expected_version: int,
    ) -> None:

        room, session = self._authenticate(
            room_id=room_id,
            token=token,
        )

        with room.lock:

            self._validate_version(
                room=room,
                expected_version=expected_version,
            )

            try:

                player_action = PlayerAction(action)

            except (ValueError, TypeError):

                raise ValueError(
                    "Invalid player action."
                ) from None

            if player_action in (
                PlayerAction.BET,
                PlayerAction.RAISE,
            ):

                if type(amount) is not int or amount <= 0:

                    raise ValueError(
                        "A positive integer bet amount is required."
                    )

            elif amount is not None:

                raise ValueError(
                    "This action does not require a bet amount."
                )

            room.engine.perform_action(
                player_id=session.player_id,
                action=player_action,
                amount=amount,
                expected_version=expected_version,
            )

    def next_hand(
        self,
        room_id: str,
        token: str,
        expected_version: int,
    ) -> None:

        room, session = self._authenticate(
            room_id=room_id,
            token=token,
        )

        with room.lock:

            room.engine.table.get_player(
                session.player_id
            )

            self._validate_version(
                room=room,
                expected_version=expected_version,
            )

            if room.engine.state.stage != GameStage.COMPLETED:

                raise ValueError(
                    "The current hand has not completed."
                )

            if not room.engine.table.can_start_hand:

                raise ValueError(
                    "The match is over. Create a new game."
                )

            room.engine.start_hand()