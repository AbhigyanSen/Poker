"""A bot as an independent HTTP client. Run one per terminal:

    python -m bots.client --table <id> --brain equity  --name Alice
    python -m bots.client --table <id> --brain learner --name Bob

The bot joins the table, then loops: wait for its turn (long-poll),
decide using only its own view, send the action. Bots never talk to each other.
"""

import argparse
import threading
import time

import requests

from .brains import Brain, make_brain


class BotClient:
    def __init__(self, base_url: str, table_id: str, name: str, brain: Brain, verbose=False):
        self.base = base_url.rstrip("/") + f"/api/tables/{table_id}"
        self.name = name
        self.brain = brain
        self.verbose = verbose
        self.http = requests.Session()
        self.token = None
        self.seat = None
        self.last_processed = 0
        self.stop = threading.Event()

    def join(self):
        r = self.http.post(self.base + "/join", json={"name": self.name}, timeout=10)
        r.raise_for_status()
        d = r.json()
        self.seat, self.token = d["seat"], d["token"]
        self.http.headers["X-Token"] = self.token
        if self.verbose:
            print(f"[{self.name}] joined seat {self.seat}")

    def run(self):
        if self.token is None:
            self.join()
        version = -1
        while True:
            r = self.http.get(self.base + "/state", params={"since": version, "wait": 10}, timeout=40)
            if r.status_code == 404:
                return  # table was removed
            r.raise_for_status()
            view = r.json()
            version = view["version"]

            last = view.get("last_hand")
            if last and last["hand_no"] > self.last_processed:
                missed = last["hand_no"] - self.last_processed
                hands = [last]
                if missed > 1:  # several hands ended between polls: backfill
                    hands = self.http.get(self.base + "/history", params={"last": missed},
                                          timeout=10).json()
                for h in hands:
                    if h["hand_no"] <= self.last_processed:
                        continue
                    self.last_processed = h["hand_no"]
                    self.brain.on_hand_end(h, self.seat)
                    if self.verbose:
                        me = next((p for p in h["players"] if p["seat"] == self.seat), None)
                        if me:
                            print(f"[{self.name}] hand {h['hand_no']}: {me['net']:+d} chips")

            if view["finished"] or self.stop.is_set():
                if self.verbose:
                    print(f"[{self.name}] table finished")
                return
            if not view["your_turn"]:
                continue
            if view.get("hold") or view.get("paused"):
                # a human is typing a comment, or the game is paused: wait, then look again
                time.sleep(0.25)
                version = -1
                continue

            delay = view.get("bot_delay") or 0
            move = self.brain.act(view)
            if delay:
                time.sleep(delay)  # "thinking" pause so humans can follow the game
            r = self.http.post(self.base + "/action", json=move, timeout=10)
            if r.status_code != 200:
                if "waiting" in r.text:  # a human started commenting meanwhile: retry later
                    version = -1
                    time.sleep(0.25)
                    continue
                # should not happen; fall back to the safest legal move
                lg = view["legal"]
                safe = {"action": "check"} if lg["can_check"] else {"action": "fold"}
                self.http.post(self.base + "/action", json=safe, timeout=10)
                if self.verbose:
                    print(f"[{self.name}] rejected {move}: {r.text}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--table", required=True)
    ap.add_argument("--brain", default="equity")
    ap.add_argument("--name", default=None)
    a = ap.parse_args()
    name = a.name or f"{a.brain}_{int(time.time()) % 1000}"
    BotClient(a.server, a.table, name, make_brain(a.brain), verbose=True).run()


if __name__ == "__main__":
    main()
