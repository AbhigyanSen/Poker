from agent.game_state import GameState

from data_collection.event_logger import (
    EventLogger,
)

from intelligence.decision_engine import (
    DecisionResult,
)


class DecisionLogger:

    def __init__(
        self,
        logger: EventLogger,
    ):

        self.logger = logger

    def log_decision(
        self,
        state: GameState,
        result: DecisionResult,
        history: list[dict],
        screenshot: str | None,
    ) -> str:

        return self.logger.write(
            stream="decisions",
            event="decision",
            hand_number=state.hand_number,
            payload={
                "observation": (
                    state.decision_features()
                ),
                "observed_at": state.observed_at,
                "observed_history": history,
                "analysis": result.to_dict(),
                "screenshot": screenshot,
            },
        )

    def log_execution(
        self,
        hand_number: int,
        decision_id: str,
        status: str,
        execution_time_ms: float | None = None,
        error: str | None = None,
    ):

        return self.logger.write(
            stream="decisions",
            event="action_execution",
            hand_number=hand_number,
            payload={
                "decision_id": decision_id,
                "status": status,
                "execution_time_ms": execution_time_ms,
                "error": error,
            },
        )