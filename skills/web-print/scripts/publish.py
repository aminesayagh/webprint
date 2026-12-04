#!/usr/bin/env python3
"""Publish a board file to Excalidraw+ as a new board:  publish.py board.excalidraw "<board name>"

Creates the board in your collection, fills it, and prints its link. Three settings, each from an
environment variable or else from a file in ~/.config/excalidraw/ (the key is never printed):
  EXCALIDRAW_API_KEY      or api-key      the workspace API key
  EXCALIDRAW_WORKSPACE    or workspace    the workspace id, from a board link: app.excalidraw.com/s/<workspace>/...
  EXCALIDRAW_COLLECTION   or collection   the id of the collection the key can write to
"""
import json
import os
import shlex
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.excalidraw.com/api/v1"


def setting(name: str, file: str) -> str:
    path = Path.home() / ".config/excalidraw" / file
    value = os.environ.get(name) or (path.read_text().strip() if path.exists() else "")
    if not value:
        sys.exit(f"Missing setting: set {name}, or write it to {path}")
    return value


def call(method: str, path: str, body: bytes) -> dict:
    key = setting("EXCALIDRAW_API_KEY", "api-key")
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
    workspace = setting("EXCALIDRAW_WORKSPACE", "workspace")  # all settings checked before any board is made
    collection = setting("EXCALIDRAW_COLLECTION", "collection")
    setting("EXCALIDRAW_API_KEY", "api-key")
    if len(sys.argv) > 3:  # an existing empty board, from a run that failed after creating it
        scene_id = sys.argv[3]
    else:
        created = call("POST", "/scenes", json.dumps({"name": name, "collectionId": collection}).encode())
        scene_id = (created.get("metadata") or created)["id"]
        print(f"Board created, still empty: {scene_id}", file=sys.stderr)
    try:
        call("PUT", f"/scenes/{scene_id}/content", json.dumps(scene).encode())
    except BaseException as e:  # any failure, Ctrl+C included: the board exists, say how to fill it
        retry = shlex.join([sys.executable, str(Path(__file__).resolve()), str(board.resolve()), name, scene_id])
        reason = e.code if isinstance(e, SystemExit) else repr(e)  # the API's own words, as plain text
        sys.exit(f"Filling board {scene_id} failed: {reason}\nFix the cause, then fill the same board: {retry}")
    print(f"https://app.excalidraw.com/s/{workspace}/{scene_id}")


if __name__ == "__main__":
    main()
