import os

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"

TEMPLATE_DIR = ASSETS_DIR / "card_templates"

LOG_DIR = BASE_DIR / "logs"

DATASET_DIR = BASE_DIR / "datasets"


CARD_RANKS = "23456789TJQKA"

CARD_SUITS = "SHDC"


CARD_CODES = tuple(
    rank + suit
    for suit in CARD_SUITS
    for rank in CARD_RANKS
)


@dataclass(frozen=True)
class BotConfig:

    player_name: str = "PokerBot_01"

    # ----------------------------------------------
    # Browser configuration
    # ----------------------------------------------

    headless: bool = False

    viewport_width: int = 1120

    viewport_height: int = 640

    # ----------------------------------------------
    # Observation configuration
    # ----------------------------------------------

    polling_interval: float = 0.5

    stable_observations: int = 2

    # ----------------------------------------------
    # Card recognition
    # ----------------------------------------------

    minimum_card_confidence: float = 0.65

    minimum_card_margin: float = 0.025

    # ----------------------------------------------
    # Simulation
    # ----------------------------------------------

    simulation_count: int = 2000

    random_seed: int | None = None

    # ----------------------------------------------
    # Strategy configuration
    # ----------------------------------------------

    aggression: float = 0.65

    # ----------------------------------------------
    # Game configuration
    # ----------------------------------------------

    auto_next_hand: bool = True

    next_hand_delay: float = 3.0

    max_hands: int = 0

    # ----------------------------------------------
    # Error handling
    # ----------------------------------------------

    maximum_consecutive_errors: int = 15

    action_timeout: float = 30.0

    # ----------------------------------------------
    # Logging
    # ----------------------------------------------

    save_screenshots: bool = True

    # ----------------------------------------------
    # OCR configuration
    # ----------------------------------------------

    tesseract_path: str = os.getenv(
        "TESSERACT_CMD",
        "",
    )

    def __post_init__(self):

        if not 0 <= self.aggression <= 1:

            raise ValueError(
                "Aggression must be between 0 and 1."
            )

        if self.simulation_count < 1:

            raise ValueError(
                "Simulation count must be positive."
            )

        if self.polling_interval <= 0:

            raise ValueError(
                "Polling interval must be positive."
            )

        if self.stable_observations < 1:

            raise ValueError(
                "Stable observations must be positive."
            )

        if self.next_hand_delay < 0:

            raise ValueError(
                "Next hand delay cannot be negative."
            )

        if self.max_hands < 0:

            raise ValueError(
                "Maximum hands cannot be negative."
            )


def validate_game_url(url: str) -> str:

    """
    Restrict this prototype to our local poker application.
    """

    url = url.strip()

    parsed = urlsplit(url)

    if parsed.scheme != "http":

        raise ValueError(
            "Use the HTTP URL of the local poker game."
        )

    if parsed.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):

        raise ValueError(
            "This bot is restricted to the local test game."
        )

    if parsed.username or parsed.password:

        raise ValueError(
            "Credentials must not be included in the URL."
        )

    if parsed.path not in ("", "/"):

        raise ValueError(
            "Provide the application's root URL."
        )

    if parsed.query or parsed.fragment:

        raise ValueError(
            "URL must not contain query parameters "
            "or fragments."
        )

    return url.rstrip("/")