"""Fast offline bot-vs-bot simulation (no HTTP), for collecting training data.

Each bot still only gets `table.view_for(its_token)`, exactly what the API
would send, so nothing is shared between bots.

    python sim.py --variant NLH --bots equity station --hands 2000
    python sim.py --variant PLO4 --bots equity maniac nit random --hands 500
"""

import argparse
import time

from bots.brains import make_brain
from poker.engine import Table


def run_match(variant, players, hands, seats=None, small_blind=1, big_blind=2,
              starting_stack=200, seed=None, log_path=None, verbose=False):
    """players: list of (name, brain). Returns the scoreboard."""
    table = Table(variant=variant, max_seats=seats or len(players),
                  small_blind=small_blind, big_blind=big_blind,
                  starting_stack=starting_stack, max_hands=hands,
                  seed=seed, log_path=log_path)
    bots = {}
    for name, brain in players:
        seat, token = table.join(name)
        bots[seat] = (token, brain)

    t0 = time.time()
    while table.can_start():
        table.start_hand()
        while table.hand_active:
            token, brain = bots[table.to_act]
            view = table.view_for(token)
            move = brain.act(view)
            table.act(token, move["action"], move.get("amount"), move.get("reason"))
        summary = table.history[-1]
        for seat, (_, brain) in bots.items():
            brain.on_hand_end(summary, seat)
        if verbose and table.hand_no % max(1, hands // 10) == 0:
            lead = table.scoreboard()[0]
            print(f"  hand {table.hand_no}/{hands}  leader: {lead['name']} "
                  f"{lead['bb_per_100']:+.1f} bb/100  ({time.time() - t0:.0f}s)")
    return table.scoreboard()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="NLH", choices=["NLH", "PLO4", "PLO5", "PLO6"])
    ap.add_argument("--bots", nargs="+", default=["equity", "station"])
    ap.add_argument("--hands", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--log", default=None, help="write full hand histories (JSONL)")
    a = ap.parse_args()
    players = []
    for i, kind in enumerate(a.bots):
        kw = {"time_budget": 0.02, "max_iters": 200} if kind in ("equity", "maniac", "nit") else {}
        players.append((f"{kind}_{i}", make_brain(kind, **kw)))
    board = run_match(a.variant, players, a.hands, seed=a.seed, log_path=a.log, verbose=True)
    print("\nFinal results:")
    for r in board:
        print(f"  {r['name']:<14} {r['net_chips']:>+9} chips   {r['bb_per_100']:>+8.1f} bb/100   buy-ins: {r['buyins']}")


if __name__ == "__main__":
    main()
