#!/usr/bin/env python3
"""Publish a board file to Excalidraw+ as a new board:  publish.py board.excalidraw "<board name>"

Creates the board in the collection Main, fills it, and prints its link. The workspace key is read from
~/.config/excalidraw/api-key and never printed.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.excalidraw.com/api/v1"
WORKSPACE, MAIN = "5hCHI8t6PZ6", "RI6I7afabg"  # the key reaches the collection Main only


def call(method: str, path: str, body: bytes) -> dict:
    key = (Path.home() / ".config/excalidraw/api-key").read_text().strip()
    req = urllib.request.Request(f"{API}{path}", data=body, method=method, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            text = r.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit(f"Excalidraw+ refused {method} {path}: {e.code} {e.read().decode()[:2000]}")
    return json.loads(text) if text.strip() else {}


def main() -> None:
    board, name = Path(sys.argv[1]), sys.argv[2]
    scene = json.loads(board.read_text())
    if len(sys.argv) > 3:  # an existing empty board, from a run that failed after creating it
        scene_id = sys.argv[3]
    else:
        created = call("POST", "/scenes", json.dumps({"name": name, "collectionId": MAIN}).encode())
        scene_id = (created.get("metadata") or created)["id"]
    call("PUT", f"/scenes/{scene_id}/content", json.dumps(scene).encode())
    print(f"https://app.excalidraw.com/s/{WORKSPACE}/{scene_id}")


if __name__ == "__main__":
    main()
