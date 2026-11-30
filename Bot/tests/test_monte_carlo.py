import pytest

from intelligence.monte_carlo import (
    MonteCarloSimulator,
)


def test_probabilities_sum_to_one():

    simulator = MonteCarloSimulator(
        simulations=100,
        seed=42,
    )

    result = simulator.simulate(
        own_cards=("AS", "KS"),
        community_cards=(),
    )

    probability_sum = (
        result.win_probability
        + result.loss_probability
        + result.tie_probability
    )

    assert probability_sum == pytest.approx(
        1.0
    )

    assert result.simulations == 100


def test_royal_flush_cannot_lose():

    simulator = MonteCarloSimulator(
        simulations=100,
        seed=42,
    )

    result = simulator.simulate(
        own_cards=("AS", "KS"),
        community_cards=(
            "QS",
            "JS",
            "TS",
            "2D",
            "3C",
        ),
    )

    assert result.win_probability == 1.0

    assert result.loss_probability == 0.0

    assert result.exact_enumeration is True

    assert result.simulations == 990


def test_reproducible_simulations():

    first = MonteCarloSimulator(
        simulations=100,
        seed=42,
    )

    second = MonteCarloSimulator(
        simulations=100,
        seed=42,
    )

    first_result = first.simulate(
        own_cards=("AS", "KS"),
        community_cards=(),
    )

    second_result = second.simulate(
        own_cards=("AS", "KS"),
        community_cards=(),
    )

    assert first_result == second_result


def test_duplicate_cards_are_rejected():

    simulator = MonteCarloSimulator(
        simulations=100
    )

    with pytest.raises(ValueError):

        simulator.simulate(
            own_cards=("AS", "AS"),
            community_cards=(),
        )