"""Section screenshots and the Excalidraw board of all pages (a column per page and breakpoint, sections
top to bottom).

Everything is cropped from the saved screenshots: no site is visited. Cropping uses a canvas in the
Playwright browser already used for capture, so no image library is needed.
"""

import base64
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import review as review_mod
from .breakpoints import site_runs
from .models import ElementSnapshot, Manifest, ProposalSnapshot
from .report import section_rows

# Painted content Chrome's snapshot does not keep: sections holding it use the live capture's pixels.
LIVE_ONLY = {"canvas", "video", "iframe", "object", "embed"}

DISPLAY_SCALE = 0.5  # board size of a section relative to its CSS size
GAP_X, GAP_BREAKPOINT, GAP_Y = 400, 100, 60  # between pages, between a page's breakpoints, between sections
NOTE_SIZE, ROW_NOTE_SIZE = 20, 28
# ponytail: one budget for all images; 513 MB of 2x PNGs broke the upload, 25 MB is known to pass.
IMAGE_BUDGET = 15_000_000  # bytes of images in the board file, as base64
QUALITY = 0.85  # WebP and JPEG
WEBP_MAX = 16383  # WebP's largest side; Chrome silently writes PNG past it, so longer images go to JPEG

_CROP = """([rects, scale, mime, quality]) => {
  const img = document.getElementById('shot');
  return rects.map(([x, y, w, h]) => {
    x = Math.max(0, Math.round(x)); y = Math.max(0, Math.round(y));
    w = Math.min(Math.round(w), img.naturalWidth - x); h = Math.min(Math.round(h), img.naturalHeight - y);
    if (w < 1 || h < 1) return null;
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(w * scale)); c.height = Math.max(1, Math.round(h * scale));
    c.getContext('2d').drawImage(img, x, y, w, h, 0, 0, c.width, c.height);
    return c.toDataURL(mime, quality).split(',')[1];
  });
}"""


_HIDE = """(css) => {
  document.getElementById('ss-hide')?.remove();
  if (css === null) return;
  const style = document.createElement('style');
  style.id = 'ss-hide';
  style.textContent = css;
  document.documentElement.append(style);
}"""


_FRAME = """(ids) => {
  const rects = ids.map((i) => document.querySelector(`[data-ss-id="${i}"]`)).filter(Boolean)
    .map((n) => n.getBoundingClientRect()).filter((r) => r.width > 0 && r.height > 0);
  if (!rects.length) return null;
  const left = Math.min(...rects.map((r) => r.left)), top = Math.min(...rects.map((r) => r.top));
  const right = Math.max(...rects.map((r) => r.right)), bottom = Math.max(...rects.map((r) => r.bottom));
  return { x: left + scrollX, y: top + scrollY, width: right - left, height: bottom - top };
}"""


