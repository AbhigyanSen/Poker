import logging

from time import (
    monotonic,
    perf_counter,
    sleep,
)

from agent.controller import GameController
from agent.game_state import GameState
from agent.memory import GameMemory

from config import BotConfig

from data_collection.decision_logger import (
    DecisionLogger,
)

from data_collection.event_logger import (
    EventLogger,
)

from data_collection.hand_logger import (
    HandLogger,
)

from intelligence.decision_engine import (
    DecisionEngine,
)

from vision.card_detector import CardDetector

from vision.screen_capture import (
    ScreenCapture,
    ScreenFrame,
)

from vision.state_extractor import (
    ObservationError,
    StateExtractor,
)

from vision.text_reader import TextReader


logger = logging.getLogger(__name__)


class PokerBot:

    def __init__(
        self,
        config: BotConfig,
        controller: GameController,
        event_logger: EventLogger,
    ):

        self.config = config

        self.controller = controller

        self.event_logger = event_logger

        self.screen_capture = ScreenCapture()

        self.extractor = StateExtractor(
            card_detector=CardDetector(config),
            text_reader=TextReader(config),
        )

        self.decision_engine = DecisionEngine(
            config
        )

        self.memory = GameMemory(
            required_stable_observations=(
                config.stable_observations
            )
        )

        self.decision_logger = DecisionLogger(
            event_logger
        )

        self.hand_logger = HandLogger(
            event_logger
        )

        self.last_frame = None

        self.last_screenshot = None

        self.pending_action = None

        self.completed_at = {}

        self.next_hand_attempts = {}

        self.incomplete_logged = set()

    def _observe(
        self,
    ) -> tuple[GameState, ScreenFrame]:

        actions_before = (
            self.controller.available_actions()
        )

        frame = self.screen_capture.capture(
            self.controller.page
        )

        self.last_frame = frame

        actions_after = (
            self.controller.available_actions()
        )

        if actions_before != actions_after:

            raise ObservationError(
                "Game changed while capturing the screen."
            )

        state = self.extractor.extract(
            page=self.controller.page,
            frame=frame,
            legal_actions=actions_after,
        )

        return state, frame

    def _save_screenshot(
        self,
        frame: ScreenFrame,
        hand_number: int,
    ) -> str | None:

        if not self.config.save_screenshots:
            return None

        return self.event_logger.save_screenshot(
            png_bytes=frame.png_bytes,
            hand_number=hand_number,
        )

    def _record_observation(
        self,
        state: GameState,
        frame: ScreenFrame,
    ):

        previous = self.memory.last_state

        if (
            previous is not None
            and previous.hand_number > 0
            and state.hand_number > previous.hand_number
            and previous.hand_number
            not in self.memory.completed_hands
        ):

            self._record_incomplete(
                previous.hand_number,
                "A subsequent hand started before "
                "the previous result could be observed.",
            )

        self.memory.record(state)

        screenshot = self._save_screenshot(
            frame,
            state.hand_number,
        )

        self.last_screenshot = screenshot

        self.event_logger.write(
            stream="sessions",
            event="observation",
            hand_number=state.hand_number,
            payload={
                "state": state.to_dict(),
                "screenshot": screenshot,
            },
        )

    def _record_incomplete(
        self,
        hand_number: int,
        reason: str,
    ):

        if hand_number <= 0:
            return

        if hand_number in self.incomplete_logged:
            return

        if hand_number in self.memory.completed_hands:
            return

        self.hand_logger.log_incomplete_hand(
            hand_number=hand_number,
            memory=self.memory,
            reason=reason,
        )

        self.incomplete_logged.add(
            hand_number
        )

    def _check_pending_action(
        self,
        state: GameState,
    ) -> bool:

        if self.pending_action is None:
            return True

        pending = self.pending_action

        current_key = self.memory.action_key(
            state
        )

        if current_key != pending["state_key"]:

            self.decision_logger.log_execution(
                hand_number=pending["hand_number"],
                decision_id=pending["decision_id"],
                status="state_changed_after_click",
            )

            self.pending_action = None

            return True

        if (
            monotonic() - pending["submitted_at"]
            > self.config.action_timeout
        ):

            self.decision_logger.log_execution(
                hand_number=pending["hand_number"],
                decision_id=pending["decision_id"],
                status="action_confirmation_timeout",
            )

            raise RuntimeError(
                "No observable game-state change after action. "
                "Stopping to avoid a duplicate submission."
            )

        return False

    def _process_completed_hand(
        self,
        state: GameState,
    ) -> bool:

        hand_number = state.hand_number

        if hand_number not in self.memory.completed_hands:

            summary = (
                self.hand_logger.log_completed_hand(
                    state=state,
                    memory=self.memory,
                    screenshot=self.last_screenshot,
                )
            )

            self.memory.finish_hand(
                state
            )

            self.completed_at[hand_number] = (
                monotonic()
            )

            logger.info(
                "Hand %s completed | Outcome=%s | "
                "Net chips=%s | Balance=%s",
                hand_number,
                summary["outcome"],
                summary["net_chips"],
                state.own_chips,
            )

            logger.info(
                "Outcome analysis: %s",
                summary["outcome_analysis"]["reason"],
            )

        if state.match_over:

            logger.info(
                "Poker match completed."
            )

            return False

        if (
            self.config.max_hands > 0
            and len(self.memory.completed_hands)
            >= self.config.max_hands
        ):

            logger.info(
                "Configured hand limit reached."
            )

            return False

        if not self.config.auto_next_hand:
            return True

        if hand_number in self.next_hand_attempts:

            if (
                monotonic()
                - self.next_hand_attempts[hand_number]
                > self.config.action_timeout
            ):

                raise RuntimeError(
                    "Next hand did not start after clicking."
                )

            return True

        if (
            monotonic()
            - self.completed_at[hand_number]
            < self.config.next_hand_delay
        ):

            return True

        if self.controller.next_hand_available():

            self.next_hand_attempts[hand_number] = (
                monotonic()
            )

            try:

                self.controller.next_hand()

            except Exception as error:

                self.event_logger.log_error(
                    message=str(error),
                    exception_type=type(error).__name__,
                    hand_number=hand_number,
                )

                raise

            self.event_logger.write(
                stream="sessions",
                event="next_hand_clicked",
                hand_number=hand_number,
                payload={},
            )

        return True

    def _make_decision(
        self,
        state: GameState,
    ):

        if self.memory.action_already_submitted(
            state
        ):

            return

        result = self.decision_engine.decide(
            state
        )

        decision = result.decision

        decision_id = (
            self.decision_logger.log_decision(
                state=state,
                result=result,
                history=self.memory.get_history(
                    state.hand_number
                ),
                screenshot=self.last_screenshot,
            )
        )

        logger.info(
            "Hand=%s | Stage=%s | Cards=%s | "
            "Equity=%.2f%% | Action=%s | Amount=%s",
            state.hand_number,
            state.stage,
            state.own_cards,
            result.simulation.equity * 100,
            decision.action,
            decision.amount,
        )

        logger.info(
            "Decision reason: %s",
            decision.reason,
        )

        # Re-observe the visible screen before acting.
        # This avoids submitting a decision based on stale cards
        # or outdated betting information.

        try:

            fresh_state, _ = self._observe()

        except Exception as error:

            self.decision_logger.log_execution(
                hand_number=state.hand_number,
                decision_id=decision_id,
                status="decision_discarded",
                error=str(error),
            )

            return

        if fresh_state.signature() != state.signature():

            self.decision_logger.log_execution(
                hand_number=state.hand_number,
                decision_id=decision_id,
                status="decision_discarded",
                error="Observed game state changed.",
            )

            return

        self.memory.mark_action_submitted(
            state,
            decision_id,
        )

        self.pending_action = {
            "decision_id": decision_id,
            "hand_number": state.hand_number,
            "state_key": self.memory.action_key(
                state
            ),
            "submitted_at": monotonic(),
        }

        started_at = perf_counter()

        try:

            self.controller.perform_action(
                action=decision.action,
                amount=decision.amount,
            )

        except Exception as error:

            self.decision_logger.log_execution(
                hand_number=state.hand_number,
                decision_id=decision_id,
                status="click_error",
                error=str(error),
            )

            # Do not blindly retry an ambiguous click.
            raise

        duration = (
            perf_counter() - started_at
        ) * 1000

        self.decision_logger.log_execution(
            hand_number=state.hand_number,
            decision_id=decision_id,
            status="ui_click_completed",
            execution_time_ms=round(
                duration,
                3,
            ),
        )

    def run(self):

        consecutive_errors = 0

        self.event_logger.write(
            stream="sessions",
            event="bot_started",
            payload={
                "player_name": self.config.player_name,
                "simulation_count": self.config.simulation_count,
                "aggression": self.config.aggression,
                "strategy_version": "heuristic_v1",
            },
        )

        try:

            while True:

                try:

                    state, frame = self._observe()

                    consecutive_errors = 0

                except Exception as error:

                    consecutive_errors += 1

                    self.memory.reset_stability()

                    hand_number = (
                        self.memory.last_state.hand_number
                        if self.memory.last_state
                        else 0
                    )

                    screenshot = None

                    if self.last_frame is not None:

                        screenshot = self._save_screenshot(
                            self.last_frame,
                            hand_number,
                        )

                    self.event_logger.log_error(
                        message=str(error),
                        exception_type=type(error).__name__,
                        hand_number=hand_number,
                        screenshot=screenshot,
                    )

                    logger.warning(
                        "Observation error (%s): %s",
                        consecutive_errors,
                        error,
                    )

                    if (
                        consecutive_errors
                        >= self.config.maximum_consecutive_errors
                    ):

                        raise RuntimeError(
                            "Too many consecutive observation errors."
                        ) from error

                    sleep(
                        self.config.polling_interval
                    )

                    continue

                if not self.memory.is_stable(
                    state
                ):

                    sleep(
                        self.config.polling_interval
                    )

                    continue

                if self.memory.is_new_observation(
                    state
                ):

                    self._record_observation(
                        state,
                        frame,
                    )

                if not self._check_pending_action(
                    state
                ):

                    sleep(
                        self.config.polling_interval
                    )

                    continue

                if state.stage == "completed":

                    should_continue = (
                        self._process_completed_hand(
                            state
                        )
                    )

                    if not should_continue:
                        break

                elif (
                    state.is_our_turn
                    and state.stage in (
                        "pre_flop",
                        "flop",
                        "turn",
                        "river",
                    )
                ):

                    self._make_decision(
                        state
                    )

                sleep(
                    self.config.polling_interval
                )

        finally:

            if self.memory.last_state is not None:

                last_hand = (
                    self.memory.last_state.hand_number
                )

                self._record_incomplete(
                    last_hand,
                    "Session ended before a complete "
                    "hand result was recorded.",
                )

            self.event_logger.write(
                stream="sessions",
                event="bot_stopped",
                payload={
                    "completed_hands": len(
                        self.memory.completed_hands
                    ),
                },
            )