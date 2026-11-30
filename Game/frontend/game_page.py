import logging

from nicegui import ui

from frontend import GameServiceProtocol, SeatSession

from frontend.components import (
    ACTION_COLORS,
    ACTION_LABELS,
    CARD_ASSET_URL,
    PLAYER_STATUS_COLORS,
    STAGE_NAMES,
)


logger = logging.getLogger(__name__)


SUIT_SYMBOLS = {
    "S": "♠",
    "H": "♥",
    "D": "♦",
    "C": "♣",
}


# --------------------------------------------------
# Render individual card
# --------------------------------------------------

def render_card_slot(
    card: dict | None = None,
    *,
    empty: bool = False,
) -> None:

    if empty:

        filename = "empty.svg"
        label = "Empty"

    elif card is None:

        filename = "back.svg"
        label = "Face down"

    else:

        code = card["code"]

        filename = f"{code}.svg"

        rank = (
            "10"
            if code[0] == "T"
            else code[0]
        )

        label = rank + SUIT_SYMBOLS[code[1]]

    with ui.column().classes(
        "poker-card-slot items-center gap-0 shrink-0"
    ):

        ui.image(
            f"{CARD_ASSET_URL}/{filename}"
        ).props(
            "fit=contain no-spinner"
        ).classes(
            "poker-card-image rounded-md"
        ).style(
            "width: clamp(36px, 7vw, 80px); "
            "aspect-ratio: 5 / 7;"
        )

        # Public card label.
        # Hidden cards never expose their identity.

        ui.label(label).classes(
            "poker-card-label text-xs text-green-100"
        ).style(
            "font-size: 11px; "
            "line-height: 14px; "
            "white-space: nowrap;"
        )


# --------------------------------------------------
# Render a player seat
# --------------------------------------------------

def render_seat(
    player: dict | None,
    view: dict,
    *,
    own: bool,
) -> None:

    selector = (
        "poker-player-self"
        if own
        else "poker-player-opponent"
    )

    with ui.column().classes(
        f"{selector} w-full items-center gap-1"
    ):

        if player is None:

            ui.label(
                "Waiting for opponent..."
            ).classes(
                "text-gray-300"
            )

            return

        # Player information

        with ui.row().classes(
            "items-center justify-center gap-2"
        ):

            name = player["name"]

            if own:

                name += " (You)"

            ui.label(name).classes(
                "font-bold text-white"
            ).style(
                "overflow-wrap: anywhere;"
            )

            ui.label(
                f"{player['chips']:,} chips"
            ).classes(
                "poker-chips text-yellow-300 font-semibold"
            )

            flags = [
                ("is_dealer", "D"),
                ("is_small_blind", "SB"),
                ("is_big_blind", "BB"),
            ]

            for flag, label in flags:

                if player[flag]:

                    ui.badge(
                        label,
                        color="grey-8",
                    )

        # Private cards

        with ui.row().classes(
            "items-center justify-center gap-1 flex-nowrap"
        ):

            cards = player["hole_cards"]

            if not cards:

                for _ in range(2):

                    render_card_slot(empty=True)

            else:

                for card in cards:

                    render_card_slot(card)

        # Current bet and player status

        with ui.row().classes(
            "items-center justify-center gap-2"
        ):

            ui.label(
                f"Current bet: {player['current_bet']:,}"
            ).classes(
                "poker-round-bet text-xs text-gray-200"
            )

            status = player["status"]

            ui.badge(
                status.replace("_", " ").title(),
                color=PLAYER_STATUS_COLORS.get(
                    status,
                    "grey-7",
                ),
            )

            if (
                player["player_id"]
                == view["current_player_id"]
            ):

                ui.badge(
                    "Current Turn",
                    color="blue-8",
                )

            if player["player_id"] in view["winner_ids"]:

                ui.badge(
                    "Winner",
                    color="amber-9",
                )

            result = view["hand_results"].get(
                player["player_id"]
            )

            if result:

                ui.label(result).classes(
                    "text-xs font-semibold text-yellow-200"
                )


# --------------------------------------------------
# Build game page
# --------------------------------------------------

