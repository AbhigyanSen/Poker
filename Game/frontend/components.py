# frontend/components.py

from nicegui import app, ui

from assets.cards.generate_cards import generate_cards


CARD_ASSET_URL = "/assets/cards"

STAGE_NAMES = {
    "waiting": "Waiting for opponent",
    "pre_flop": "Pre-Flop",
    "flop": "Flop",
    "turn": "Turn",
    "river": "River",
    "showdown": "Showdown",
    "completed": "Hand Completed",
}

ACTION_LABELS = {
    "fold": "Fold",
    "check": "Check",
    "call": "Call",
    "bet": "Bet",
    "raise": "Raise",
    "all_in": "All-in",
}

ACTION_COLORS = {
    "fold": "red-8",
    "check": "blue-8",
    "call": "blue-8",
    "bet": "green-8",
    "raise": "green-8",
    "all_in": "orange-9",
}

PLAYER_STATUS_COLORS = {
    "active": "green-8",
    "folded": "grey-7",
    "all_in": "orange-8",
    "eliminated": "red-8",
}

_assets_registered = False



def register_card_assets() -> None:

    global _assets_registered

    if _assets_registered:
        return

    directory = generate_cards()

    # Serve only SVG files, not the Python source files.
    for file_path in directory.glob("*.svg"):

        app.add_static_file(
            url_path=f"{CARD_ASSET_URL}/{file_path.name}",
            local_file=str(file_path),
        )

    _assets_registered = True



def render_card(
    card: dict | None = None,
    *,
    hidden: bool = False,
    empty: bool = False,
    large: bool = False,
) -> None:

    if empty:
        filename = "empty.svg"

    elif hidden or card is None:
        filename = "back.svg"

    else:
        filename = f"{card['code']}.svg"

    size_classes = (
        "w-16 sm:w-20"
        if large
        else "w-12 sm:w-16"
    )

    ui.image(
        f"{CARD_ASSET_URL}/{filename}"
    ).classes(
        f"{size_classes} shrink-0 rounded-md"
    ).props(
        "fit=contain no-spinner"
    )


def render_player(
    player: dict | None,
    *,
    current_player_id: str | None,
    winner_ids: list[str],
    hand_result: str | None = None,
) -> None:

    with ui.column().classes(
        "w-full items-center gap-2"
    ):

        if player is None:

            ui.icon("person_outline").classes(
                "text-4xl text-gray-400"
            )

            ui.label("Waiting for opponent...").classes(
                "text-gray-300"
            )

            return

        is_current = (
            player["player_id"] == current_player_id
        )

        is_winner = (
            player["player_id"] in winner_ids
        )

        with ui.row().classes(
            "items-center justify-center gap-2 flex-wrap"
        ):

            ui.icon("account_circle").classes(
                "text-3xl text-gray-200"
            )

            name = player["name"]

            if player["is_you"]:
                name += " (You)"

            ui.label(name).classes(
                "text-lg font-bold text-white"
            )

            if player["is_dealer"]:
                ui.badge("D", color="grey-8")

            if player["is_small_blind"]:
                ui.badge("SB", color="blue-8")

            if player["is_big_blind"]:
                ui.badge("BB", color="purple-8")

        with ui.row().classes(
            "items-center justify-center gap-2"
        ):

            ui.icon("toll").classes(
                "text-yellow-400 text-xl"
            )

            ui.label(
                f"{player['chips']:,} chips"
            ).classes(
                "text-yellow-300 font-semibold"
            )

        with ui.row().classes(
            "items-center justify-center gap-2"
        ):

            hole_cards = player["hole_cards"]

            if not hole_cards:

                render_card(empty=True)
                render_card(empty=True)

            else:

                for card in hole_cards:

                    render_card(
                        card=card,
                        hidden=card is None,
                        large=player["is_you"],
                    )

        if player["current_bet"] > 0:

            ui.label(
                f"Current bet: {player['current_bet']:,}"
            ).classes(
                "text-sm text-gray-300"
            )

        with ui.row().classes(
            "items-center justify-center gap-2"
        ):

            status = player["status"]

            ui.badge(
                status.replace("_", " ").title(),
                color=PLAYER_STATUS_COLORS.get(
                    status,
                    "grey-7",
                ),
            )

            if is_current:
                ui.badge("Current Turn", color="blue-8")

            if is_winner:
                ui.badge("Winner", color="amber-9")

        if hand_result:

            ui.label(hand_result).classes(
                "font-semibold text-yellow-200"
            )


def render_community_cards(
    community_cards: list[dict],
) -> None:

    with ui.row().classes(
        "items-center justify-center gap-1 sm:gap-2 flex-nowrap"
    ):

        for index in range(5):

            if index < len(community_cards):

                render_card(
                    card=community_cards[index],
                )

            else:

                render_card(empty=True)


def render_pot(pot: int) -> None:

    with ui.row().classes(
        "items-center justify-center gap-2"
    ):

        ui.icon("toll").classes(
            "text-yellow-400 text-3xl"
        )

        ui.label(
            f"Pot: {pot:,}"
        ).classes(
            "text-2xl font-bold text-yellow-300"
        )


def render_game_logs(logs: list[str]) -> None:

    with ui.card().classes("w-full"):

        with ui.row().classes("items-center"):

            ui.icon("history").classes("text-xl")

            ui.label("Game Activity").classes(
                "text-lg font-semibold"
            )

        ui.separator()

        if not logs:

            ui.label(
                "No activity yet."
            ).classes("text-gray-500")

            return

        with ui.scroll_area().classes("w-full h-48"):

            with ui.column().classes("w-full gap-1"):

                for message in reversed(logs):

                    ui.label(message).classes(
                        "text-sm break-words"
                    )