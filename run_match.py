"""One command to see bots play each other over the API.

    python run_match.py --variant NLH  --bots equity learner --hands 200
    python run_match.py --variant PLO5 --bots equity maniac nit station random random --hands 100

Starts the server, creates a table, launches every bot as its own OS process
(separate memory; they can only reach the server over HTTP), waits for the
match to finish, then prints the scoreboard. Open http://127.0.0.1:8000 to watch.
"""

import argparse
import logging
import subprocess
import sys
import threading
import time

import requests
from werkzeug.serving import make_server

from server.app import app, start_dealer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="NLH", choices=["NLH", "PLO4", "PLO5", "PLO6"])
    ap.add_argument("--bots", nargs="+", default=["equity", "station"])
    ap.add_argument("--hands", type=int, default=200)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--hand-delay", type=float, default=0.0,
                    help="pause between hands (use ~1.5 to watch in the browser)")
    a = ap.parse_args()
    if not 2 <= len(a.bots) <= 6:
        sys.exit("Need 2 to 6 bots")

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    srv = make_server("127.0.0.1", a.port, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    start_dealer()
    base = f"http://127.0.0.1:{a.port}"
    t = requests.post(base + "/api/tables", json={
        "variant": a.variant, "seats": len(a.bots), "max_hands": a.hands,
        "hand_delay": a.hand_delay,
    }).json()
    tid = t["table_id"]
    print(f"Table {tid} ({a.variant}, {len(a.bots)} seats). Watch: {base}/?table={tid}")

    procs = [
        subprocess.Popen([sys.executable, "-m", "bots.client", "--server", base,
                          "--table", tid, "--brain", kind, "--name", f"{kind}_{i}"],
                         stdout=subprocess.DEVNULL)
        for i, kind in enumerate(a.bots)
    ]
    t0 = time.time()
    try:
        while True:
            time.sleep(1)
            info = next(x for x in requests.get(base + "/api/tables").json() if x["table_id"] == tid)
            print(f"\r  hand {info['hand_no']}/{a.hands}  ({time.time() - t0:.0f}s)", end="", flush=True)
            if info["finished"]:
                break
            if all(p.poll() is not None for p in procs):
                print("\nAll bots exited early.")
                break
    finally:
        for p in procs:
            p.wait(timeout=30) if p.poll() is None else None

    board = requests.get(base + f"/api/tables/{tid}/scoreboard").json()["scoreboard"]
    print("\n\nFinal results:")
    for r in board:
        print(f"  {r['name']:<14} {r['net_chips']:>+9} chips   {r['bb_per_100']:>+8.1f} bb/100   buy-ins: {r['buyins']}")
    print(f"Full hand histories: logs/hands/{tid}.jsonl")
    srv.shutdown()


if __name__ == "__main__":
    main()
