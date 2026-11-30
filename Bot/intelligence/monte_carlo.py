from dataclasses import asdict, dataclass
from itertools import combinations
from random import Random
from statistics import stdev
from math import sqrt

from config import CARD_CODES

from intelligence.hand_evaluator import (
    HandEvaluator,
)

from intelligence.probability import (
    calculate_equity,
)


@dataclass(frozen=True)
class SimulationResult:

    simulations: int

    wins: int
    losses: int
    ties: int

    win_probability: float
    loss_probability: float
    tie_probability: float

    equity: float

    exact_enumeration: bool

    standard_error: float | None

    seed: int

    assumption: str = (
        "Opponent cards are uniformly distributed "
        "among the remaining unknown cards."
    )

    def to_dict(self) -> dict:

        return asdict(self)


class MonteCarloSimulator:

    def __init__(
        self,
        simulations: int = 2000,
        seed: int | None = None,
    ):

        if simulations < 1:

            raise ValueError(
                "Simulation count must be positive."
            )

        self.simulations = simulations

        self.random = Random(seed)

        self.hand_evaluator = HandEvaluator()

        self.encoded_cards = {
            card: self.hand_evaluator.encode(card)
            for card in CARD_CODES
        }

    def simulate(
        self,
        own_cards: tuple[str, ...],
        community_cards: tuple[str, ...],
    ) -> SimulationResult:

        if len(own_cards) != 2:

            raise ValueError(
                "Two private cards are required."
            )

        if len(community_cards) not in (0, 3, 4, 5):

            raise ValueError(
                "Invalid community card count."
            )

        known_cards = (
            own_cards + community_cards
        )

        if len(known_cards) != len(set(known_cards)):

            raise ValueError(
                "Duplicate cards are not allowed."
            )

        if any(
            card not in self.encoded_cards
            for card in known_cards
        ):

            raise ValueError(
                "Unknown card detected."
            )

        remaining_cards = [
            card
            for card in CARD_CODES
            if card not in known_cards
        ]

        own_encoded = [
            self.encoded_cards[card]
            for card in own_cards
        ]

        community_encoded = [
            self.encoded_cards[card]
            for card in community_cards
        ]

        evaluator = (
            self.hand_evaluator.evaluator
        )

        missing_community_count = (
            5 - len(community_cards)
        )

        seed = self.random.getrandbits(64)

        rng = Random(seed)

        wins = 0
        losses = 0
        ties = 0

        samples = []

        exact_enumeration = (
            missing_community_count == 0
        )

        if exact_enumeration:

            # On the river, enumerate every possible
            # remaining two-card opponent hand.

            scenarios = combinations(
                remaining_cards,
                2,
            )

        else:

            scenarios = (
                rng.sample(
                    remaining_cards,
                    2 + missing_community_count,
                )
                for _ in range(self.simulations)
            )

        for scenario in scenarios:

            opponent_cards = scenario[:2]

            future_community_cards = scenario[2:]

            opponent_encoded = [
                self.encoded_cards[card]
                for card in opponent_cards
            ]

            full_board = (
                community_encoded
                + [
                    self.encoded_cards[card]
                    for card in future_community_cards
                ]
            )

            own_score = evaluator.evaluate(
                full_board,
                own_encoded,
            )

            opponent_score = evaluator.evaluate(
                full_board,
                opponent_encoded,
            )

            if own_score < opponent_score:

                wins += 1
                samples.append(1.0)

            elif own_score > opponent_score:

                losses += 1
                samples.append(0.0)

            else:

                ties += 1
                samples.append(0.5)

        total = wins + losses + ties

        win_probability = wins / total
        loss_probability = losses / total
        tie_probability = ties / total

        equity = calculate_equity(
            win_probability,
            tie_probability,
        )

        standard_error = None

        if not exact_enumeration and total > 1:

            standard_error = (
                stdev(samples) / sqrt(total)
            )

        return SimulationResult(
            simulations=total,
            wins=wins,
            losses=losses,
            ties=ties,
            win_probability=win_probability,
            loss_probability=loss_probability,
            tie_probability=tie_probability,
            equity=equity,
            exact_enumeration=exact_enumeration,
            standard_error=standard_error,
            seed=seed,
        )