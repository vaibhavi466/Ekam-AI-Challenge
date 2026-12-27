"""Chat with the running bot in the terminal.

Usage: python scripts/chat.py <base_url>
It asks for the read-only database address without showing it on screen.
"""
import json
import sys
import time
import urllib.request
from getpass import getpass


def post(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=65) as response:
        return json.load(response)


def main(base_url: str) -> None:
    db_url = getpass("Read-only database address (hidden): ").strip()
    source_id = post(f"{base_url}/connect", {"db_url": db_url})["source_id"]
    session_id = f"terminal-{int(time.time())}"
    print("Connected. Type a message, or press Enter on an empty line to stop.\n")
    while message := input("Customer: ").strip():
        reply = post(f"{base_url}/chat", {
            "source_id": source_id, "session_id": session_id, "message": message})
        print(f"Bot:      {reply['answer']}\n          handoff: {str(reply['handoff']).lower()}\n")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