class Cropper:
    """One browser for many crops of saved screenshots."""

    def __enter__(self):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self._page = self._browser.new_page()
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()

    def isolated(
        self, run: Path, manifest: Manifest, clips: list[dict], plans: list[tuple[list[str], list[str], bool]]
    ) -> list[bytes | None]:
        """Screenshots of each section from the page's offline copy. plans[i] = (the section's top elements,
        the elements to make transparent first, whether it holds sticky elements). The section is framed
        where its own elements are in the copy, which can differ from the capture when scripts sized the page
        (clips[i] is the fallback).

        A section with sticky elements at most two screens tall only looks finished while scrolled: its pinned
        content sits over what scrolls under it. It is shot as seen at the end of scrolling through it:
        scrolled until its bottom meets the bottom of the screen, keeping what is visible (one screen tall).
        None for a section the copy sizes differently from the capture (the caller uses the live crop).

        The copy opens at the captured size and device. Chrome's snapshot keeps no scripts, so the page
        cannot change or randomize itself; hiding by opacity keeps every box where it was.
        """
        emulation = {}
        if manifest.device:
            d = self._pw.devices[manifest.device]
            emulation = {"user_agent": d["user_agent"], "is_mobile": d["is_mobile"], "has_touch": d["has_touch"]}
        context = self._browser.new_context(
            viewport={"width": manifest.viewport.width, "height": manifest.viewport.height},
            # JavaScript stays on for Playwright's own calls; the snapshot holds no page scripts to run.
            device_scale_factor=manifest.device_scale_factor, **emulation,
        )
        page = context.new_page()
        page.goto((run / manifest.snapshot).resolve().as_uri(), wait_until="load")
        # The copy links web fonts by URL without holding them: wait for them, or text shows in a fallback font.
        page.evaluate("() => document.fonts.ready.then(() => null)")
        shots = []
        for clip, (roots, ids, sticky) in zip(clips, plans):
            live, clip = clip, page.evaluate(_FRAME, roots) or clip
            if clip["width"] < 1 or clip["height"] < 1 or _drifted(clip, live):
                shots.append(None)  # the copy cannot show it as captured: the live crop is used
                continue
            rule = ",".join(f'[data-ss-id="{i}"]' for i in ids)
            # Inserted directly: Playwright's add_style_tag waits for a load event an MHTML page never fires.
            page.evaluate(_HIDE, f"{rule} {{ opacity: 0 !important; }}" if ids else "")
            view = manifest.viewport.height
            # ponytail: a pin over at most one extra screen is a reveal (shot scrolled); longer pinned sections
            # are content scrolling past a pinned label, read best laid out flat.
            if sticky and clip["height"] <= 2 * view + 1:
                top = max(0, clip["y"] + clip["height"] - view)
                page.evaluate("y => window.scrollTo(0, y)", top)
                y = page.evaluate("() => window.scrollY")
                visible_top = max(clip["y"] - y, 0)
                visible = {"x": clip["x"], "y": visible_top, "width": clip["width"],
                           "height": min(clip["y"] + clip["height"] - y, view) - visible_top}
                shots.append(page.screenshot(clip=visible, animations="disabled") if visible["height"] >= 1 else None)
                page.evaluate("() => window.scrollTo(0, 0)")
            else:
                shots.append(page.screenshot(clip=clip, full_page=True, animations="disabled"))
            page.evaluate(_HIDE, None)
        context.close()
        return shots

    def crop(
        self, png: bytes, rects: list[tuple[float, float, float, float]], scale: float = 1.0, mime: str = "image/png",
    ) -> list[bytes | None]:
        """Crops of `png` (rects in screenshot pixels), resized by `scale`, encoded as `mime`; None for an empty crop."""
        data = base64.b64encode(png).decode()
        self._page.set_content(f'<img id="shot" src="data:image/png;base64,{data}">')
        self._page.wait_for_function("document.getElementById('shot').complete")
        return [base64.b64decode(c) if c else None for c in self._page.evaluate(_CROP, [rects, scale, mime, QUALITY])]


def _drifted(frame: dict, live: dict, tolerance: float = 0.1) -> bool:
    """Whether the offline copy sized the section differently from the capture (lost web fonts or script
    styles re-flowing its text, say) by more than `tolerance` of its width or height."""
    return any(abs(frame[k] - live[k]) > tolerance * max(live[k], 1) for k in ("width", "height"))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "section"


def write_section_shots(run: Path, cropper: Cropper) -> list[Path]:
    """RUN/sections/NN-<id or role>.png: one full-resolution screenshot per section of report.json.

    With the page's offline copy (captures since extractor 9), every other section and floating element
    that covers a section is hidden before its screenshot; older captures are cropped from screenshot.png.
    """
    manifest = Manifest.model_validate_json((run / "manifest.json").read_text())
    report = json.loads((run / "report.json").read_text())
    positions = [s["position"] for s in report["sections"]]
    dsf = manifest.device_scale_factor
    rects = [(p["x"] * dsf, p["y"] * dsf, p["width"] * dsf, p["height"] * dsf) for p in positions]
    crops = cropper.crop((run / manifest.screenshot.path).read_bytes(), rects)  # the live capture
    if manifest.snapshot and (run / manifest.snapshot).exists():
        plans = _covering(run, len(positions))
        clean = cropper.isolated(run, manifest, positions, [plan[:3] for plan in plans])
        # The offline copy has no canvas drawings, video frames or iframe contents, and can lay a section out
        # differently: those sections keep the live capture's pixels (what covered them at capture stays).
        crops = [live if plan[3] or shot is None else shot for live, shot, plan in zip(crops, clean, plans)]
    folder = run / "sections"
    if folder.is_dir():
        for old in folder.glob("*.png"):
            old.unlink()
    folder.mkdir(exist_ok=True)
    written = []
    for i, (section, png) in enumerate(zip(report["sections"], crops)):
        if png is None:
            continue
        path = folder / f"{i:02d}-{_slug(section.get('id') or section['role'])}.png"
        path.write_bytes(png)
        written.append(path)
    return written


