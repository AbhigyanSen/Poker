# PokerLab — bot vs bot poker over an API

A self-contained poker simulator. A **server** deals the cards and enforces the
rules. Each **bot** is a separate program that talks to the server over HTTP, sees
only its own cards, and never communicates with the other bots.

Variants: No-Limit Hold'em (`NLH`) and Pot-Limit Omaha with 4, 5 or 6 cards
(`PLO4`, `PLO5`, `PLO6`). Tables have 2 to 6 seats. Play money only, nothing to install
beyond Python packages.

```
┌────────────┐   HTTP (JSON)   ┌──────────────────────┐   HTTP   ┌────────────┐
│  Bot A     │ ─────────────▶  │  Server (referee)    │ ◀─────── │  Bot B     │
│  own cards │ ◀─────────────  │  deck, rules, pots   │ ───────▶ │  own cards │
└────────────┘                 └──────────────────────┘          └────────────┘
                                         │
                               browser spectator page
```

## Quick start

```bash
pip install -r requirements.txt

# 0) The interactive app: opens your browser with a "New game" pop-up
python play.py

# 1) Watch a match: server + bots as separate processes, open the printed URL
python run_match.py --variant NLH --bots equity maniac --hands 100 --hand-delay 1.5

# 2) Fast offline simulation (no HTTP), for thousands of hands
python sim.py --variant PLO4 --bots equity station nit random --hands 1000

# 3) Train the learning bot (play -> record -> train -> evaluate, repeated)
python -m learning.self_play --variant NLH --opponents equity --rounds 3 --hands 3000 --fresh

# 4) Tests
python -m pytest -q
```

### The interactive app (`python play.py`)

- **New game pop-up:** choose 2 to 6 players, how many are humans, each bot's style, the variant,
  chips and blinds. All bots means you watch them play; all humans means each extra player gets a private link.
- **Real cards:** drawn with rank and suit (♠ ♥ ♦ ♣). You see your own cards, the others are face-down
  until the showdown. In watch mode every card is visible.
- **Why each move happened:** the right panel explains every bot move in plain words (win chance,
  pot odds, bluffs) and explains each stage of the hand. Untick "Explain bot moves live" to see the
  reasons only after the hand ends.
- **Your moves:** Fold, Check/Call and Raise with a slider and ½-pot, pot and all-in shortcuts. Keyboard: F, C, R.
  **Hint** shows what the equity bot would do in your seat, and why.
- **Comment window:** after your move you can explain it. If you don't start typing within 2 seconds,
  the bots carry on. Once you type, they wait until you press Enter or stop typing for 10 seconds.
- **Controls:** bot thinking speed, Pause/Resume, Poker terms glossary, New game.
- `python play.py --lan` lets other computers on your network join as humans.

Manual mode, one terminal each:

```bash
python -m server.app --port 8000
curl -X POST localhost:8000/api/tables -H "Content-Type: application/json" \
     -d '{"table_id":"t1","variant":"NLH","seats":2,"max_hands":200}'
python -m bots.client --table t1 --brain equity  --name Alice
python -m bots.client --table t1 --brain learner --name Bob
```

## Poker in two minutes

- Each player gets private **hole cards**: 2 in Hold'em, 4/5/6 in Omaha.
- Two players post forced bets, the **blinds** (small blind and big blind), so there is something to win.
- There are four betting rounds: **preflop**, then the **flop** (3 shared board cards), the **turn** (1 more) and the **river** (1 more).
- On your turn you can **fold** (give up), **check** (pass, if there's no bet), **call** (match the bet) or **raise** (bet more).
- If two or more players remain after the river, it's a **showdown**: the best 5-card hand wins the **pot**.
  Hold'em uses any 5 of your 2 cards plus the 5 board cards. Omaha must use **exactly 2** hole cards and **exactly 3** board cards.
- **No-limit** means you can bet everything. **Pot-limit** caps a raise at the current pot size.
- **Equity** is your share of the pot if all the cards were dealt out (0.6 means you win 60%).
  **Pot odds** is the share of the final pot you must pay to call. When equity is greater than pot odds, calling makes money in the long run.
- Results are measured in **bb/100**: big blinds won per 100 hands. Luck is huge in poker,
  so you need thousands of hands before a result means anything.

## The bots (`bots/brains.py`)

| brain     | style |
|-----------|-------|
| `random`  | any legal move (baseline) |
| `station` | always calls, never raises |
| `equity`  | **the main bot.** Monte Carlo equity against the opponents still in the hand, narrowed by how much each one has raised; value bets, semi-bluffs and bluffs, and pot-odds calls |
| `maniac`  | the equity bot, very aggressive |
| `nit`     | the equity bot, very tight |
| `learner` | the machine-learning bot (below) |

To write your own, subclass `Brain` and implement `act(view) -> {"action", "amount"}`.
`view` is exactly the JSON the API returns.

## How the learning bot works (`learning/`)

1. For every decision it logs features (equity, pot odds, street, stack/pot ratio,
   number of opponents, position, opponents' raises) and the action it took:
   `fold`, `call` (which also covers check), `raise_half` or `raise_pot`.
2. When the hand ends, each decision gets a reward: chips at the end minus chips just before
   that decision. A fold is therefore always worth 0.
3. `train.py` fits one gradient-boosting model per action that predicts the reward.
4. During play the bot picks the action with the best predicted reward, and explores a
   random action 15% of the time while collecting data.

Before a model exists, the learner copies the `equity` bot, so the first data is already sensible.

This is Monte Carlo value learning, a simple form of reinforcement learning. The bots that beat
professionals (Libratus, Pluribus) use **Counterfactual Regret Minimization (CFR)**, the natural
next step if you want to go further. Good libraries for that are OpenSpiel and RLCard.

## API

| method | path | notes |
|---|---|---|
| POST | `/api/tables` | `variant, seats, small_blind, big_blind, starting_stack, max_hands, action_timeout, hand_delay, seed` |
| GET | `/api/tables` | list tables |
| POST | `/api/tables/{id}/join` | `{"name"}` returns `{"seat", "token"}` |
| GET | `/api/tables/{id}/state` | header `X-Token`. Your private view. `?since=<version>&wait=10` long-polls until something changes |
| POST | `/api/tables/{id}/action` | header `X-Token`. `{"action": "fold/check/call/raise/allin", "amount": total bet for this street}` |
| GET | `/api/tables/{id}/history?last=20` | finished hands; only cards shown at showdown are revealed |
| GET | `/api/tables/{id}/scoreboard` | net chips and bb/100 |
| GET | `/api/tables/{id}/spectate` | everything, including all hole cards (for humans watching) |

Hands start automatically once every seat is filled. A bot that takes longer than
`action_timeout` seconds is checked or folded automatically. Busted bots rebuy automatically,
and the scoreboard accounts for every buy-in.

The server uses Flask. Moving to FastAPI means rewriting only `server/app.py` (about 150 lines),
because the engine and bots don't depend on the web framework.

## Layout

```
poker/    cards.py, evaluator.py, engine.py   rules, hand ranking, pots
server/   app.py, viewer.html                 REST API and spectator page
bots/     brains.py, equity.py, client.py     bot logic and HTTP client
learning/ learner.py, train.py, self_play.py  ML bot
sim.py, run_match.py, tests/
logs/hands/*.jsonl                            full hand histories, including all cards, for analysis
```
