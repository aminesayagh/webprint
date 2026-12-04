# webprint

![web-print: one request, a whole website on one Excalidraw+ board](docs/cover.jpg)

**Screenshot a website, page by page and section by section, and lay it out on an Excalidraw board.**

webprint opens pages in a real browser at laptop, tablet and mobile sizes, splits each page into its
sections (header, hero, pricing, footer…), and maps a whole site into its distinct page layouts, so each
layout is captured once instead of every page. The **web-print** skill for Claude Code ties it together:
one request in the chat, one Excalidraw+ board back.

```
web print https://example.com
focus: product pages and the cart
breakpoints: laptop, mobile
name: Example, product pages
```

> **Status: experimental.** The tools work on real sites, but the output formats may still change.
> Known gaps are listed in [`docs/notice.md`](docs/notice.md).

## Install

You need [uv](https://docs.astral.sh/uv/) (Python 3.12+ is fetched for you). For the skill, you also need
[Claude Code](https://claude.com/claude-code) and an [Excalidraw+](https://plus.excalidraw.com) workspace.

**1. The command-line tools** (`section-scan`, `route-map`) and the browser they drive:

```bash
uv tool install git+https://github.com/aminesayagh/webprint --with-executables-from playwright
playwright install chromium
```

**2. The web-print skill**, inside Claude Code:

```
/plugin install web-print --marketplace aminesayagh/webprint
```

**3. Your Excalidraw+ settings**, used to publish boards. Each one is a file in `~/.config/excalidraw/`
or an environment variable:

| File | Variable | What it is |
|---|---|---|
| `api-key` | `EXCALIDRAW_API_KEY` | An API key of your workspace (Excalidraw+ settings) |
| `workspace` | `EXCALIDRAW_WORKSPACE` | The workspace id, from any board link: `app.excalidraw.com/s/<workspace>/…` |
| `collection` | `EXCALIDRAW_COLLECTION` | The id of the collection where new boards go |

```bash
mkdir -p ~/.config/excalidraw && chmod 700 ~/.config/excalidraw
echo '<your key>'           > ~/.config/excalidraw/api-key
echo '<workspace id>'       > ~/.config/excalidraw/workspace
echo '<collection id>'      > ~/.config/excalidraw/collection
```

**Update** later with `uv tool upgrade webprint` and `/plugin marketplace update webprint`.

## Use it from Claude Code

Write `web print` and a URL. Every line but `name` is optional:

| Line | Meaning | Default |
|---|---|---|
| `focus:` | The part of the site you want, in your words ("blog posts", "checkout") | Only the URL given |
| `pages:` | Extra URLs to add | None |
| `breakpoints:` | Any of `laptop`, `tablet`, `mobile` | All three |
| `sections:` | `yes` splits each page into labelled sections | `no`, whole pages |
| `name:` | The board's name | Asked if missing |

Claude maps the site when there is a focus, captures one page per layout, and sends back the board link.
It asks first when the focus is unclear or more than 15 pages would be captured. It stops if the site
blocks automated visits, and it never logs in or fills a form.

## Use the tools directly

```bash
section-scan capture https://example.com -o runs/example --breakpoints laptop,mobile --scale 2
section-scan board runs/example -o example.excalidraw          # open it at excalidraw.com
route-map https://example.com -o route-map.json --summary route-map.md
```

| Command | What it does |
|---|---|
| `section-scan capture` | Loads a page at each breakpoint: full-page screenshot, every element's box and text |
| `section-scan detect` / `report` | Finds the sections and writes `report.json` and an HTML report |
| `section-scan label` | Names each section from its screenshot with Claude Haiku (needs the `claude` command) |
| `section-scan review` / `export` | Review sections by hand (rename, merge, split), then export them as JSON |
| `section-scan classify` | Labels sections and the page with TypeSafe's Jev model (needs `TYPESAFE_API_KEY`) |
| `section-scan board` | One Excalidraw file with the pages side by side; `--sections` splits them |
| `route-map` | A site's route families (`/product/{slug}` instead of 1,000 URLs), page roles and layouts |

Only `capture` and `route-map` visit the site; everything else works on the saved files. Run any command
with `--help` for its options.

## Documentation

- [`docs/section-scan.md`](docs/section-scan.md): capture, detection, review, breakpoints, the board,
  labels, `report.json` and tuning (`detector.toml`).
- [`docs/route-map.md`](docs/route-map.md): crawling, route families, page roles, templates and the
  output format.
- [`skills/web-print/`](skills/web-print/SKILL.md): how the skill decides what to run.
- [`docs/notice.md`](docs/notice.md): known issues and postponed decisions.

## Limits

- Pages that flow vertically work best. App shells, canvas-heavy pages and scroll-driven animations are
  only partly understood.
- iframes, closed shadow roots and canvas pixels are not inspected.
- `route-map` reads the HTML the server sends and does not run JavaScript, so a site rendered in the
  browser maps poorly.

## Develop

```bash
git clone https://github.com/aminesayagh/webprint.git && cd webprint
uv sync && uv run playwright install chromium
uv run pytest            # uses a real Chromium; about 2 minutes
```

```
src/section_scan/   capture, section detection, review, report, labels, board
src/route_map/      crawling, route families, validation, roles, templates
skills/web-print/   the Claude Code skill and its publish script
.claude-plugin/     plugin and marketplace manifests for Claude Code
tests/, fixtures/   pytest suite and the small pages it captures
evaluation/         annotations and scripts that score the detector
```
