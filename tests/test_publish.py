import sys
from http.client import IncompleteRead
import runpy
import shlex
from pathlib import Path

import pytest

PUBLISH = Path(__file__).parent.parent / "skills" / "web-print" / "scripts" / "publish.py"


def test_a_cut_upload_gives_the_retry_command_quoted_for_the_shell(tmp_path, monkeypatch):  # MAS-159
    board, name = tmp_path / "my board.excalidraw", 'Shop "v2" $HOME'
    board.write_text("{}")
    assert shlex.split(retry_after(IncompleteRead(b""), board, name, monkeypatch))[-3:] == [str(board), name, "SCENE1"]


def retry_after(error: BaseException, board: Path, name: str, monkeypatch) -> str:
    """The retry command publish.py prints when filling the board fails with `error`."""
    return failure(error, board, name, monkeypatch).splitlines()[-1].split(": ", 1)[1]


def failure(error: BaseException, board: Path, name: str, monkeypatch) -> str:
    """What publish.py says when filling the board fails with `error`."""
    for setting in ("EXCALIDRAW_API_KEY", "EXCALIDRAW_WORKSPACE", "EXCALIDRAW_COLLECTION"):
        monkeypatch.setenv(setting, "x")
    publish = runpy.run_path(str(PUBLISH))  # its functions, without running main

    def call(method, path, body):
        if method == "POST":
            return {"id": "SCENE1"}
        raise error

    publish["main"].__globals__["call"] = call
    monkeypatch.setattr("sys.argv", ["publish.py", str(board), name])
    with pytest.raises(SystemExit) as e:
        publish["main"]()
    return str(e.value)


def test_the_retry_command_runs_as_pasted(tmp_path, monkeypatch):  # MAS-164
    monkeypatch.chdir(tmp_path)
    Path("board.excalidraw").write_text("{}")
    retry = retry_after(IncompleteRead(b""), Path("board.excalidraw"), "Shop", monkeypatch)
    assert shlex.split(retry)[:3] == [sys.executable, str(PUBLISH.resolve()), str(tmp_path / "board.excalidraw")]


def test_ctrl_c_during_the_upload_gives_the_retry_command(tmp_path, monkeypatch):  # MAS-165
    board = tmp_path / "board.excalidraw"
    board.write_text("{}")
    assert shlex.split(retry_after(KeyboardInterrupt(), board, "Shop", monkeypatch))[-1] == "SCENE1"


def test_a_refusal_shows_as_plain_text(tmp_path, monkeypatch):  # MAS-169
    board = tmp_path / "board.excalidraw"
    board.write_text("{}")
    said = failure(SystemExit('Excalidraw+ refused PUT /x: 413 "too big"'), board, "Shop", monkeypatch)
    assert 'Excalidraw+ refused PUT /x: 413 "too big"' in said and "SystemExit(" not in said
