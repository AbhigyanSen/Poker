from dataclasses import asdict, dataclass

from time import perf_counter

from agent.game_state import GameState

from config import BotConfig

from intelligence.monte_carlo import (
    MonteCarloSimulator,
    SimulationResult,
)

from intelligence.strategy import (
    PokerStrategy,
    StrategyDecision,
)


@dataclass(frozen=True)
class DecisionResult:

    decision: StrategyDecision

    simulation: SimulationResult

    computation_time_ms: float

    def to_dict(self) -> dict:

        return asdict(self)


class DecisionEngine:

    def __init__(self, config: BotConfig):

        self.simulator = MonteCarloSimulator(
            simulations=config.simulation_count,
            seed=config.random_seed,
        )

        self.strategy = PokerStrategy(
            config=config
        )

    def decide(
        self,
        state: GameState,
    ) -> DecisionResult:

        started_at = perf_counter()

        if state.stage not in (
            "pre_flop",
            "flop",
            "turn",
            "river",
        ):

            raise ValueError(
                "The current stage does not permit betting."
            )

        if state.opponent_cards:

            raise ValueError(
                "Opponent cards must not be visible "
                "during a betting decision."
            )

        simulation = self.simulator.simulate(
            own_cards=state.own_cards,
            community_cards=state.community_cards,
        )

        decision = self.strategy.decide(
            state=state,
            simulation=simulation,
        )

        elapsed = (
            perf_counter() - started_at
        ) * 1000

        return DecisionResult(
            decision=decision,
            simulation=simulation,
            computation_time_ms=round(
                elapsed,
                3,
            ),
        )