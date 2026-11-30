# frontend/__init__.py

from typing import Protocol


class SeatSession(Protocol):

    @property
    def room_id(self) -> str:
        ...

    @property
    def player_id(self) -> str:
        ...

    @property
    def token(self) -> str:
        ...


class GameServiceProtocol(Protocol):
    """
    Service contract for the frontend.

    The concrete implementation will be added inside
    the services/ directory in the next development phase.

    The service must authenticate tokens, serialize actions
    using a per-room lock and reject stale game versions.
    """

    def create_room(
        self,
        player_name: str,
    ) -> SeatSession:
        ...

    def join_room(
        self,
        room_id: str,
        player_name: str,
    ) -> SeatSession:
        ...

    def resume_room(
        self,
        room_id: str,
        token: str,
    ) -> SeatSession:
        ...

    def get_view(
        self,
        room_id: str,
        token: str,
    ) -> dict:
        ...

    def act(
        self,
        room_id: str,
        token: str,
        action: str,
        amount: int | None,
        expected_version: int,
    ) -> None:
        ...

    def next_hand(
        self,
        room_id: str,
        token: str,
        expected_version: int,
    ) -> None:
        ...