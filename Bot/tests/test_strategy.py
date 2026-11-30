from dataclasses import replace

from agent.game_state import GameState

from config import BotConfig

from intelligence.monte_carlo import (
    SimulationResult,
)

from intelligence.strategy import (
    PokerStrategy,
)


def make_state() -> GameState:

    return GameState(
        hand_number=1,
        stage="flop",
        own_cards=("AS", "KS"),
        community_cards=("AD", "7C", "2H"),
        opponent_cards=(),
        own_chips=900,
        opponent_chips=850,
        pot=250,
        small_blind=5,
        big_blind=10,
        own_round_bet=0,
        opponent_round_bet=50,
        to_call=50,
        minimum_bet_to=100,
        maximum_bet_to=900,
        is_our_turn=True,
        legal_actions=(
            "fold",
            "call",
            "raise",
            "all_in",
        ),
        outcome=None,
        match_over=False,
        card_confidence=0.95,
        ocr_confidence=0.95,
        visible_history=(),
        raw_text="",
        observed_at="",
    )


def make_simulation(
    wins: int,
) -> SimulationResult:

    return SimulationResult(
        simulations=100,
        wins=wins,
        losses=100 - wins,
        ties=0,
        win_probability=wins / 100,
        loss_probability=(100 - wins) / 100,
        tie_probability=0.0,
        equity=wins / 100,
        exact_enumeration=False,
        standard_error=None,
        seed=42,
    )


def test_weak_equity_folds():

    strategy = PokerStrategy(
        BotConfig()
    )

    decision = strategy.decide(
        make_state(),
        make_simulation(5),
    )

    assert decision.action == "fold"


def test_moderate_equity_calls():

    strategy = PokerStrategy(
        BotConfig()
    )

    decision = strategy.decide(
        make_state(),
        make_simulation(45),
    )

    assert decision.action == "call"


def test_strong_equity_raises():

    strategy = PokerStrategy(
        BotConfig()
    )

    decision = strategy.decide(
        make_state(),
        make_simulation(90),
    )

    assert decision.action == "raise"

    assert (
        100 <= decision.amount <= 900
    )


def test_check_when_no_bet():

    strategy = PokerStrategy(
        BotConfig()
    )

    state = replace(
        make_state(),
        to_call=0,
        legal_actions=("check", "bet"),
    )

    decision = strategy.decide(
        state,
        make_simulation(20),
    )

    assert decision.action == "check"