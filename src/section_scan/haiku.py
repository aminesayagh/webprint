"""Section labels from screenshots, proposed by Claude Haiku through the `claude` command, with no review.

One request per page: Haiku reads every section screenshot and answers with one label each, chosen from the
same registry as `classify`. The labels go into report-classified.json, where `board --sections` reads them.
"""

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

from .board import _key, _saved_shots
from .breakpoints import site_runs
from .labels import LABELS

Ask = Callable[[list[Path]], list[str]]


def ask_haiku(shots: list[Path]) -> list[str]:
    """One label per screenshot, in order, from `claude -p` with Haiku and only the Read tool."""
    names = list(LABELS)
    registry = "\n".join(f"- {n}: {LABELS[n]['what']}" for n in names)
    files = "\n".join(f"{i + 1}. {p.resolve()}" for i, p in enumerate(shots))
    prompt = (
        "Each image below is one section of a web page, top to bottom. Read every image with the Read tool, "
        "then give one label per image, in the same order, for the section's main purpose.\n\n"
        f"Labels:\n{registry}\n\nImages:\n{files}"
    )
    schema = {
        "type": "object",
        "properties": {"labels": {"type": "array", "items": {"type": "string", "enum": names},
                                  "minItems": len(shots), "maxItems": len(shots)}},
        "required": ["labels"],
    }
    dirs = sorted({str(p.resolve().parent) for p in shots})
    out = subprocess.run(
        ["claude", "-p", prompt, "--model", "haiku", "--tools", "Read", "--allowedTools", "Read",
         "--add-dir", *dirs, "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
         "--output-format", "json", "--json-schema", json.dumps(schema)],
        capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL,
    )
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).strip() or f"claude exited with {out.returncode}")
    labels = json.loads(out.stdout)["structured_output"]["labels"]
    if len(labels) != len(shots):
        raise RuntimeError(f"expected {len(shots)} labels, got {len(labels)}")
    return labels


def section_shots(target: Path, report: dict) -> list[Path | None]:
    """Each section's own screenshot, from the first breakpoint that shows it; None when none was saved."""
    runs = site_runs(target)
    saved = {bp: _saved_shots(run) for bp, run in runs.items()} if runs else {None: _saved_shots(target)}
    found = []
    for s in report["sections"]:
        positions = s["position"].items() if runs else [(None, s["position"])]
        found.append(next((saved[bp][_key(p)][0] for bp, p in positions if p and saved.get(bp, {}).get(_key(p))), None))
    return found


def label(target: Path, ask: Ask = ask_haiku) -> Path:
    """Writes report-classified.json with a label on every section that has a screenshot.

    An earlier report-classified.json (a `classify` run) is the base, so its page classification stays.
    """
    base = target / "report-classified.json"
    report = json.loads((base if base.exists() else target / "report.json").read_text())
    shots = section_shots(target, report)
    asked = [p for p in shots if p]
    answers = iter(ask(asked) if asked else [])
    for s, shot in zip(report["sections"], shots):
        s["classification"] = {"label": next(answers) if shot else None}
    base.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return base
