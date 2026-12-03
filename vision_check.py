"""Phase 1: check the vision pipeline.

    py vision_check.py
    py vision_check.py --variant PLO5 --opp Robo=equity Nova=maniac Ana=human
    py vision_check.py --me-plays human        (you click for the vision seat)
    py vision_check.py --show                  (also show the bot's own window)

Reads each new table state from a screenshot of the vision seat (only its
own cards are visible), prints a summary, and grades it against the
server's true state. Grading is test scaffolding only: the visionbot
package never talks to the API.
"""

import argparse
import logging
import threading
import time

import requests
from werkzeug.serving import make_server

from bots.brains import make_brain
from bots.client import BotClient
from server.app import app, start_dealer
from visionbot.calibrate import calibrate
from visionbot.cards import templates_ready
from visionbot.eye import Eye
from visionbot.reader import TableReader
from visionbot.report import summary

FIELDS = ("variant", "players", "names", "me", "my_cards", "board", "shown")


def parse_opp(items):
    out = []
    for k, it in enumerate(items):
        name, _, kind = it.partition("=")
        if not kind:
            name, kind = f"{it}_{k + 1}", it
        out.append((name.strip()[:16], kind.strip().lower()))
    return out


def run_bot(client):
    try:
        client.run()
    except Exception as e:
        print(f"[bot {client.name}] stopped: {e}")


