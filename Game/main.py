# main.py

import logging

from nicegui import app, ui

from config import APP_CONFIG, GAME_CONFIG

from frontend.lobby import register_pages

from services.game_service import GameService

from variants.texas_holdem import TexasHoldemVariant


# --------------------------------------------------
# Logging Configuration
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# Initialize Poker Variant
# --------------------------------------------------

variant = TexasHoldemVariant()


# --------------------------------------------------
# Initialize Game Service
# --------------------------------------------------

game_service = GameService(
    config=GAME_CONFIG,
    variant=variant,
)


# --------------------------------------------------
# Health Check Endpoint
# --------------------------------------------------

@app.get("/health")
def health_check() -> dict:

    return {
        "status": "healthy",
        "application": APP_CONFIG.app_name,
        "version": APP_CONFIG.app_version,
        "variant": variant.name,
    }


# --------------------------------------------------
# Game Configuration Endpoint
# --------------------------------------------------

@app.get("/api/config")
def get_game_configuration() -> dict:

    return {
        "variant": variant.get_metadata(),
        "starting_chips": GAME_CONFIG.starting_chips,
        "small_blind": GAME_CONFIG.small_blind,
        "big_blind": GAME_CONFIG.big_blind,
        "min_players": GAME_CONFIG.min_players,
        "max_players": GAME_CONFIG.max_players,
        "betting_type": GAME_CONFIG.betting_type,
        "currency": "virtual_chips",
    }


# --------------------------------------------------
# Application Lifecycle
# --------------------------------------------------

@app.on_startup
def on_startup() -> None:

    logger.info("Starting %s", APP_CONFIG.app_name)

    logger.info(
        "Application version: %s",
        APP_CONFIG.app_version,
    )

    logger.info(
        "Poker variant: %s",
        variant.name,
    )

    logger.info(
        "Starting chips: %s",
        GAME_CONFIG.starting_chips,
    )

    logger.info(
        "Blinds: %s / %s",
        GAME_CONFIG.small_blind,
        GAME_CONFIG.big_blind,
    )

    logger.info(
        "Server address: http://%s:%s",
        APP_CONFIG.host,
        APP_CONFIG.port,
    )


@app.on_shutdown
def on_shutdown() -> None:

    logger.info(
        "Shutting down %s",
        APP_CONFIG.app_name,
    )


# --------------------------------------------------
# Register Frontend Pages and Static Assets
# --------------------------------------------------

register_pages(
    service=game_service,
)


# --------------------------------------------------
# Application Entry Point
# --------------------------------------------------

def main() -> None:

    ui.run(
        title=APP_CONFIG.app_name,
        host=APP_CONFIG.host,
        port=APP_CONFIG.port,
        reload=APP_CONFIG.reload,
        show=APP_CONFIG.show_browser,
        dark=APP_CONFIG.dark_mode,
        favicon="♠",
    )


if __name__ in {"__main__", "__mp_main__"}:

    main()