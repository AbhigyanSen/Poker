import pytest

from intelligence.probability import (
    calculate_pot_odds,
    calculate_equity,
    calculate_call_ev,
)


def test_pot_odds():

    result = calculate_pot_odds(
        pot=100,
        amount_to_call=50,
    )

    assert result == pytest.approx(
        1 / 3
    )


def test_free_check():

    assert calculate_pot_odds(
        pot=100,
        amount_to_call=0,
    ) == 0


def test_equity():

    result = calculate_equity(
        win_probability=0.60,
        tie_probability=0.10,
    )

    assert result == pytest.approx(
        0.65
    )


def test_positive_call_ev():

    result = calculate_call_ev(
        equity=0.60,
        pot=100,
        amount_to_call=50,
    )

    assert result == pytest.approx(
        40
    )


def test_negative_call_ev():

    result = calculate_call_ev(
        equity=0.20,
        pot=100,
        amount_to_call=50,
    )

    assert result == pytest.approx(
        -20
    )