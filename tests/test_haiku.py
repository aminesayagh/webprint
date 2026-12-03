import json
from pathlib import Path

from typer.testing import CliRunner

from section_scan import haiku
from section_scan.cli import app

FIXTURES = Path(__file__).parent.parent / "fixtures"


def cli(*args):
    return CliRunner().invoke(app, [str(a) for a in args])


def test_each_section_gets_the_label_of_its_own_screenshot_and_the_board_shows_it(tmp_path):
    site = tmp_path / "responsive"
    assert cli("capture", (FIXTURES / "responsive.html").resolve().as_uri(), "-o", site).exit_code == 0
    assert cli("detect", site).exit_code == 0
    assert cli("report", site).exit_code == 0
    asked = []

    def fake_haiku(shots):  # stands in for the paid model
        asked.extend(shots)
        return [f"label{i}" for i in range(len(shots))]

    out = haiku.label(site, ask=fake_haiku)
    sections = json.loads(out.read_text())["sections"]
    assert len(asked) == len(sections) and all(p.exists() for p in asked)  # one screenshot per section
    assert [s["classification"]["label"] for s in sections] == [f"label{i}" for i in range(len(sections))]
    board = tmp_path / "board.excalidraw"
    assert cli("board", site, "-o", board, "--sections").exit_code == 0
    texts = [e["text"] for e in json.loads(board.read_text())["elements"] if e["type"] == "text"]
    assert any(t.endswith(". label0") for t in texts)
