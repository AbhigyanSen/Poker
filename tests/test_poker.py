import random

import pytest

from bots.brains import make_brain
from bots.equity import estimate_equity
from poker.cards import from_strs as F
from poker.engine import ActionError, Table, VARIANTS
from poker.evaluator import best_omaha, evaluate, hand_name


def e(s):
    return evaluate(F(s.split()))


# ------------------------------------------------------------- evaluator
def test_hand_categories():
    assert hand_name(e("As Ks Qs Js Ts 2c 3d")) == "Straight flush"
    assert hand_name(e("Ah 2d 3c 4s 5h 9c Kd")) == "Straight"
    assert hand_name(e("Kh Kd Kc 2s 2h 2c 9d")) == "Full house"
    assert hand_name(e("2h 5h 9h Jh Kh Ad Ac")) == "Flush"


def test_kickers_and_wheel():
    assert e("6h 2d 3c 4s 5h 9c Kd") > e("Ah 2d 3c 4s 5h 9c Kd")  # 6-high beats wheel
    assert e("Ah Ad 9c 9s 4h 4c 2d") > e("Ah Ad 9c 9s 3h 3c 2d")
    assert e("Ah Ad 9c 9s 4h 4c Kd") == e("Ah Ad 9c 9s 3h 3c Kd")
    assert e("Kh Kd Kc 2s 2h 2c 9d") > e("Qh Qd Qc As Ah 2c 9d")


def test_omaha_uses_exactly_two_hole_cards():
    # four hearts in hand, only two on board -> no flush in Omaha
    assert hand_name(best_omaha(F("Ah Kh Qh Jh".split()), F("2h 3h 9c 8d 7s".split()))) != "Flush"
    assert hand_name(best_omaha(F("Ah Kh 5c 6d".split()), F("2h 3h 9h 8d 7s".split()))) == "Flush"
    # board straight does not play
    assert hand_name(best_omaha(F("Ac Ad Kc Kd".split()), F("5h 6s 7d 8c 9h".split()))) == "One pair"


# ---------------------------------------------------------------- engine
def make(variant="NLH", seats=2, stack=200, **kw):
    t = Table(variant=variant, max_seats=seats, starting_stack=stack, seed=7, **kw)
    toks = [t.join(f"p{i}")[1] for i in range(seats)]
    return t, toks


def test_heads_up_button_posts_small_blind_and_acts_first():
    t, toks = make()
    t.start_hand()
    sb = t.seats[t.button]
    assert sb.street_bet == 1 and t.to_act == t.button


def test_bots_only_see_their_own_cards():
    t, toks = make(seats=3)
    t.start_hand()
    v = t.view_for(toks[0])
    assert len(v["you"]["hole"]) == 2
    assert all("hole" not in s for s in v["seats"])


def test_illegal_actions_rejected():
    t, toks = make()
    t.start_hand()
    other = toks[1 - t.to_act]
    with pytest.raises(ActionError):
        t.act(other, "call")  # not your turn
    me = toks[t.to_act]
    with pytest.raises(ActionError):
        t.act(me, "check")  # facing the big blind
    with pytest.raises(ActionError):
        t.act(me, "raise", 3)  # below min raise (4)


def test_pot_limit_max_raise():
    t, toks = make("PLO4", stack=1000)
    t.start_hand()
    lg = t.legal(t.to_act)
    # SB 1, BB 2: call 1 makes pot 4, so max raise-to = 2 + 4 = 6
    assert lg["max_raise_to"] == 6


def test_side_pot_and_uncalled_refund():
    t = Table(max_seats=3, starting_stack=100, seed=1, auto_rebuy=False)
    toks = [t.join(f"p{i}")[1] for i in range(3)]
    t.seats[0].stack = 30
    t.start_hand()
    # everybody shoves; chips must be conserved and the short stack can win at most 90
    while t.hand_active:
        i = t.to_act
        lg = t.legal(i)
        t.act(t.seats[i].token, "allin" if lg["can_raise"] else ("call" if lg["can_call"] else "check"))
    total = sum(s.stack for s in t.seats)
    assert total == 230
    assert t.seats[0].stack <= 90


@pytest.mark.parametrize("variant", list(VARIANTS))
@pytest.mark.parametrize("seats", [2, 6])
def test_random_play_conserves_chips(variant, seats):
    rng = random.Random(variant + str(seats))
    t, toks = make(variant, seats, stack=rng.choice([20, 150]))
    for _ in range(150):
        t.start_hand()
        while t.hand_active:
            i = t.to_act
            lg = t.legal(i)
            r = rng.random()
            if lg["can_raise"] and r < 0.3:
                t.act(t.seats[i].token, "raise", rng.randint(lg["min_raise_to"], lg["max_raise_to"]))
            elif lg["can_call"] and r < 0.75:
                t.act(t.seats[i].token, "call")
            elif lg["can_check"]:
                t.act(t.seats[i].token, "check")
            else:
                t.act(t.seats[i].token, "fold")
        total = sum(s.stack for s in t.seats)
        assert total == sum(s.buyins for s in t.seats) * t.starting_stack


# ---------------------------------------------------------------- bots
def test_equity_sanity():
    aa = estimate_equity(["As", "Ad"], [], 1, False, max_iters=1500, time_budget=5, rng=random.Random(0))
    seven_two = estimate_equity(["7c", "2d"], [], 1, False, max_iters=1500, time_budget=5, rng=random.Random(0))
    assert 0.80 < aa < 0.89  # AA vs random hand is ~85%
    assert 0.27 < seven_two < 0.40  # 72o is ~34%
    nuts = estimate_equity(["As", "Ks"], ["Qs", "Js", "Ts"], 2, False, max_iters=200)
    assert nuts == 1.0


@pytest.mark.parametrize("kind", ["random", "station", "equity", "maniac", "nit"])
def test_brains_only_make_legal_moves(kind):
    t, toks = make("PLO4", seats=3)
    brains = {i: make_brain(kind, **({"time_budget": 0.005, "max_iters": 40} if kind in ("equity", "maniac", "nit") else {}))
              for i in range(3)}
    for _ in range(30):
        t.start_hand()
        while t.hand_active:
            i = t.to_act
            move = brains[i].act(t.view_for(toks[i]))
            t.act(toks[i], move["action"], move.get("amount"))  # raises if illegal