def _covering(run: Path, count: int) -> list[tuple[list[str], list[str], bool, bool]]:
    """For each section of report.json (same order): its top elements, the elements to hide (the top
    elements of other sections that are painted in front of it), whether it holds sticky elements, and
    whether it holds content the offline copy cannot show (canvas, video, iframe, object, embed). What is painted behind it stays (a
    background the section's text is designed to sit on), and so do wrappers that contain it.
    """
    props = ProposalSnapshot.model_validate_json((run / "proposals.json").read_text())
    review = review_mod.load(run)
    if review is not None and review.proposal_revision != review_mod.proposal_revision(run):
        review = None
    rows, members = section_rows(props, review)
    rows = sorted((r for r in rows if r[3] != "excluded"), key=lambda r: r[4].y)
    elements = {e.id: e for e in ElementSnapshot.model_validate_json((run / "elements.json").read_text()).elements}

    def tops(ids):
        own = set(ids)
        return [e for e in ids if elements[e].parent_id not in own]

    def ancestors(eid):
        out = set()
        while (eid := elements[eid].parent_id) is not None:
            out.add(eid)
        return out

    def context_chain(eid):
        """Stacking contexts from the page root down to the element: (element, z-index). A positioned
        element with a z-index makes one, and so does any fixed or sticky element (its z-index or 0)."""
        chain, node = [], eid
        while node is not None:
            style = elements[node].styles
            z_text, position = style.get("zIndex", "auto"), style.get("position", "static")
            if z_text.lstrip("-").isdigit() and position != "static":
                chain.append((node, int(z_text)))
            elif position in ("fixed", "sticky"):
                chain.append((node, 0))
            node = elements[node].parent_id
        return chain[::-1]

    def in_front(a, b):
        """Whether `a` paints over `b`, by the browser's order: the z-index of the first stacking contexts
        where they differ, then a positioned element over a static one, then the later one in the page.
        # ponytail: z-index and fixed/sticky contexts only; opacity/transform contexts are not followed.
        """
        ca, cb = context_chain(a), context_chain(b)
        k = 0
        while k < len(ca) and k < len(cb) and ca[k][0] == cb[k][0]:
            k += 1
        za, zb = (ca[k][1] if k < len(ca) else 0), (cb[k][1] if k < len(cb) else 0)
        if za != zb:
            return za > zb
        pa = elements[a].styles.get("position", "static") != "static"
        pb = elements[b].styles.get("position", "static") != "static"
        if pa != pb:
            return pa
        return int(a[1:]) > int(b[1:])

    roots = [tops(members[r[0]]) for r in rows]
    hide = []
    for i in range(min(count, len(rows))):
        around = set().union(*(ancestors(e) for e in roots[i])) if roots[i] else set()
        sticky = any(elements[e].styles.get("position") == "sticky" for e in members[rows[i][0]])
        live_only = any(elements[e].tag in LIVE_ONLY for e in members[rows[i][0]])
        hide.append((roots[i], [
            e for j, rs in enumerate(roots) if j != i for e in rs
            if e not in around and any(in_front(e, mine) for mine in roots[i])  # painted in front of it
        ], sticky, live_only))
    return hide + [([], [], False, False) for _ in range(count - len(hide))]


# --- board ---------------------------------------------------------------------------------------------


def latest_per_page(targets) -> list[Path]:
    """One target per page link: the most recent capture (older folders of the same site are left out)."""
    best: dict[str, tuple] = {}
    for target in targets:
        runs = site_runs(target)
        run = (runs.get("laptop") or next(iter(runs.values()))) if runs else target
        manifest = Manifest.model_validate_json((run / "manifest.json").read_text())
        link = (manifest.final_url or manifest.input_url).rstrip("/")
        if link not in best or manifest.captured_at > best[link][0]:
            best[link] = (manifest.captured_at, target)
    return sorted(t for _, t in best.values())


