# services/session_manager.py

from dataclasses import dataclass
from secrets import token_urlsafe
from threading import RLock


@dataclass(frozen=True, slots=True)
class PlayerSession:
    room_id: str
    player_id: str
    token: str


class SessionManager:

    def __init__(self) -> None:

        self._sessions: dict[str, PlayerSession] = {}
        self._lock = RLock()

    @staticmethod
    def normalize_room_id(room_id: str) -> str:

        return room_id.strip().upper()

    def create_session(
        self,
        room_id: str,
        player_id: str,
    ) -> PlayerSession:

        room_id = self.normalize_room_id(room_id)

        with self._lock:

            token = token_urlsafe(32)

            while token in self._sessions:
                token = token_urlsafe(32)

            session = PlayerSession(
                room_id=room_id,
                player_id=player_id,
                token=token,
            )

            self._sessions[token] = session

            return session

    def get_session(
        self,
        room_id: str,
        token: str,
    ) -> PlayerSession:

        room_id = self.normalize_room_id(room_id)

        with self._lock:

            session = self._sessions.get(token)

            if session is None or session.room_id != room_id:

                raise ValueError(
                    "Invalid room ID or reconnect key."
                )

            return session

    def revoke_session(self, token: str) -> None:

        with self._lock:

            self._sessions.pop(token, None)

    def revoke_room_sessions(self, room_id: str) -> None:

        room_id = self.normalize_room_id(room_id)

        with self._lock:

            tokens = [
                token
                for token, session in self._sessions.items()
                if session.room_id == room_id
            ]

            for token in tokens:

                del self._sessions[token]

    @property
    def active_session_count(self) -> int:

        with self._lock:

            return len(self._sessions)