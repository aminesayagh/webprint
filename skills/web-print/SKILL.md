---
name: web-print
description: Turn a website, or part of it, into a new Excalidraw+ board of screenshots, from one request. Maps the site, keeps the part the user names, captures one page per layout at the chosen breakpoints, and publishes the board. Use when the user writes "web print", or asks for screenshots of a website (or of some of its pages) on a board to present. Not for drawing or editing a board by hand (excalidraw-skill).
---

# web-print

The user sends one request and gets back the link of a new Excalidraw+ board. The `section-scan` and
`route-map` commands do the work; this skill only decides what to run, in which order, and when to ask.

```
S=<this skill's base directory>/scripts
```

**Before the first run:** `section-scan --help` must work, and publishing needs its three settings (see
[publish.md](publish.md)). If either is missing, stop and point the user to the install steps of the
webprint README: https://github.com/aminesayagh/webprint#install

## 1. Read the request

```
web print https://example.com
focus: product pages and the cart     (optional)
pages: https://example.com/legal      (optional, one or more URLs to add)
breakpoints: laptop, mobile           (default: laptop, tablet, mobile)
sections: no                          (default: no, whole pages)
name: Example, product pages          (required)
```

- **No `name`:** ask for it before doing anything else. It's the only question asked up front.
- **`collection`:** boards go to the one collection set for publishing. If the user names another one,
  say where the board goes; they can move it in the app.
- **No `focus`:** capture only the URL given (and any `pages:`), without a map.
- Public pages only: never log in, never fill a form.

## 2. Choose the pages (only with a focus)

Read [focus.md](focus.md), then:

```bash
W=$(mktemp -d)
route-map <url> -o $W/route-map.json --summary $W/route-map.md
```

Pick the routes that match the focus, get one URL per layout with
`python3 $S/samples.py $W/route-map.json "<pattern>" ...`, then add the `pages:` URLs.

**Ask the user, and wait, when:**
- the focus matches no route, or matches several routes equally well (list the candidates);
- the pages to capture are more than 15 (give the count and the routes they come from).

## 3. Capture

One folder per page, numbered in the order they should appear on the board (left to right):

```bash
section-scan capture <url> -o $W/runs/01-<slug> --breakpoints laptop,mobile --scale 2   # 2× density: sharp when zoomed
```

**A blocked site stops everything.** If a capture fails, or a manifest's `http_status` is 401, 403, 429
or 503, or the screenshot shows a bot check ("verify you are human", a captcha), stop. Report which page,
what was seen, and delete `$W`. Don't retry, don't open a visible browser.

## 4. Sections (only with `sections: yes`)

For each page folder: `detect`, `report`, then `label` (Claude Haiku names each section from its
screenshot; see [labels.md](labels.md)).

## 5. Board and publish

```bash
section-scan board $W/runs/* -o $W/board.excalidraw          # add --sections if asked
python3 $S/publish.py $W/board.excalidraw "<name>"                                  # prints the link
rm -rf $W                                                                           # no local copy is kept
```

Banners and popups stay as captured. Send the user the board link, the pages captured (URL and the
route each came from), and anything left out. Details of the upload: [publish.md](publish.md).
