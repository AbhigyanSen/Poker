import logging
import re

from statistics import mean

import cv2

from playwright.sync_api import Page, Locator

from agent.game_state import GameState

from vision.card_detector import CardDetector

from vision.screen_capture import (
    ScreenCapture,
    ScreenFrame,
)

from vision.text_reader import TextReader


logger = logging.getLogger(__name__)


STAGES = {
    "waiting for opponent": "waiting",
    "pre-flop": "pre_flop",
    "flop": "flop",
    "turn": "turn",
    "river": "river",
    "showdown": "showdown",
    "hand completed": "completed",
}


SUITS = {
    "♠": "S",
    "♥": "H",
    "♦": "D",
    "♣": "C",
}


class ObservationError(Exception):

    pass


class StateExtractor:

    def __init__(
        self,
        card_detector: CardDetector,
        text_reader: TextReader,
    ):

        self.card_detector = card_detector

        self.text_reader = text_reader

    # ----------------------------------------------
    # Read visible UI text
    # ----------------------------------------------

    @staticmethod
    def _text(
        root: Locator,
        selector: str,
        required: bool = True,
    ) -> str | None:

        item = root.locator(selector)

        if (
            item.count() == 1
            and item.is_visible()
        ):

            value = item.inner_text().strip()

            if value:

                return value

        if required:

            raise ObservationError(
                f"Missing visible label: {selector}"
            )

        return None

    # ----------------------------------------------
    # Parse visible numeric values
    # ----------------------------------------------

    @staticmethod
    def _number(
        text: str | None,
        pattern: str,
        label: str,
        required: bool = True,
    ) -> int | None:

        match = re.fullmatch(
            pattern,
            text or "",
            flags=re.IGNORECASE,
        )

        if match:

            return int(
                match.group(1).replace(",", "")
            )

        if required:

            raise ObservationError(
                f"Could not read {label}: {text!r}"
            )

        return None

    # ----------------------------------------------
    # Read and verify visible cards
    # ----------------------------------------------

    def _read_cards(
        self,
        page: Page,
        frame: ScreenFrame,
        region: Locator,
        expected: int,
    ):

        slots = region.locator(
            ".poker-card-slot"
        )

        if slots.count() != expected:

            raise ObservationError(
                f"Expected {expected} card positions, "
                f"found {slots.count()}."
            )

        visible_cards = []

        verified_scores = []

        for index in range(expected):

            slot = slots.nth(index)

            label = self._text(
                slot,
                ".poker-card-label",
            )

            # Empty card position

            if label == "Empty":

                card_code = None

                kind = "empty"

            # Hidden opponent card

            elif label == "Face down":

                card_code = None

                kind = "hidden"

            # Visible face card

            else:

                match = re.fullmatch(
                    r"(10|[2-9TJQKA])([♠♥♦♣SHDC])",
                    label.upper(),
                )

                if not match:

                    raise ObservationError(
                        f"Invalid visible card label: "
                        f"{label!r}"
                    )

                rank, suit = match.groups()

                if rank == "10":

                    rank = "T"

                suit = SUITS.get(
                    suit,
                    suit,
                )

                card_code = rank + suit

                kind = "face"

                visible_cards.append(
                    card_code
                )

            # Independently verify the visible card
            # using screenshot-based computer vision.

            image = slot.locator(
                ".poker-card-image"
            )

            box = (
                image.bounding_box()
                if image.count() == 1
                else None
            )

            if box is not None:

                scroll = page.evaluate(
                    "({"
                    "x: window.scrollX, "
                    "y: window.scrollY"
                    "})"
                )

                box["x"] += scroll["x"]

                box["y"] += scroll["y"]

                try:

                    cropped_image = ScreenCapture.crop(
                        frame,
                        box,
                    )

                    detection = self.card_detector.detect(
                        cropped_image
                    )

                    if (
                        detection.card_type == kind
                        and detection.code == card_code
                    ):

                        if kind == "face":

                            verified_scores.append(
                                detection.confidence
                            )

                    else:

                        logger.debug(
                            "CV did not confirm visible card "
                            "label %s; using the visible label.",
                            label,
                        )

                except (ValueError, cv2.error):

                    logger.debug(
                        "Card image could not be read; "
                        "using visible label.",
                        exc_info=True,
                    )

        return (
            tuple(visible_cards),
            verified_scores,
        )

    # ----------------------------------------------
    # Extract complete public game state
    # ----------------------------------------------

    def extract(
        self,
        page: Page,
        frame: ScreenFrame,
        legal_actions: tuple[str, ...],
    ) -> GameState:

        view = page.locator(
            ".poker-game-view"
        )

        # Reject outdated or inconsistent screenshots.

        if (
            not frame.stable
            or view.get_attribute(
                "data-render-version"
            ) != frame.render_version
        ):

            raise ObservationError(
                "Game changed while capturing the screen."
            )

        # ------------------------------------------
        # Betting stage
        # ------------------------------------------

        stage_text = self._text(
            view,
            ".poker-game-stage",
        )

        stage = STAGES.get(
            stage_text.casefold()
        )

        if stage is None:

            raise ObservationError(
                f"Unknown betting stage: {stage_text!r}"
            )

        # ------------------------------------------
        # Hand number
        # ------------------------------------------

        hand_number = self._number(
            self._text(
                view,
                ".poker-hand",
            ),
            r"Hand\s*#\s*(\d+)",
            "hand number",
        )

        # ------------------------------------------
        # Blinds
        # ------------------------------------------

        blinds_text = self._text(
            view,
            ".poker-blinds",
        )

        blinds = re.fullmatch(
            r"Blinds:\s*(\d+)\s*/\s*(\d+)",
            blinds_text,
            re.IGNORECASE,
        )

        if not blinds:

            raise ObservationError(
                f"Invalid blind values: {blinds_text!r}"
            )

        small_blind, big_blind = map(
            int,
            blinds.groups(),
        )

        # ------------------------------------------
        # Pot
        # ------------------------------------------

        pot = self._number(
            self._text(
                view,
                ".poker-pot",
            ),
            r"Pot:\s*([\d,]+)",
            "pot",
        )

        # ------------------------------------------
        # Player and board regions
        # ------------------------------------------

        own = view.locator(
            ".poker-player-self"
        )

        opponent = view.locator(
            ".poker-player-opponent"
        )

        board = view.locator(
            ".poker-board"
        )

        # ------------------------------------------
        # Read cards
        # ------------------------------------------

        own_cards, own_scores = self._read_cards(
            page,
            frame,
            own,
            2,
        )

        community_cards, board_scores = (
            self._read_cards(
                page,
                frame,
                board,
                5,
            )
        )

        opponent_cards, opponent_scores = (
            self._read_cards(
                page,
                frame,
                opponent,
                0 if stage == "waiting" else 2,
            )
        )

        # ------------------------------------------
        # Validate card combinations
        # ------------------------------------------

        all_cards = (
            own_cards
            + community_cards
            + opponent_cards
        )

        if len(all_cards) != len(set(all_cards)):

            raise ObservationError(
                "Duplicate visible cards detected."
            )

        expected_board = {
            "waiting": 0,
            "pre_flop": 0,
            "flop": 3,
            "turn": 4,
            "river": 5,
            "showdown": 5,
        }

        if stage in expected_board:

            if (
                len(community_cards)
                != expected_board[stage]
            ):

                raise ObservationError(
                    "Community cards do not match the stage."
                )

        if (
            stage != "waiting"
            and len(own_cards) != 2
        ):

            raise ObservationError(
                "Two private cards must be visible."
            )

        if (
            stage == "waiting"
            and own_cards
        ):

            raise ObservationError(
                "Unexpected private cards in waiting room."
            )

        if (
            len(opponent_cards) not in (0, 2)
            or (
                opponent_cards
                and stage not in (
                    "completed",
                    "showdown",
                )
            )
        ):

            raise ObservationError(
                "Unexpected opponent card visibility."
            )

        # ------------------------------------------
        # Player chip balances and round bets
        # ------------------------------------------

        chip_pattern = (
            r"([\d,]+)\s+chips"
        )

        bet_pattern = (
            r"Current bet:\s*([\d,]+)"
        )

        own_chips = self._number(
            self._text(
                own,
                ".poker-chips",
            ),
            chip_pattern,
            "own chips",
        )

        own_round_bet = self._number(
            self._text(
                own,
                ".poker-round-bet",
            ),
            bet_pattern,
            "own bet",
        )

        opponent_chips = None

        opponent_round_bet = None

        if stage != "waiting":

            opponent_chips = self._number(
                self._text(
                    opponent,
                    ".poker-chips",
                ),
                chip_pattern,
                "opponent chips",
            )

            opponent_round_bet = self._number(
                self._text(
                    opponent,
                    ".poker-round-bet",
                ),
                bet_pattern,
                "opponent bet",
            )

        # ------------------------------------------
        # Turn indicator
        # ------------------------------------------

        turn = self._text(
            view,
            ".poker-turn",
        )

        is_our_turn = (
            turn.casefold() == "your turn"
        )

        if is_our_turn != bool(legal_actions):

            raise ObservationError(
                "Turn indicator and action controls disagree."
            )

        # ------------------------------------------
        # Amount to call
        # ------------------------------------------

        active = stage not in (
            "waiting",
            "completed",
        )

        to_call = self._number(
            self._text(
                view,
                ".poker-to-call",
                required=active,
            ),
            r"Amount to call:\s*([\d,]+)",
            "amount to call",
            required=active,
        )

        # ------------------------------------------
        # Betting limits
        # ------------------------------------------

        minimum_bet_to = None

        maximum_bet_to = None

        if set(legal_actions) & {"bet", "raise"}:

            limits_text = self._text(
                view,
                ".poker-limits",
            )

            limits = re.fullmatch(
                r"Minimum:\s*([\d,]+)\s*"
                r"\|\s*Maximum:\s*([\d,]+)",
                limits_text,
                re.IGNORECASE,
            )

            if not limits:

                raise ObservationError(
                    f"Invalid betting limits: "
                    f"{limits_text!r}"
                )

            minimum_bet_to, maximum_bet_to = (
                int(value.replace(",", ""))
                for value in limits.groups()
            )

            if minimum_bet_to > maximum_bet_to:

                raise ObservationError(
                    "Minimum bet exceeds maximum bet."
                )

        # ------------------------------------------
        # Validate action consistency
        # ------------------------------------------

        if (
            "check" in legal_actions
            and to_call != 0
        ):

            raise ObservationError(
                "Check conflicts with amount to call."
            )

        if (
            "call" in legal_actions
            and (
                to_call is None
                or to_call <= 0
            )
        ):

            raise ObservationError(
                "Call conflicts with amount to call."
            )

        # ------------------------------------------
        # Hand outcome
        # ------------------------------------------

        outcome = None

        if stage == "completed":

            outcome_text = self._text(
                view,
                ".poker-outcome",
            ).casefold()

            outcome = {
                "you won!": "win",
                "opponent won": "loss",
                "split pot": "tie",
            }.get(outcome_text)

            if outcome is None:

                raise ObservationError(
                    f"Unknown hand outcome: "
                    f"{outcome_text!r}"
                )

        # ------------------------------------------
        # Match completion
        # ------------------------------------------

        match_over = (
            self._text(
                view,
                ".poker-match-over",
                required=False,
            ) is not None
        )

        # ------------------------------------------
        # Visible game history
        # ------------------------------------------

        history = tuple(
            text.strip()
            for text in view.locator(
                ".poker-log-entry"
            ).all_inner_texts()
            if text.strip()
        )

        raw_text = view.inner_text()

        # Ensure the game did not change while
        # reading visible UI information.

        if (
            view.get_attribute(
                "data-render-version"
            ) != frame.render_version
        ):

            raise ObservationError(
                "Game changed while reading "
                "the visible interface."
            )

        # ------------------------------------------
        # Computer vision confidence
        # ------------------------------------------

        scores = (
            own_scores
            + board_scores
            + opponent_scores
        )

        # Only report aggregate confidence if every
        # visible face card was verified by OpenCV.
        # Otherwise, the visible labels were used.

        card_confidence = (
            round(mean(scores), 4)
            if (
                scores
                and len(scores) == len(all_cards)
            )
            else None
        )

        # ------------------------------------------
        # OCR diagnostics
        # ------------------------------------------

        # OCR no longer determines the game state.
        # It is retained for observation diagnostics.

        ocr_confidence = 0.0

        try:

            lines = self.text_reader.read_lines(
                frame.image
            )

            if lines:

                ocr_confidence = round(
                    mean(
                        line.confidence
                        for line in lines
                    ),
                    4,
                )

        except Exception:

            logger.debug(
                "OCR diagnostics unavailable.",
                exc_info=True,
            )

        # Final consistency check after OCR.

        if (
            view.get_attribute(
                "data-render-version"
            ) != frame.render_version
        ):

            raise ObservationError(
                "Game changed during observation."
            )

        # ------------------------------------------
        # Return existing GameState model
        # ------------------------------------------

        return GameState(

            hand_number=hand_number,

            stage=stage,

            own_cards=own_cards,

            community_cards=community_cards,

            opponent_cards=opponent_cards,

            own_chips=own_chips,

            opponent_chips=opponent_chips,

            pot=pot,

            small_blind=small_blind,

            big_blind=big_blind,

            own_round_bet=own_round_bet,

            opponent_round_bet=opponent_round_bet,

            to_call=to_call,

            minimum_bet_to=minimum_bet_to,

            maximum_bet_to=maximum_bet_to,

            is_our_turn=is_our_turn,

            legal_actions=legal_actions,

            outcome=outcome,

            match_over=match_over,

            card_confidence=card_confidence,

            ocr_confidence=ocr_confidence,

            visible_history=history,

            raw_text=raw_text,

            observed_at=frame.timestamp,
        )