def build_game_page(
    service: GameServiceProtocol,
    session: SeatSession,
) -> None:

    last_version = None

    with ui.column().classes(
        "w-full mx-auto gap-2"
    ):

        # Main header

        with ui.row().classes(
            "w-full items-center justify-between gap-2"
        ):

            ui.label("Texas Hold'em").classes(
                "text-2xl font-bold"
            )

            connection_status = ui.label(
                "Connecting..."
            ).classes(
                "text-xs text-gray-400"
            )

            ui.badge(
                f"Room: {session.room_id}",
                color="green-8",
            ).classes(
                "poker-room-id text-sm"
            )

        # Room credentials

        with ui.expansion(
            "Room and reconnect information",
            icon="vpn_key",
        ).props(
            "dense"
        ).classes("w-full"):

            ui.input(
                "Room ID",
                value=session.room_id,
            ).props(
                "readonly outlined dense"
            ).classes("w-full")

            ui.input(
                "Private reconnect key",
                value=session.token,
                password=True,
                password_toggle_button=True,
            ).props(
                "readonly outlined dense"
            ).classes("w-full")

            ui.label(
                "Share the room ID. "
                "Keep your reconnect key private."
            ).classes(
                "text-sm text-gray-400"
            )

        content = ui.column().classes(
            "w-full gap-1"
        )

    # --------------------------------------------------
    # Refresh public game view
    # --------------------------------------------------

    def refresh_game(force: bool = False) -> None:

        nonlocal last_version

        try:

            view = service.get_view(
                room_id=session.room_id,
                token=session.token,
            )

        except Exception:

            connection_status.set_text(
                "Unable to retrieve game state. Retrying..."
            )

            return

        connection_status.set_text("Connected")

        if (
            not force
            and view["version"] == last_version
        ):

            return

        content.clear()

        with content:

            # Rendering version is used only to detect
            # whether the UI changed during observation.

            with ui.column().classes(
                "poker-game-view w-full gap-2"
            ).props(
                f'data-render-version="{view["version"]}"'
            ):

                render_game(view)

        last_version = view["version"]

    # --------------------------------------------------
    # Render main game
    # --------------------------------------------------

    def render_game(view: dict) -> None:

        own_player = next(
            player
            for player in view["players"]
            if player["is_you"]
        )

        opponent = next(
            (
                player
                for player in view["players"]
                if not player["is_you"]
            ),
            None,
        )

        # Hand and betting stage

        with ui.row().classes(
            "w-full items-center justify-between gap-2"
        ):

            ui.label(
                f"Hand #{view['hand_number']}"
            ).classes(
                "poker-hand font-semibold"
            )

            ui.badge(
                STAGE_NAMES.get(
                    view["stage"],
                    view["stage"],
                ),
                color="blue-8",
            ).classes(
                "poker-game-stage text-base "
                "font-bold px-3 py-1"
            )

            ui.label(
                f"Blinds: {view['small_blind']} / "
                f"{view['big_blind']}"
            ).classes(
                "poker-blinds text-sm"
            )

        # Responsive two-column layout.
        # On narrow screens, columns automatically stack.

        with ui.row().classes(
            "w-full items-start gap-3"
        ).style(
            "flex-wrap: wrap;"
        ):

            # ------------------------------------------
            # LEFT COLUMN: Poker table
            # ------------------------------------------

            with ui.column().classes(
                "items-center gap-2 p-3 rounded-2xl"
            ).style(
                "flex: 1.6 1 490px;"
                "min-width: 0;"
                "background: linear-gradient("
                "145deg, #134e36, #052e24);"
                "border: 3px solid #927247;"
            ):

                render_seat(
                    opponent,
                    view,
                    own=False,
                )

                # Community cards and pot

                with ui.column().classes(
                    "poker-board w-full items-center "
                    "gap-1 p-2 rounded-xl"
                ).style(
                    "background: rgba(255,255,255,.05);"
                    "border: 1px solid rgba(255,255,255,.15);"
                ):

                    ui.label(
                        "COMMUNITY CARDS"
                    ).classes(
                        "text-xs font-semibold text-green-100"
                    )

                    with ui.row().classes(
                        "items-center justify-center "
                        "gap-1 flex-nowrap"
                    ):

                        cards = view["community_cards"]

                        for index in range(5):

                            if index < len(cards):

                                render_card_slot(
                                    cards[index]
                                )

                            else:

                                render_card_slot(
                                    empty=True
                                )

                    ui.label(
                        f"Pot: {view['pot']:,}"
                    ).classes(
                        "poker-pot text-lg font-bold "
                        "text-yellow-300"
                    )

                render_seat(
                    own_player,
                    view,
                    own=True,
                )

                if view["current_hand_name"]:

                    ui.label(
                        f"Your hand: "
                        f"{view['current_hand_name']}"
                    ).classes(
                        "text-sm text-yellow-200"
                    )

                # Turn indicator

                if view["stage"] == "waiting":

                    status = (
                        "Waiting for another player to join."
                    )

                elif view["stage"] == "completed":

                    status = "Hand completed"

                elif (
                    view["is_your_turn"]
                    and view["legal_actions"]
                ):

                    status = "YOUR TURN"

                else:

                    status = "Waiting for opponent..."

                ui.label(status).classes(
                    "poker-turn font-semibold text-sm"
                ).style(
                    "background: #166534;"
                    "padding: 3px 14px;"
                    "border-radius: 6px;"
                )

            # ------------------------------------------
            # RIGHT COLUMN: Actions and activity
            # ------------------------------------------

            with ui.column().classes(
                "gap-3"
            ).style(
                "flex: 1 1 300px;"
                "min-width: 0;"
            ):

                if view["stage"] == "completed":

                    render_hand_result(view)

                elif view["stage"] == "waiting":

                    with ui.card().classes(
                        "w-full gap-2 p-3"
                    ):

                        ui.label(
                            "Waiting for opponent"
                        ).classes(
                            "font-bold"
                        )

                        ui.label(
                            "Share the room ID to start "
                            "the first hand."
                        ).classes(
                            "text-sm text-gray-400"
                        )

                else:

                    render_action_controls(view)

                # Game activity

                with ui.card().classes(
                    "w-full gap-1 p-3"
                ):

                    ui.label(
                        "Game Activity"
                    ).classes(
                        "text-lg font-bold"
                    )

                    ui.separator()

                    if not view["logs"]:

                        ui.label(
                            "No activity yet."
                        ).classes(
                            "text-sm text-gray-400"
                        )

                    else:

                        with ui.scroll_area().classes(
                            "w-full"
                        ).style(
                            "height: 140px;"
                        ):

                            with ui.column().classes(
                                "w-full gap-1"
                            ):

                                for message in reversed(
                                    view["logs"]
                                ):

                                    ui.label(message).classes(
                                        "poker-log-entry "
                                        "text-xs break-words"
                                    )

    # --------------------------------------------------
    # Player action controls
    # --------------------------------------------------

    def render_action_controls(view: dict) -> None:

        legal_actions = set(
            view["legal_actions"]
        )

        amount_input = None

        with ui.card().classes(
            "w-full gap-2 p-3"
        ):

            ui.label(
                "Player Actions"
            ).classes(
                "text-lg font-bold"
            )

            ui.label(
                f"Current bet: {view['current_bet']:,}"
            ).classes(
                "text-sm"
            )

            ui.label(
                f"Amount to call: {view['to_call']:,}"
            ).classes(
                "poker-to-call font-semibold"
            )

            if legal_actions.intersection(
                {"bet", "raise"}
            ):

                minimum = view["minimum_bet_to"]

                maximum = view["maximum_bet_to"]

                amount_input = ui.number(
                    label="Bet / Raise To",
                    value=minimum,
                    min=minimum,
                    max=maximum,
                    step=1,
                    format="%.0f",
                ).props(
                    "outlined dense"
                ).classes("w-full")

                ui.label(
                    f"Minimum: {minimum:,} | "
                    f"Maximum: {maximum:,}"
                ).classes(
                    "poker-limits text-sm text-gray-300"
                )

                ui.label(
                    "Total bet for this betting round."
                ).classes(
                    "text-xs text-gray-400"
                )

            def submit_action(action: str) -> None:

                amount = None

                if action in ("bet", "raise"):

                    if (
                        amount_input is None
                        or amount_input.value is None
                    ):

                        ui.notify(
                            "Please enter a bet amount.",
                            type="warning",
                        )

                        return

                    try:

                        amount = int(
                            amount_input.value
                        )

                        if amount != amount_input.value:

                            raise ValueError

                    except (
                        ValueError,
                        TypeError,
                        OverflowError,
                    ):

                        ui.notify(
                            "Bet amount must be a whole number.",
                            type="warning",
                        )

                        return

                try:

                    service.act(
                        room_id=session.room_id,
                        token=session.token,
                        action=action,
                        amount=amount,
                        expected_version=view["version"],
                    )

                    refresh_game(force=True)

                except ValueError as error:

                    ui.notify(
                        str(error),
                        type="negative",
                    )

                    refresh_game(force=True)

                except Exception:

                    logger.exception("Action failed")

                    ui.notify(
                        "Unable to perform the action.",
                        type="negative",
                    )

            def create_callback(action: str):

                def callback() -> None:

                    submit_action(action)

                return callback

            with ui.grid(
                columns=3
            ).classes(
                "w-full gap-1"
            ):

                for action, label in ACTION_LABELS.items():

                    if (
                        action == "call"
                        and view["to_call"] > 0
                    ):

                        label = (
                            f"Call {view['to_call']:,}"
                        )

                    button = ui.button(
                        label,
                        on_click=create_callback(action),
                        color=ACTION_COLORS[action],
                    ).props(
                        "dense no-caps"
                    ).classes("w-full")

                    if action not in legal_actions:

                        button.disable()

            if not legal_actions:

                ui.label(
                    "Actions are disabled until your turn."
                ).classes(
                    "text-xs text-gray-400"
                )

    # --------------------------------------------------
    # Completed hand result
    # --------------------------------------------------

    def render_hand_result(view: dict) -> None:

        with ui.card().classes(
            "w-full items-center gap-2 p-3"
        ):

            if len(view["winner_ids"]) > 1:

                outcome = "Split Pot"

            elif session.player_id in view["winner_ids"]:

                outcome = "You Won!"

            else:

                outcome = "Opponent Won"

            ui.label(outcome).classes(
                "poker-outcome text-2xl "
                "font-bold text-yellow-300"
            )

            for player in view["players"]:

                if player["player_id"] in view["payouts"]:

                    payout = view["payouts"][
                        player["player_id"]
                    ]

                    ui.label(
                        f"{player['name']} received "
                        f"{payout:,} chips."
                    ).classes(
                        "text-sm"
                    )

            if view["match_over"]:

                ui.label(
                    "Match Completed"
                ).classes(
                    "poker-match-over text-lg font-bold"
                )

                winner = max(
                    view["players"],
                    key=lambda player: player["chips"],
                )

                ui.label(
                    f"{winner['name']} finished with "
                    f"{winner['chips']:,} chips."
                )

                ui.button(
                    "Return to Lobby",
                    on_click=lambda: ui.navigate.to("/"),
                ).classes("w-full")

            elif view["can_start_next_hand"]:

                def start_next_hand() -> None:

                    try:

                        service.next_hand(
                            room_id=session.room_id,
                            token=session.token,
                            expected_version=view["version"],
                        )

                        refresh_game(force=True)

                    except ValueError as error:

                        ui.notify(
                            str(error),
                            type="negative",
                        )

                        refresh_game(force=True)

                    except Exception:

                        logger.exception(
                            "Next hand failed"
                        )

                        ui.notify(
                            "Unable to start the next hand.",
                            type="negative",
                        )

                ui.button(
                    "Next Hand",
                    icon="arrow_forward",
                    color="green-8",
                    on_click=start_next_hand,
                ).classes("w-full")

    # Initial rendering

    refresh_game(force=True)

    # Periodic refresh

    ui.timer(
        interval=0.5,
        callback=refresh_game,
        immediate=False,
    )