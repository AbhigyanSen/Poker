# config.py

import os

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GameConfig:

    # Poker configuration

    starting_chips: int = 1000

    small_blind: int = 5
    big_blind: int = 10

    min_players: int = 2
    max_players: int = 2

    max_rooms: int = 100

    variant: str = "texas_holdem"

    betting_type: str = "no_limit"

    def __post_init__(self) -> None:

        integer_fields = (
            "starting_chips",
            "small_blind",
            "big_blind",
            "min_players",
            "max_players",
            "max_rooms",
        )

        for field_name in integer_fields:

            value = getattr(self, field_name)

            if type(value) is not int or value <= 0:

                raise ValueError(
                    f"{field_name} must be a positive integer."
                )

        if not 0 < self.small_blind < self.big_blind:

            raise ValueError(
                "Small blind must be less than big blind."
            )

        if self.starting_chips < self.big_blind:

            raise ValueError(
                "Starting chips must be at least the big blind."
            )

        if self.min_players != 2 or self.max_players != 2:

            raise ValueError(
                "Only two-player poker is currently supported."
            )

        if self.variant != "texas_holdem":

            raise ValueError(
                "Only Texas Hold'em is currently supported."
            )

        if self.betting_type != "no_limit":

            raise ValueError(
                "Only no-limit betting is currently supported."
            )


@dataclass(frozen=True, slots=True)
class AppConfig:

    app_name: str = "Poker Arena"

    app_version: str = "1.0.0"

    host: str = "127.0.0.1"

    port: int = 8080

    reload: bool = False

    show_browser: bool = True

    dark_mode: bool = True

    def __post_init__(self) -> None:

        if not self.host.strip():

            raise ValueError("Host cannot be empty.")

        if type(self.port) is not int or not 1 <= self.port <= 65535:

            raise ValueError("Invalid server port.")

    @classmethod
    def from_env(cls) -> "AppConfig":

        return cls(
            host=os.getenv(
                "POKER_HOST",
                "127.0.0.1",
            ),
            port=int(
                os.getenv("POKER_PORT", "8080")
            ),
            show_browser=(
                os.getenv("POKER_SHOW_BROWSER", "true").lower()
                in ("true", "1", "yes")
            ),
        )


GAME_CONFIG = GameConfig()

APP_CONFIG = AppConfig.from_env()