def calculate_pot_odds(
    pot: int,
    amount_to_call: int,
) -> float:

    if pot < 0 or amount_to_call < 0:

        raise ValueError(
            "Pot and call amount cannot be negative."
        )

    if amount_to_call == 0:
        return 0.0

    total_pot = (
        pot + amount_to_call
    )

    return amount_to_call / total_pot


def calculate_equity(
    win_probability: float,
    tie_probability: float,
) -> float:

    if not 0 <= win_probability <= 1:
        raise ValueError("Invalid win probability.")

    if not 0 <= tie_probability <= 1:
        raise ValueError("Invalid tie probability.")

    if win_probability + tie_probability > 1.000001:
        raise ValueError("Invalid probability distribution.")

    return (
        win_probability
        + tie_probability / 2
    )


def calculate_call_ev(
    equity: float,
    pot: int,
    amount_to_call: int,
) -> float:
    """
    Simplified showdown EV.

    Assumes no further betting and equal division of tied pots.
    Does not model future opponent actions.
    """

    if not 0 <= equity <= 1:
        raise ValueError("Invalid equity.")

    if pot < 0 or amount_to_call < 0:
        raise ValueError("Invalid chip amount.")

    return (
        equity * (pot + amount_to_call)
        - amount_to_call
    )