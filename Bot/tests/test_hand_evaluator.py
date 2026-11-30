import pytest

from intelligence.hand_evaluator import (
    HandEvaluator,
)


def test_royal_flush():

    evaluator = HandEvaluator()

    result = evaluator.describe(
        hole_cards=("AS", "KS"),
        community_cards=(
            "QS",
            "JS",
            "TS",
            "2D",
            "3C",
        ),
    )

    assert result["score"] == 1


def test_two_pair_beats_one_pair():

    evaluator = HandEvaluator()

    result = evaluator.compare(
        first_hand=("AS", "KS"),
        second_hand=("AC", "QC"),
        community_cards=(
            "AD",
            "7C",
            "2H",
            "KD",
            "9C",
        ),
    )

    assert result == "win"


def test_board_royal_flush_is_tie():

    evaluator = HandEvaluator()

    result = evaluator.compare(
        first_hand=("2H", "3D"),
        second_hand=("4H", "5D"),
        community_cards=(
            "AS",
            "KS",
            "QS",
            "JS",
            "TS",
        ),
    )

    assert result == "tie"


def test_duplicate_cards():

    evaluator = HandEvaluator()

    with pytest.raises(ValueError):

        evaluator.evaluate(
            hole_cards=("AS", "AS"),
            community_cards=(
                "2D",
                "3H",
                "4C",
            ),
        )