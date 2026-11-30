"""Poker game server (the referee), as a Flask REST API.

Run:   python play.py              (starts the server and opens the browser)
   or  python -m server.app --port 8000

Main endpoints (JSON):
  POST /api/games                        create a full game from the setup screen:
       {"variant": "NLH", "players": [{"type": "human", "name": "Abhigyan"},
                                      {"type": "bot", "name": "Robo", "brain": "equity"}],
        "starting_stack": 200, "small_blind": 1, "big_blind": 2,
        "max_hands": null, "bot_delay": 1.2, "hand_delay": 4}
       -> {"table_id", "humans": [{"name", "seat", "token"}]}
  POST /api/tables                       create an empty table (bots join themselves)
  GET  /api/tables                       list tables
  POST /api/tables/<id>/join             {"name": "bot1", "human": false} -> {"seat", "token"}
  GET  /api/tables/<id>/state            your private view   (header X-Token)
       ?since=<version>&wait=<sec>       long-poll: wait until something changes
  POST /api/tables/<id>/action           {"action": "fold|check|call|raise|allin",
                                          "amount": <raise-to total>, "reason": "..."}  (X-Token)
  POST /api/tables/<id>/typing           human is typing a comment (keeps bots waiting)
  POST /api/tables/<id>/comment          {"text": "..."} explain your last move
  GET  /api/tables/<id>/hint             what the equity bot would do in your seat, and why
  POST /api/tables/<id>/options          {"paused": true/false, "bot_delay": 1.5}
  POST /api/tables/<id>/close            stop the game
  GET  /api/tables/<id>/history?last=20  finished hands (only shown cards revealed)
  GET  /api/tables/<id>/scoreboard
  GET  /api/tables/<id>/spectate         god view for watching bots (all cards)
"""

import argparse
import logging
import os
import threading
import time
import uuid

from flask import Flask, jsonify, request

from bots.brains import EquityBrain, make_brain
from bots.client import BotClient
from poker.engine import ActionError, Table

app = Flask(__name__)
TABLES: dict[str, Table] = {}
HAND_DELAY: dict[str, float] = {}
BOTS: dict[str, list] = {}
LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "logs", "hands")
BRAINS = ("equity", "maniac", "nit", "station", "random", "learner")


def _table(tid):
    t = TABLES.get(tid)
    if t is None:
        return None, (jsonify(error="no such table"), 404)
    return t, None


def _token():
    return request.headers.get("X-Token") or request.args.get("token", "")


@app.errorhandler(ActionError)
def _action_error(e):
    return jsonify(error=str(e)), 400


def _new_table(body):
    tid = body.get("table_id") or uuid.uuid4().hex[:8]
    if tid in TABLES:
        raise ActionError("table id already exists")
    os.makedirs(LOG_DIR, exist_ok=True)
    max_hands = body.get("max_hands")
    t = Table(
        table_id=tid,
        variant=body.get("variant", "NLH"),
        max_seats=int(body.get("seats", 2)),
        small_blind=int(body.get("small_blind", 1)),
        big_blind=int(body.get("big_blind", 2)),
        starting_stack=int(body.get("starting_stack", 200)),
        action_timeout=float(body.get("action_timeout", 15)),
        max_hands=int(max_hands) if max_hands else None,
        seed=body.get("seed"),
        log_path=os.path.join(LOG_DIR, f"{tid}.jsonl"),
    )
    t.bot_delay = max(0.0, min(10.0, float(body.get("bot_delay", 0.0))))
    TABLES[tid] = t
    HAND_DELAY[tid] = float(body.get("hand_delay", 0.3))
    return t


