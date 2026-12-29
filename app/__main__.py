"""Starts Uptick: python -m app"""

import argparse
import socket
import sys
import threading
import webbrowser

import uvicorn

from app.main import make_web_app
from app.state import Services

HOST = "127.0.0.1"  # only this computer


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description="Starts Uptick.")
    parser.add_argument("--port", type=int, default=8600)
    parser.add_argument("--no-browser", action="store_true", help="do not open the page")
    options = parser.parse_args()
    address = f"http://localhost:{options.port}"
    if _is_used(options.port):
        print(f"Port {options.port} is already in use. Is Uptick open at {address}?")
        print("Close it there first, or start with another port: python -m app --port 8601")
        return 1
    try:
        web = make_web_app(services := Services())
        services.settings()
    except ValueError as problem:  # a wrong line in .env
        print(problem)
        return 1
    print(f"Uptick runs at {address}  (stop it with Ctrl+C)")
    if not options.no_browser:
        threading.Timer(1, webbrowser.open, [address]).start()
    uvicorn.run(web, host=HOST, port=options.port, log_level="warning")
    return 0


def _is_used(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((HOST, port)) == 0


if __name__ == "__main__":
    sys.exit(main())
