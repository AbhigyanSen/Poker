from agent.game_state import GameState
from agent.memory import GameMemory

from data_collection.event_logger import (
    EventLogger,
)

from evaluation.outcome_analyzer import (
    OutcomeAnalyzer,
)


class HandLogger:

    def __init__(
        self,
        logger: EventLogger,
    ):

        self.logger = logger

        self.analyzer = OutcomeAnalyzer()

    def log_completed_hand(
        self,
        state: GameState,
        memory: GameMemory,
        screenshot: str | None,
    ) -> dict:

        starting_information = (
            memory.starting_stacks.get(
                state.hand_number,
                {},
            )
        )

        starting_chips = (
            starting_information.get("chips")
        )

        ending_chips = state.own_chips

        net_chips = (
            ending_chips - starting_chips
            if starting_chips is not None
            else None
        )

        analysis = self.analyzer.analyze(
            state
        )

        summary = {
            "hand_number": state.hand_number,
            "outcome": state.outcome,

            "own_cards": list(
                state.own_cards
            ),

            "community_cards": list(
                state.community_cards
            ),

            "opponent_cards": (
                list(state.opponent_cards)
                if state.opponent_cards
                else None
            ),

            "starting_chips": starting_chips,

            "starting_chips_source": (
                starting_information.get("source")
            ),

            "ending_chips": ending_chips,

            "net_chips": net_chips,

            "final_pot": state.pot,

            "big_blind": state.big_blind,

            "net_big_blinds": (
                net_chips / state.big_blind
                if net_chips is not None
                and state.big_blind > 0
                else None
            ),

            "outcome_analysis": analysis,

            "decision_ids": list(
                memory.decision_ids[
                    state.hand_number
                ]
            ),

            "observations": memory.get_history(
                state.hand_number
            ),

            "visible_final_history": list(
                state.visible_history
            ),

            "final_screenshot": screenshot,
        }

        self.logger.write(
            stream="hands",
            event="hand_completed",
            hand_number=state.hand_number,
            payload=summary,
        )

        return summary

    def log_incomplete_hand(
        self,
        hand_number: int,
        memory: GameMemory,
        reason: str,
    ):

        self.logger.write(
            stream="hands",
            event="hand_incomplete",
            hand_number=hand_number,
            payload={
                "hand_number": hand_number,
                "outcome": None,
                "net_chips": None,
                "reason": reason,
                "decision_ids": list(
                    memory.decision_ids[hand_number]
                ),
                "observations": memory.get_history(
                    hand_number
                ),
            },
        )