def _columns(target: Path, sections: bool = True) -> list[dict]:
    """A page's columns: one per breakpoint (laptop, tablet, mobile), or one for a single-viewport capture.

    Each holds its note, its breakpoint's screenshot and the sections shown at that breakpoint. Without
    sections, the whole page is one image, and no report is needed.
    """
    runs = site_runs(target) or {None: target}
    report_path = next((p for p in (target / "report-classified.json", target / "report.json") if p.exists()), None)
    if sections or report_path:
        report = json.loads(report_path.read_text())
    else:
        first = Manifest.model_validate_json((next(iter(runs.values())) / "manifest.json").read_text())
        report = {"title": first.title}
    lines = [report.get("title") or "(no title)"]  # no link: the board is for looking, not visiting
    page_class = report.get("classification") or {}
    if page_class:
        lines.append(" · ".join(f"{q}: {c.get('label') or '—'}" for q, c in page_class.items()))
    columns = []
    for bp, run in runs.items():
        manifest = Manifest.model_validate_json((run / "manifest.json").read_text())
        shown = []
        if not sections:
            dsf = manifest.device_scale_factor
            # ponytail: one image per page; Chrome's canvas caps a crop near 32,000 px tall (about 64,000 CSS px
            # at board scale), stack slices if a page ever goes past that.
            full = {"x": 0, "y": 0, "width": manifest.screenshot.width_px / dsf, "height": manifest.screenshot.height_px / dsf}
            shown.append(("full page", full))
        for n, s in enumerate(report["sections"] if sections else [], 1):
            pos = s["position"].get(bp) if bp else s["position"]
            if not pos or pos["width"] <= 0 or pos["height"] <= 0:
                continue  # not shown at this breakpoint
            label = (s.get("classification") or {}).get("label") or s["role"]
            shown.append((f"{n}. {label}", pos))
        columns.append({
            "shots": _saved_shots(run) if sections else {},
            "bp": bp or "page",
            "note": "\n".join(line for line in lines if line),  # no link, no breakpoint: the title is enough
            "screenshot": run / manifest.screenshot.path,
            "dsf": manifest.device_scale_factor,
            "sections": shown,
        })
    return columns


def _png_size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])  # width and height from the PNG header