@app.post("/api/tables")
def create_table():
    try:
        t = _new_table(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(table_id=t.table_id, variant=t.variant, seats=t.max_seats), 201


@app.post("/api/games")
def create_game():
    """One call from the setup screen: table + human seats + bots running in the background."""
    body = request.get_json(silent=True) or {}
    players = body.get("players") or []
    if not 2 <= len(players) <= 6:
        return jsonify(error="choose 2 to 6 players"), 400
    for p in players:
        if p.get("type") == "bot" and p.get("brain", "equity") not in BRAINS:
            return jsonify(error=f"unknown bot style {p.get('brain')}"), 400
    body = dict(body, seats=len(players))
    try:
        t = _new_table(body)
    except ValueError as e:
        return jsonify(error=str(e)), 400

    base = request.host_url.rstrip("/")
    humans, clients = [], []
    used = set()
    for k, p in enumerate(players):
        name = (p.get("name") or "").strip()[:16] or (f"Player {k + 1}")
        while name in used:
            name += "'"
        used.add(name)
        if p.get("type") == "human":
            seat, token = t.join(name, human=True)
            humans.append({"name": name, "seat": seat, "token": token})
        else:
            seat, token = t.join(name, human=False)
            brain = make_brain(p.get("brain", "equity"))
            client = BotClient(base, t.table_id, name, brain)
            client.seat, client.token = seat, token
            client.http.headers["X-Token"] = token
            clients.append(client)
    BOTS[t.table_id] = clients
    for c in clients:
        threading.Thread(target=_run_bot, args=(c,), daemon=True).start()
    return jsonify(table_id=t.table_id, humans=humans), 201


def _run_bot(client):
    try:
        client.run()
    except Exception as e:  # a crashed bot simply times out at the table
        print(f"[bot {client.name}] stopped: {e}")


@app.get("/api/tables")
def list_tables():
    return jsonify([
        {"table_id": t.table_id, "variant": t.variant, "seats": t.max_seats,
         "joined": len(t.occupied()), "hand_no": t.hand_no, "max_hands": t.max_hands,
         "finished": t.finished,
         "humans": sum(1 for s in t.seats if s is not None and s.human)}
        for t in TABLES.values()
    ])


@app.post("/api/tables/<tid>/join")
def join(tid):
    t, err = _table(tid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "bot")[:24]
    seat, token = t.join(name, human=bool(body.get("human")))
    return jsonify(seat=seat, token=token)


@app.get("/api/tables/<tid>/state")
def state(tid):
    t, err = _table(tid)
    if err:
        return err
    token = _token()
    t.seat_of(token)  # validates token
    since = request.args.get("since", type=int)
    wait = min(30.0, request.args.get("wait", default=0.0, type=float))
    if since is not None and wait > 0:
        with t.changed:
            t.changed.wait_for(lambda: t.version > since, timeout=wait)
    return jsonify(t.view_for(token))


@app.post("/api/tables/<tid>/action")
def action(tid):
    t, err = _table(tid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    reason = body.get("reason")
    reason = str(reason)[:400] if reason else None
    return jsonify(t.act(_token(), body.get("action"), body.get("amount"), reason))


@app.post("/api/tables/<tid>/typing")
def typing(tid):
    t, err = _table(tid)
    if err:
        return err
    t.typing(_token())
    return jsonify(ok=True)


@app.post("/api/tables/<tid>/comment")
def comment(tid):
    t, err = _table(tid)
    if err:
        return err
    t.comment(_token(), (request.get_json(silent=True) or {}).get("text", ""))
    return jsonify(ok=True)


@app.get("/api/tables/<tid>/hint")
def hint(tid):
    t, err = _table(tid)
    if err:
        return err
    view = t.view_for(_token())
    if not view["your_turn"]:
        return jsonify(error="it's not your turn"), 400
    move = EquityBrain(time_budget=0.3).act(view)
    return jsonify(move)


@app.post("/api/tables/<tid>/options")
def options(tid):
    t, err = _table(tid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    t.set_options(paused=body.get("paused"), bot_delay=body.get("bot_delay"))
    if "hand_delay" in body:
        HAND_DELAY[tid] = max(0.0, min(15.0, float(body["hand_delay"])))
    return jsonify(ok=True)


@app.post("/api/tables/<tid>/close")
def close(tid):
    t, err = _table(tid)
    if err:
        return err
    t.close()
    for c in BOTS.pop(tid, []):
        c.stop.set()
    return jsonify(ok=True)


@app.get("/api/tables/<tid>/history")
def history(tid):
    t, err = _table(tid)
    if err:
        return err
    last = request.args.get("last", default=20, type=int)
    with t.lock:
        return jsonify(list(t.history)[-last:])


@app.get("/api/tables/<tid>/scoreboard")
def scoreboard(tid):
    t, err = _table(tid)
    if err:
        return err
    with t.lock:
        return jsonify(hand_no=t.hand_no, scoreboard=t.scoreboard())


@app.get("/api/tables/<tid>/spectate")
def spectate(tid):
    t, err = _table(tid)
    if err:
        return err
    return jsonify(t.spectator_view())


@app.get("/")
def index():
    with open(os.path.join(os.path.dirname(__file__), "viewer.html"), encoding="utf-8") as f:
        return f.read(), 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}


def dealer_loop():
    """Background thread: starts hands and enforces action timeouts."""
    while True:
        for tid, t in list(TABLES.items()):
            try:
                t.check_timeout()
                with t.lock:
                    if (t.is_full and t.can_start() and not t.bots_blocked()
                            and time.time() - t.last_hand_ended >= HAND_DELAY.get(tid, 0.3)):
                        t.start_hand()
            except Exception as e:  # keep the dealer alive no matter what
                print(f"[dealer] table {tid}: {e}")
        time.sleep(0.02)


_dealer_started = False


def start_dealer():
    global _dealer_started
    if not _dealer_started:
        _dealer_started = True
        threading.Thread(target=dealer_loop, daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    start_dealer()
    print(f"Poker server on http://{a.host}:{a.port}  (open it in a browser)")
    app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
