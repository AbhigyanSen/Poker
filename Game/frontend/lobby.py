import logging

from nicegui import ui

from frontend import GameServiceProtocol, SeatSession
from frontend.components import register_card_assets
from frontend.game_page import build_game_page


logger = logging.getLogger(__name__)


def register_pages(service: GameServiceProtocol) -> None:

    register_card_assets()

    @ui.page("/")
    async def lobby_page() -> None:

        ui.dark_mode().enable()

        ui.query("body").style(
            "background-color: #111827;"
        )

        ui.query(".nicegui-content").style(
            "padding: 8px; gap: 0;"
        )

        root = ui.column().classes(
            "w-full mx-auto gap-2"
        ).style(
            "max-width: 1440px;"
        )

        def open_game(session: SeatSession) -> None:

            root.clear()

            with root:

                build_game_page(
                    service=service,
                    session=session,
                )

        with root:

            with ui.column().classes(
                "w-full mx-auto items-center gap-2"
            ).style(
                "max-width: 1050px;"
            ):

                ui.label("♠ ♥ ♦ ♣").classes(
                    "text-3xl font-bold text-yellow-400"
                )

                ui.label("POKER ARENA").classes(
                    "text-3xl font-bold tracking-widest"
                )

                ui.label("Texas Hold'em · Heads-Up").classes(
                    "text-gray-400"
                )

                with ui.row().classes(
                    "w-full items-start gap-3"
                ).style(
                    "flex-wrap: wrap;"
                ):

                    # Multiplayer lobby

                    with ui.card().classes(
                        "gap-2 p-3"
                    ).style(
                        "flex: 1.4 1 340px; min-width: 0;"
                    ):

                        ui.label("Multiplayer Lobby").classes(
                            "text-xl font-bold"
                        )

                        readiness = ui.label(
                            "Connecting to server..."
                        ).classes(
                            "poker-lobby-status text-sm text-gray-400"
                        )

                        room_error = ui.label("").classes(
                            "poker-room-error text-red-400"
                        )

                        room_error.set_visibility(False)

                        def clear_error() -> None:

                            room_error.set_text("")
                            room_error.set_visibility(False)

                        def report_room_error(message: str) -> None:

                            room_error.set_text(message)
                            room_error.set_visibility(True)

                            ui.notify(
                                message,
                                type="negative",
                            )

                        name_input = ui.input(
                            label="Player Name",
                            placeholder="Enter your name",
                        ).props(
                            "outlined dense maxlength=30"
                        ).classes("w-full")

                        def validate_name() -> str:

                            name = (
                                name_input.value or ""
                            ).strip()

                            if not name:

                                raise ValueError(
                                    "Player name is required."
                                )

                            if len(name) > 30:

                                raise ValueError(
                                    "Name cannot exceed 30 characters."
                                )

                            return name

                        def create_room() -> None:

                            clear_error()

                            try:

                                session = service.create_room(
                                    player_name=validate_name(),
                                )

                                open_game(session)

                            except ValueError as error:

                                logger.warning(
                                    "Room create failed: %s",
                                    error,
                                )

                                report_room_error(str(error))

                            except Exception:

                                logger.exception(
                                    "Room create failed"
                                )

                                report_room_error(
                                    "Unable to create room. "
                                    "Check the Game server log."
                                )

                        create_button = ui.button(
                            "Create New Game",
                            icon="add_circle",
                            color="green-8",
                            on_click=create_room,
                        ).classes("w-full")

                        ui.separator()

                        room_input = ui.input(
                            label="Room ID",
                            placeholder="Enter the room ID",
                        ).props(
                            "outlined dense"
                        ).classes("w-full")

                        def join_room() -> None:

                            clear_error()

                            try:

                                name = validate_name()

                                room_id = (
                                    room_input.value or ""
                                ).strip().upper()

                                if not room_id:

                                    raise ValueError(
                                        "Room ID is required."
                                    )

                                session = service.join_room(
                                    room_id=room_id,
                                    player_name=name,
                                )

                                open_game(session)

                            except ValueError as error:

                                logger.warning(
                                    "Room join failed: %s",
                                    error,
                                )

                                report_room_error(str(error))

                            except Exception:

                                logger.exception(
                                    "Room join failed"
                                )

                                report_room_error(
                                    "Unable to join room. "
                                    "Check the Game server log."
                                )

                        join_button = ui.button(
                            "Join Existing Game",
                            icon="login",
                            color="blue-8",
                            on_click=join_room,
                        ).classes("w-full")

                        with ui.expansion(
                            "Reconnect to an existing session",
                            icon="refresh",
                        ).classes("w-full"):

                            reconnect_room = ui.input(
                                "Room ID"
                            ).props(
                                "outlined dense"
                            ).classes("w-full")

                            reconnect_token = ui.input(
                                "Private Reconnect Key",
                                password=True,
                                password_toggle_button=True,
                            ).props(
                                "outlined dense"
                            ).classes("w-full")

                            def reconnect() -> None:

                                clear_error()

                                try:

                                    room_id = (
                                        reconnect_room.value or ""
                                    ).strip().upper()

                                    token = (
                                        reconnect_token.value or ""
                                    ).strip()

                                    if not room_id or not token:

                                        raise ValueError(
                                            "Room ID and reconnect key "
                                            "are required."
                                        )

                                    session = service.resume_room(
                                        room_id=room_id,
                                        token=token,
                                    )

                                    open_game(session)

                                except ValueError as error:

                                    report_room_error(str(error))

                                except Exception:

                                    logger.exception(
                                        "Reconnect failed"
                                    )

                                    report_room_error(
                                        "Unable to reconnect."
                                    )

                            reconnect_button = ui.button(
                                "Reconnect",
                                on_click=reconnect,
                            ).classes("w-full")

                    # Game configuration panel

                    with ui.card().classes(
                        "gap-2 p-3"
                    ).style(
                        "flex: 1 1 260px; min-width: 0;"
                    ):

                        ui.label("Game Configuration").classes(
                            "text-lg font-bold"
                        )

                        configurations = {
                            "Game Variant": "Texas Hold'em",
                            "Players": "2 (Human or Bot)",
                            "Betting Type": "No Limit",
                            "Starting Chips": "1,000",
                            "Small Blind": "5",
                            "Big Blind": "10",
                            "Currency": "Virtual Chips",
                        }

                        for key, value in configurations.items():

                            with ui.row().classes(
                                "w-full justify-between gap-1"
                            ):

                                ui.label(key).classes(
                                    "text-gray-400 text-sm"
                                )

                                ui.label(value).classes(
                                    "font-semibold text-sm"
                                )

                        ui.separator()

                        ui.label(
                            "Human vs Human · "
                            "Human vs Bot · "
                            "Bot vs Bot"
                        ).classes(
                            "text-sm text-gray-300"
                        )

                        ui.label(
                            "Virtual Chips Only"
                        ).classes(
                            "text-xs text-gray-500"
                        )

        # Wait for the NiceGUI WebSocket connection.

        buttons = (
            create_button,
            join_button,
            reconnect_button,
        )

        for button in buttons:

            button.disable()

        await ui.context.client.connected()

        for button in buttons:

            button.enable()

        readiness.set_text("Lobby connected")