def grade(read, v):
    out = {}
    names_t = [s["name"] for s in v["seats"] if s]
    out["variant"] = (read.variant == v["variant"], read.variant, v["variant"])
    out["players"] = (len(read.players) == len(names_t), len(read.players), len(names_t))
    seen_names = sorted(p.name for p in read.players)
    out["names"] = (seen_names == sorted(names_t), seen_names, sorted(names_t))
    me_name = v["you"]["name"]
    seen_me = read.me.name if read.me else None
    out["me"] = (seen_me == me_name, seen_me, me_name)
    me_seat = v["seats"][v["you"]["seat"]]
    if v["you"]["hole"] and not (v["hand_active"] and me_seat["folded"]):
        mine = sorted(c.code for c in read.me.cards) if read.me else []
        out["my_cards"] = (mine == sorted(v["you"]["hole"]), mine, sorted(v["you"]["hole"]))
    board = [c.code for c in read.board]
    out["board"] = (board == v["board"], board, v["board"])
    lh = v.get("last_hand")
    if not v["hand_active"] and lh and lh["hand_no"] == v["hand_no"]:
        truth = {p["name"]: sorted(p["shown_cards"]) for p in lh["players"]
                 if p["shown_cards"] and p["name"] != me_name}
        if truth:
            seen = {p.name: sorted(c.code for c in p.cards)
                    for p in read.players if p is not read.me and p.cards}
            out["shown"] = (seen == truth, seen, truth)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="NLH", choices=["NLH", "PLO4", "PLO5", "PLO6"])
    ap.add_argument("--me", default="Vision", help="name of the vision bot's seat")
    ap.add_argument("--me-plays", default="autopilot", choices=["autopilot", "human"])
    ap.add_argument("--me-brain", default="equity", help="stand-in brain for autopilot")
    ap.add_argument("--opp", nargs="+", default=["Robo=equity", "Nova=maniac", "Max=station"],
                    help="Name=kind, kind: equity maniac nit station random learner human")
    ap.add_argument("--hands", type=int, default=None)
    ap.add_argument("--stack", type=int, default=200)
    ap.add_argument("--blinds", type=int, nargs=2, default=[1, 2])
    ap.add_argument("--bot-delay", type=float, default=1.5)
    ap.add_argument("--hand-delay", type=float, default=3.0)
    ap.add_argument("--settle", type=float, default=0.6, help="wait after a change before the screenshot")
    ap.add_argument("--ocr-scale", type=float, default=1.5)
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--show", action="store_true", help="show the bot's own browser window")
    ap.add_argument("--recalibrate", action="store_true")
    a = ap.parse_args()

    opps = parse_opp(a.opp)
    if not 2 <= len(opps) + 1 <= 6:
        raise SystemExit("Need 1 to 5 opponents (2 to 6 players in total).")

    # ---- game side: server + table + opponents
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    srv = make_server("127.0.0.1", a.port, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    start_dealer()
    base = f"http://127.0.0.1:{a.port}"

    eye = Eye(headless=not a.show)
    if a.recalibrate or not templates_ready():
        print("Making card templates (one time)...")
        print(f"  saved {calibrate(eye.page, base)} templates")

    t = requests.post(base + "/api/tables", json={
        "variant": a.variant, "seats": len(opps) + 1, "max_hands": a.hands,
        "starting_stack": a.stack, "small_blind": a.blinds[0], "big_blind": a.blinds[1],
        "bot_delay": a.bot_delay, "hand_delay": a.hand_delay,
    }, timeout=10).json()
    tid = t["table_id"]
    j = requests.post(f"{base}/api/tables/{tid}/join",
                      json={"name": a.me, "human": a.me_plays == "human"}, timeout=10).json()
    me_token = j["token"]
    seat_url = f"{base}/?table={tid}&token={me_token}"

    clients = []
    if a.me_plays == "autopilot":  # TEMPORARY stand-in until phase 2 (mouse)
        c = BotClient(base, tid, a.me, make_brain(a.me_brain))
        c.seat, c.token = j["seat"], me_token
        c.http.headers["X-Token"] = me_token
        clients.append(c)
    for name, kind in opps:
        if kind == "human":
            h = requests.post(f"{base}/api/tables/{tid}/join",
                              json={"name": name, "human": True}, timeout=10).json()
            print(f"Seat for {name}: {base}/?table={tid}&token={h['token']}")
        else:
            c = BotClient(base, tid, name, make_brain(kind))
            c.join()
            clients.append(c)
    for c in clients:
        threading.Thread(target=run_bot, args=(c,), daemon=True).start()

    # ---- bot side: look at the vision seat
    eye.open(seat_url)
    reader = TableReader(ocr_scale=a.ocr_scale)
    print(f"Table {tid}: {a.variant}, {len(opps) + 1} players. Ctrl+C to stop.")
    print(f"Watch (or play, with --me-plays human) as {a.me}: {seat_url}\n")

    # ---- grading only (truth from the server)
    truth = requests.Session()
    truth.headers["X-Token"] = me_token
    state_url = f"{base}/api/tables/{tid}/state"
    tally = {f: [0, 0] for f in FIELDS}
    last = -1
    try:
        while True:
            r = truth.get(state_url, params={"since": last, "wait": 10}, timeout=30)
            if r.status_code == 404:
                break
            v = r.json()
            if v["version"] == last:
                if v["finished"]:
                    break
                continue
            frame = None
            for _ in range(5):  # screenshot only once the table has settled
                time.sleep(a.settle)
                shot = eye.grab()
                v2 = truth.get(state_url, timeout=10).json()
                if v2["version"] == v["version"]:
                    frame = shot
                    break
                v = v2
            last = v["version"]
            if frame is None:
                continue
            read = reader.read(frame)
            print(summary(read))
            parts = []
            for k, (ok, seen, real) in grade(read, v).items():
                tally[k][0] += ok
                tally[k][1] += 1
                parts.append(f"{k} ok" if ok else f"{k} X (saw {seen}, truth {real})")
            print("   check: " + " | ".join(parts) + "\n")
            if v["finished"]:
                break
    except KeyboardInterrupt:
        pass
    finally:
        print("\nVision accuracy:")
        for k, (ok, n) in tally.items():
            if n:
                print(f"  {k:<9} {ok}/{n}  ({100 * ok / n:.0f}%)")
        try:
            requests.post(f"{base}/api/tables/{tid}/close", timeout=5)
        except requests.RequestException:
            pass
        eye.close()
        srv.shutdown()


if __name__ == "__main__":
    main()