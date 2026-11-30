"""Start the poker app and open it in your browser.

    python play.py
    python play.py --port 8080
    python play.py --lan      # let other computers on your network join as humans
"""

import argparse
import logging
import socket
import threading
import time
import webbrowser

from server.app import app, start_dealer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--lan", action="store_true", help="listen on all network interfaces")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    host = "0.0.0.0" if a.lan else "127.0.0.1"
    url = f"http://127.0.0.1:{a.port}/"
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    start_dealer()
    print(f"Poker app running at {url}")
    if a.lan:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            print(f"Other computers can use http://{ip}:{a.port}/")
        except OSError:
            pass
    print("Press Ctrl+C to stop.")
    if not a.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.0), webbrowser.open(url)), daemon=True).start()
    app.run(host=host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