def _mime(image: bytes) -> str:
    """The type the bytes really are: Chrome falls back to PNG when it can't write the one asked for."""
    if image[:4] == b"RIFF" and image[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg" if image[:2] == b"\xff\xd8" else "image/png"


def _compress(cropper: "Cropper", pngs: list[bytes], budget: int = IMAGE_BUDGET) -> list[bytes]:
    """The images as WebP (JPEG when a side passes WebP's limit), all shrunk by one factor until together
    they fit `budget` bytes of base64."""
    def encode(scale: float) -> list[bytes]:
        out = []
        for p in pngs:
            w, h = _png_size(p)
            s, image = scale, None
            while image is None and s >= scale / 64:  # floor: a PNG Chrome can't draw at all is kept as it is
                mime = "image/webp" if max(w, h) * s <= WEBP_MAX else "image/jpeg"
                image = cropper.crop(p, [(0, 0, w, h)], s, mime)[0]
                s /= 2  # too big for Chrome's canvas: halve this image's density until it can be drawn
            out.append(image or p)
        return out

    def stored(images: list[bytes]) -> int:
        return sum(4 * -(-len(i) // 3) for i in images)  # as base64 in the file

    scale, images = 1.0, encode(1.0)
    for _ in range(5):  # ponytail: five tries, each aimed from the last total; bytes don't follow pixels exactly
        if stored(images) <= budget:
            return images
        scale *= 0.9 * (budget / stored(images)) ** 0.5  # bytes follow the pixel count, so the side by the square root
        images = encode(scale)
    if stored(images) > budget:
        print(f"Warning: the board's images are {stored(images):,} bytes, over the budget of {budget:,}: "
              "the upload may fail.", file=sys.stderr)
    return images


def _key(pos: dict) -> tuple:
    return tuple(round(pos[k]) for k in ("x", "y", "width", "height"))


def _saved_shots(run: Path) -> dict[tuple, list[Path]]:
    """The run's section screenshots (RUN/sections), keyed by their section's position."""
    folder, report_path = run / "sections", run / "report.json"
    if not folder.is_dir() or not report_path.exists():
        return {}
    files = {int(f.name.split("-", 1)[0]): f for f in folder.glob("*.png") if f.name.split("-", 1)[0].isdigit()}
    report = json.loads(report_path.read_text())
    shots: dict[tuple, list[Path]] = {}
    for i, s in enumerate(report["sections"]):
        if i in files:  # sections can share a position (a hero and a full-screen layer over it): kept in order
            shots.setdefault(_key(s["position"]), []).append(files[i])
    return shots


def _base(kind: str, id_: str, x: float, y: float, w: float, h: float) -> dict:
    seed = int(hashlib.sha256(id_.encode()).hexdigest()[:8], 16)
    return {
        "id": id_, "type": kind, "x": x, "y": y, "width": w, "height": h, "angle": 0,
        "strokeColor": "#1e1e1e", "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 1,
        "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [], "frameId": None,
        "roundness": None, "seed": seed, "version": 1, "versionNonce": seed, "isDeleted": False,
        "boundElements": None, "updated": 1, "link": None, "locked": False,
    }


def _text(id_: str, x: float, y: float, text: str, size: int) -> dict:
    lines = text.split("\n")
    el = _base("text", id_, x, y, max(len(line) for line in lines) * size * 0.6, len(lines) * size * 1.25)
    el.update({
        "text": text, "originalText": text, "fontSize": size, "fontFamily": 1, "textAlign": "left",
        "verticalAlign": "top", "containerId": None, "autoResize": True, "lineHeight": 1.25,
    })
    return el


def _image(id_: str, x: float, y: float, w: float, h: float, file_id: str) -> dict:
    el = _base("image", id_, x, y, w, h)
    el.update({"strokeColor": "transparent", "status": "saved", "fileId": file_id, "scale": [1, 1], "crop": None})
    return el


_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"  # ASCII order, so keys sort as text


def _index(n: int) -> str:
    """Excalidraw's fractional z-order key for the n-th element: a0…az, then b00…bzz, then c000…"""
    head, width = "a", 1
    while n >= len(_DIGITS) ** width:
        n -= len(_DIGITS) ** width
        head, width = chr(ord(head) + 1), width + 1
    digits = ""
    for _ in range(width):
        n, d = divmod(n, len(_DIGITS))
        digits = _DIGITS[d] + digits
    return head + digits


def build_board(targets: list[Path], cropper: Cropper, sections: bool = True) -> dict:
    """An Excalidraw scene: pages left to right, each as a column per breakpoint (laptop, tablet, mobile)
    with its sections top to bottom, or the whole page as one image; a note at the top left of every
    column and image.
    """
    elements, pngs = [], {}
    left = 0.0
    for c, target in enumerate(targets):
        for column in _columns(target, sections):
            prefix = f"page{c}-{column['bp']}"
            note = _text(f"{prefix}-note", left, 0, column["note"], ROW_NOTE_SIZE)
            elements.append(note)
            y = note["height"] + 40
            dsf = column["dsf"]
            crops = []
            for _, p in column["sections"]:
                # The section's own screenshot (covering elements hidden) when saved; else a crop of the page.
                if shot := (column["shots"].get(_key(p)) or [None]).pop(0):
                    crops.append(shot.read_bytes())  # its own size, not the section's
                else:
                    rect = (p["x"] * dsf, p["y"] * dsf, p["width"] * dsf, p["height"] * dsf)
                    crops += cropper.crop(column["screenshot"].read_bytes(), [rect])
            widest = note["width"]
            for i, ((label, pos), png) in enumerate(zip(column["sections"], crops)):
                if png is None:
                    continue
                file_id = hashlib.sha256(png).hexdigest()[:40]
                pngs[file_id] = png
                # Full-resolution pixels drawn at board size: zooming in on the board stays sharp (within the budget).
                w, h = (n * DISPLAY_SCALE / dsf for n in _png_size(png))
                elements.append(_text(f"{prefix}-s{i}-note", left, y, label, NOTE_SIZE))
                elements.append(_image(f"{prefix}-s{i}", left, y + NOTE_SIZE * 1.25 + 8, w, h, file_id))
                y += NOTE_SIZE * 1.25 + 8 + h + GAP_Y
                widest = max(widest, w)
            left += widest + GAP_BREAKPOINT
        left += GAP_X - GAP_BREAKPOINT
    files = {
        file_id: {
            "mimeType": _mime(image), "id": file_id, "created": 1, "lastRetrieved": 1,
            "dataURL": f"data:{_mime(image)};base64," + base64.b64encode(image).decode(),
        }
        for file_id, image in zip(pngs, _compress(cropper, list(pngs.values())))
    }
    for n, el in enumerate(elements):
        el["index"] = _index(n)  # Excalidraw+ refuses elements without their z-order key
    return {
        "type": "excalidraw", "version": 2, "source": "section-scan",
        "elements": elements, "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": files,
    }
