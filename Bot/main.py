import argparse
import json
import logging
import re

from pathlib import Path

from agent.bot import PokerBot
from agent.controller import GameController

from config import (
    BotConfig,
    LOG_DIR,
    validate_game_url,
)

from data_collection.event_logger import (
    EventLogger,
)

from data_collection.dataset_exporter import (
    DatasetExporter,
)

from evaluation.performance import (
    PerformanceEvaluator,
)



def configure_logging():

    directory = (
        LOG_DIR / "application"
    )

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    logging.basicConfig(
        level=logging.INFO,

        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(name)s | "
            "%(message)s"
        ),

        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(
                directory / "bot.log",
                encoding="utf-8",
            ),
        ],
    )


logger = logging.getLogger(__name__)


def parse_arguments():

    parser = argparse.ArgumentParser(
        description=(
            "Independent poker research bot "
            "for the local virtual-chip poker game."
        )
    )

    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Local poker application URL",
    )

    parser.add_argument(
        "--room-id",
        type=str,
        default=None,
        help="Existing poker room ID",
    )

    parser.add_argument(
        "--create",
        action="store_true",
        help="Create a room instead of joining one",
    )

    parser.add_argument(
        "--player-name",
        type=str,
        default="PokerBot_01",
    )

    parser.add_argument(
        "--simulations",
        type=int,
        default=2000,
    )

    parser.add_argument(
        "--aggression",
        type=float,
        default=0.65,
    )

    parser.add_argument(
        "--max-hands",
        type=int,
        default=0,
        help="Zero means no configured hand limit",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--headless",
        action="store_true",
    )

    parser.add_argument(
        "--next-hand-delay",
        type=float,
        default=3.0,
        help="Seconds to keep the result visible before starting the next hand",
    )

    parser.add_argument(
        "--no-auto-next",
        action="store_true",
    )

    parser.add_argument(
        "--no-screenshots",
        action="store_true",
    )

    return parser.parse_args()


def validate_room_id(
    room_id: str,
) -> str:

    room_id = room_id.strip().upper()

    if not re.fullmatch(
        r"[A-F0-9]{12}",
        room_id,
    ):

        raise ValueError(
            "Expected a 12-character hexadecimal room ID."
        )

    return room_id


def main():

    configure_logging()

    args = parse_arguments()

    if args.create and args.room_id:

        raise ValueError(
            "Use either --create or --room-id, not both."
        )

    url = args.url

    if not url:

        url = input(
            "Poker Game URL "
            "[http://127.0.0.1:8080]: "
        ).strip()

        if not url:

            url = (
                "http://127.0.0.1:8080"
            )

    url = validate_game_url(url)

    player_name = args.player_name.strip()

    if not player_name.startswith("PokerBot_"):

        raise ValueError(
            "Use an explicitly identifiable bot name, "
            "such as PokerBot_01."
        )

    config = BotConfig(
        player_name=player_name,

        headless=args.headless,

        simulation_count=args.simulations,

        aggression=args.aggression,

        random_seed=args.seed,

        max_hands=args.max_hands,

        auto_next_hand=(
            not args.no_auto_next
        ),
        next_hand_delay=args.next_hand_delay,

        save_screenshots=(
            not args.no_screenshots
        ),
    )

    controller = GameController(
        config
    )

    event_logger = None

    try:

        room_id = args.room_id

        if not args.create:

            if not room_id:

                room_id = input(
                    "Enter Room ID: "
                ).strip()

            room_id = validate_room_id(
                room_id
            )

        logger.info(
            "Starting independent poker bot."
        )

        logger.info(
            "Game URL: %s",
            url,
        )

        logger.info(
            "Player name: %s",
            config.player_name,
        )

        controller.start(url)

        if args.create:

            room_id = validate_room_id(controller.create_room())

        else:

            controller.join_room(
                room_id
            )

        logger.info(
            "Connected to room: %s",
            room_id,
        )

        event_logger = EventLogger(
            room_id=room_id
        )

        logger.info(
            "Session ID: %s",
            event_logger.session_id,
        )

        event_logger.write(
            stream="sessions",
            event="room_connected",
            payload={
                "url": url,
                "player_name": config.player_name,
                "created_room": args.create,
            },
        )

        bot = PokerBot(
            config=config,
            controller=controller,
            event_logger=event_logger,
        )

        logger.info("Waiting for both player seats to be filled in room %s", room_id)
        controller.wait_for_opponent()
        logger.info("Both seats filled. Starting gameplay.")
        bot.run()

    except KeyboardInterrupt:

        logger.info(
            "Bot stopped manually."
        )

    except Exception as error:

        logger.exception(
            "Poker bot terminated: %s",
            error,
        )

        if event_logger is not None:

            event_logger.log_error(
                message=str(error),
                exception_type=type(error).__name__,
            )

        raise

    finally:

        try:

            controller.close()

        finally:

            if event_logger is not None:

                session_id = (
                    event_logger.session_id
                )

                dataset_summary = (
                    DatasetExporter().export(
                        session_id
                    )
                )

                performance_summary = (
                    PerformanceEvaluator().evaluate(
                        session_id
                    )
                )

                print(
                    "\n"
                    + "=" * 60
                )

                print(
                    "POKER BOT PERFORMANCE"
                )

                print(
                    "=" * 60
                )

                print(
                    json.dumps(
                        performance_summary,
                        indent=4,
                    )
                )

                print(
                    "\nDATASET EXPORT"
                )

                print(
                    json.dumps(
                        dataset_summary,
                        indent=4,
                    )
                )


if __name__ == "__main__":

    main()