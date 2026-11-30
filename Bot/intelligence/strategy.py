from dataclasses import dataclass

from agent.game_state import GameState

from config import BotConfig

from intelligence.monte_carlo import (
    SimulationResult,
)

from intelligence.probability import (
    calculate_pot_odds,
    calculate_call_ev,
)


@dataclass(frozen=True)
class StrategyDecision:

    action: str
    amount: int | None

    reason: str

    pot_odds: float
    estimated_call_ev: float

    strategy_version: str = "heuristic_v1"


class PokerStrategy:

    def __init__(self, config: BotConfig):

        self.config = config

    def _bet_amount(
        self,
        state: GameState,
    ) -> int:

        minimum = state.minimum_bet_to
        maximum = state.maximum_bet_to

        if minimum is None or maximum is None:

            raise ValueError(
                "Betting limits are unknown."
            )

        proposed_amount = (
            minimum
            + int(
                state.pot
                * self.config.aggression
                * 0.5
            )
        )

        return min(
            maximum,
            max(
                minimum,
                proposed_amount,
            ),
        )

    def decide(
        self,
        state: GameState,
        simulation: SimulationResult,
    ) -> StrategyDecision:

        if not state.is_our_turn:

            raise ValueError(
                "Cannot decide outside the bot's turn."
            )

        legal_actions = set(
            state.legal_actions
        )

        if not legal_actions:

            raise ValueError(
                "No legal actions available."
            )

        if state.to_call is None:

            raise ValueError(
                "Call amount is unknown."
            )

        equity = simulation.equity

        to_call = state.to_call

        pot_odds = calculate_pot_odds(
            state.pot,
            to_call,
        )

        call_ev = calculate_call_ev(
            equity,
            state.pot,
            to_call,
        )

        # Higher aggression lowers the threshold
        # for considering a value bet or raise.

        aggressive_threshold = (
            0.80 - 0.20 * self.config.aggression
        )

        def decision(
            action: str,
            reason: str,
            amount: int | None = None,
        ) -> StrategyDecision:

            if action not in legal_actions:

                raise ValueError(
                    f"Strategy produced an illegal action: {action}"
                )

            return StrategyDecision(
                action=action,
                amount=amount,
                reason=reason,
                pot_odds=pot_odds,
                estimated_call_ev=call_ev,
            )

        # No outstanding bet.

        if to_call == 0:

            if equity >= aggressive_threshold:

                if "bet" in legal_actions:

                    return decision(
                        "bet",
                        "Estimated showdown equity exceeds "
                        "the configured aggression threshold.",
                        self._bet_amount(state),
                    )

                if "raise" in legal_actions:

                    return decision(
                        "raise",
                        "Estimated showdown equity supports "
                        "a value raise under the baseline policy.",
                        self._bet_amount(state),
                    )

            if "check" in legal_actions:

                return decision(
                    "check",
                    "Checking avoids additional chip commitment.",
                )

        # Facing an opponent's bet.

        if to_call > 0:

            if (
                equity >= aggressive_threshold
                and "raise" in legal_actions
            ):

                return decision(
                    "raise",
                    "Strong estimated equity under the "
                    "uniform-opponent assumption.",
                    self._bet_amount(state),
                )

            if (
                equity >= pot_odds + 0.03
                and "call" in legal_actions
            ):

                return decision(
                    "call",
                    "Estimated equity exceeds immediate pot "
                    "odds plus a small safety margin.",
                )

            if "fold" in legal_actions:

                return decision(
                    "fold",
                    "Estimated equity is insufficient "
                    "under the baseline call policy.",
                )

        raise RuntimeError(
            "No suitable action found. "
            "The bot will not execute a fallback blindly."
        )