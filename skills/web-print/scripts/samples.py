#!/usr/bin/env python3
"""One page URL per distinct layout of the chosen routes:  samples.py route-map.json "<pattern>" ["<pattern>"...]

Patterns are written as in the route map summary (`/product/{segment_2}`, `/about`). Prints one absolute URL
per template that any chosen route uses, in route order, then the count on stderr.
"""
import json
import sys
from urllib.parse import urljoin

data = json.load(open(sys.argv[1]))
chosen = sys.argv[2:]
ids = {r["pattern"]: r["id"] for r in data["routes"]}
missing = [p for p in chosen if p not in ids]
if missing:
    sys.exit(f"not in the route map: {', '.join(missing)}")
seen = set()
for pattern in chosen:
    for t in data["templates"]:
        if ids[pattern] in t["route_ids"] and t["id"] not in seen:
            seen.add(t["id"])
            print(urljoin(data["seed"], t["representative"]))
print(f"{len(seen)} layouts", file=sys.stderr)
