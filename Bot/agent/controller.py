import re

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from playwright.sync_api import (
    sync_playwright,
    Page,
)

from config import (
    BotConfig,
    validate_game_url,
)


ACTION_PATTERNS = {
    "fold": r"^fold$",
    "check": r"^check$",
    "call": r"^call(?:\s+[\d,]+)?$",
    "bet": r"^bet$",
    "raise": r"^raise$",
    "all_in": r"^all[-\s]?in$",
}


class GameController:

    def __init__(
        self,
        config: BotConfig,
    ):

        self.config = config

        self.playwright = None
        self.browser = None
        self.context = None

        self.page: Page | None = None

    def start(
        self,
        url: str,
    ):

        url = validate_game_url(url)

        self.playwright = (
            sync_playwright().start()
        )

        self.browser = (
            self.playwright.chromium.launch(
                headless=self.config.headless,
            )
        )

        self.context = self.browser.new_context(
            viewport={
                "width": self.config.viewport_width,
                "height": self.config.viewport_height,
            },
            device_scale_factor=1,
        )

        self.page = self.context.new_page()

        self.page.set_default_timeout(
            5000
        )

        self.page.goto(
            url,
            wait_until="domcontentloaded",
        )

        validate_game_url(
            self.page.url
        )

        # Confirm this is our own poker application and wait for the
        # server-side NiceGUI connection, not merely the initial HTML.

        self.page.get_by_text(
            "POKER ARENA",
            exact=True,
        ).wait_for(
            state="visible",
            timeout=15000,
        )

        self.page.locator(".poker-lobby-status").filter(
            has_text=re.compile(r"^Lobby connected$")
        ).wait_for(state="visible", timeout=15000)

    def _require_page(self) -> Page:

        if self.page is None:

            raise RuntimeError(
                "Browser has not been initialized."
            )

        return self.page

    def _enter_player_name(self):

        page = self._require_page()

        page.get_by_placeholder(
            "Enter your name",
            exact=True,
        ).fill(
            self.config.player_name
        )

    def _wait_for_room(self, expected_room_id: str | None = None) -> str:
        page = self._require_page()
        room = page.locator(".poker-room-id")
        error = page.locator(".poker-room-error").filter(
            has_text=re.compile(r"\S")
        )
        try:
            room.or_(error).first.wait_for(state="visible", timeout=15000)
        except PlaywrightTimeoutError as exc:
            raise RuntimeError(
                "No room or rejection appeared after the lobby click. "
                "Check the Game server log and confirm both projects are updated. "
                "The request was not automatically retried to avoid duplicate seats."
            ) from exc
        if error.is_visible():
            raise RuntimeError(f"Game rejected room request: {error.inner_text()}")
        match = re.fullmatch(r"Room:\s*([A-F0-9]{12})", room.inner_text().strip(), re.I)
        if not match:
            raise RuntimeError("Room badge appeared but its ID is invalid.")
        room_id = match.group(1).upper()
        if expected_room_id and room_id != expected_room_id.upper():
            raise RuntimeError(f"Expected room {expected_room_id}, opened {room_id}.")
        return room_id

    def join_room(self, room_id: str) -> str:
        page = self._require_page()
        self._enter_player_name()
        page.get_by_placeholder("Enter the room ID", exact=True).fill(room_id)
        page.get_by_role("button", name=re.compile(r"Join Existing Game", re.I)).click()
        return self._wait_for_room(room_id)

    def create_room(self) -> str:
        page = self._require_page()
        self._enter_player_name()
        page.get_by_role("button", name=re.compile(r"Create New Game", re.I)).click()
        return self._wait_for_room()

    def wait_for_opponent(self) -> None:
        page = self._require_page()
        stage = page.locator(".poker-game-stage")
        stage.wait_for(state="visible", timeout=15000)
        # Waiting for a second player is normal, not an OCR failure.
        stage.filter(has_text=re.compile(r"^(?!Waiting for opponent$).+", re.I)).wait_for(
            state="visible", timeout=0
        )

    def _action_button(
        self,
        action: str,
    ):

        page = self._require_page()

        if action not in ACTION_PATTERNS:

            raise ValueError(
                f"Unknown action: {action}"
            )

        return page.get_by_role(
            "button",
            name=re.compile(
                ACTION_PATTERNS[action],
                re.IGNORECASE,
            ),
        )

    def available_actions(self) -> tuple[str, ...]:

        actions = []

        for action in ACTION_PATTERNS:

            button = self._action_button(
                action
            )

            if button.count() != 1:
                continue

            if (
                button.is_visible()
                and button.is_enabled()
            ):

                actions.append(action)

        return tuple(actions)

    def _fill_bet_amount(
        self,
        amount: int,
    ):

        page = self._require_page()

        if type(amount) is not int or amount <= 0:

            raise ValueError(
                "Bet amount must be a positive integer."
            )

        field = page.get_by_label(
            "Bet / Raise To",
            exact=True,
        )

        if field.count() != 1:

            field = (
                page.locator(".q-field")
                .filter(
                    has_text="Bet / Raise To"
                )
                .locator("input")
            )

        if field.count() != 1:

            raise RuntimeError(
                "Unable to locate the visible bet input."
            )

        field.fill(str(amount))

    def perform_action(
        self,
        action: str,
        amount: int | None = None,
    ):

        if action not in self.available_actions():

            raise RuntimeError(
                f"Action is not currently available: {action}"
            )

        if action in ("bet", "raise"):

            if amount is None:

                raise ValueError(
                    "Bet or raise amount is required."
                )

            self._fill_bet_amount(amount)

        button = self._action_button(
            action
        )

        if not button.is_enabled():

            raise RuntimeError(
                "Action became unavailable."
            )

        button.click()

    def next_hand_available(self) -> bool:

        page = self._require_page()

        button = page.get_by_role(
            "button",
            name=re.compile(
                r"Next Hand",
                re.IGNORECASE,
            ),
        )

        return (
            button.count() == 1
            and button.is_visible()
            and button.is_enabled()
        )

    def next_hand(self):

        page = self._require_page()

        if not self.next_hand_available():

            raise RuntimeError(
                "Next hand button is not available."
            )

        page.get_by_role(
            "button",
            name=re.compile(
                r"Next Hand",
                re.IGNORECASE,
            ),
        ).click()

    def close(self):

        try:

            if self.context is not None:
                self.context.close()

        finally:

            try:

                if self.browser is not None:
                    self.browser.close()

            finally:

                if self.playwright is not None:
                    self.playwright.stop()