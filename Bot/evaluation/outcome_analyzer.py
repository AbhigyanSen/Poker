import re

from agent.game_state import GameState

from intelligence.hand_evaluator import (
    HandEvaluator,
)


class OutcomeAnalyzer:

    def __init__(self):

        self.evaluator = HandEvaluator()

    def analyze(
        self,
        state: GameState,
    ) -> dict:

        if state.stage != "completed":

            raise ValueError(
                "The hand is not completed."
            )

        result = {
            "observed_outcome": state.outcome,
            "termination_type": "unknown",
            "reason": None,
            "own_hand": None,
            "opponent_hand": None,
            "opponent_cards_known": bool(
                state.opponent_cards
            ),
            "mathematical_outcome": None,
            "outcome_consistent": None,
        }

        if (
            len(state.own_cards) == 2
            and len(state.community_cards) >= 3
        ):

            result["own_hand"] = (
                self.evaluator.describe(
                    state.own_cards,
                    state.community_cards,
                )
            )

        # Showdown: both private hands are visible.

        if (
            len(state.opponent_cards) == 2
            and len(state.community_cards) == 5
        ):

            result["termination_type"] = "showdown"

            opponent_hand = (
                self.evaluator.describe(
                    state.opponent_cards,
                    state.community_cards,
                )
            )

            result["opponent_hand"] = (
                opponent_hand
            )

            mathematical_outcome = (
                self.evaluator.compare(
                    state.own_cards,
                    state.opponent_cards,
                    state.community_cards,
                )
            )

            result["mathematical_outcome"] = (
                mathematical_outcome
            )

            result["outcome_consistent"] = (
                mathematical_outcome
                == state.outcome
            )

            own_name = result[
                "own_hand"
            ]["hand_name"]

            opponent_name = opponent_hand[
                "hand_name"
            ]

            if mathematical_outcome == "win":

                result["reason"] = (
                    f"Bot's {own_name} outranked "
                    f"opponent's {opponent_name}, "
                    f"including tie-breakers."
                )

            elif mathematical_outcome == "loss":

                result["reason"] = (
                    f"Opponent's {opponent_name} "
                    f"outranked bot's {own_name}, "
                    f"including tie-breakers."
                )

            else:

                result["reason"] = (
                    "Both players had equal five-card "
                    "hand values."
                )

            return result

        # Fold: only identify it when supported
        # by the visible activity log.

        visible_log = "\n".join(
            state.visible_history
        )

        if re.search(
            r"\bfolded\b",
            visible_log,
            re.IGNORECASE,
        ):

            result["termination_type"] = "fold"

            if state.outcome == "win":

                result["reason"] = (
                    "Opponent folded. Their private cards "
                    "were not revealed."
                )

            elif state.outcome == "loss":

                result["reason"] = (
                    "Bot folded. Opponent's private cards "
                    "were not revealed."
                )

        if result["reason"] is None:

            result["reason"] = (
                "Outcome was observed, but the available "
                "screen information was insufficient to "
                "determine the termination mechanism."
            )

        return result