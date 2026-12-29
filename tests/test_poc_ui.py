"""POC windows: drive a short pipeline end to end on a real Tk root."""

import json
import time
import tkinter as tk
from pathlib import Path

import pytest

from ap_app.poc import engine, stubs, ui
from ap_app.poc.grouped.app import GroupedWindow
from ap_app.poc.mono.app import MonoWindow

STEPS = [
    {"module": "ap_a", "args": ["x"]},
    {"kind": "manual", "text": "blink"},
    {
        "name": "G",
        "progress_bars": 1,
        "config": {"rms": {"label": "RMS", "type": "float", "default": 2.0}},
        "group": [{"module": "ap_b", "args": ["--rms", "%rms%"]}, {"module": "ap_c"}],
    },
]


@pytest.fixture
def pipe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AP_STUB_DELAY", "0")
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"env": {}, "steps": STEPS}), encoding="utf-8")
    folder = stubs.install(["ap_a", "ap_b", "ap_c"])
    yield engine.load(path)
    folder.cleanup()


def pump(root: tk.Misc, until, seconds: float = 30) -> None:
    end = time.time() + seconds
    while not until() and time.time() < end:
        root.update()
        time.sleep(0.01)
    assert until()


@pytest.mark.parametrize("cls", [MonoWindow, GroupedWindow])
def test_window_runs_pauses_and_finishes(
    root: tk.Tk, pipe: engine.Pipeline, cls
) -> None:
    top = tk.Toplevel(root)
    win = cls(top, pipe)
    win.run()
    pump(top, lambda: win.waiting)
    assert top.title().endswith("[waiting: blink]")
    win.confirm()
    pump(top, lambda: win.status.get() == "Finished")
    assert "ap_c" in win.log.get("1.0", "end")
    top.destroy()


def test_error_is_shown_with_command_and_exit_code(
    root: tk.Tk, pipe: engine.Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AP_STUB_FAIL", "ap_a")
    top = tk.Toplevel(root)
    win = MonoWindow(top, pipe)
    win.run()
    pump(top, lambda: win.status.get() == "Error")
    assert "-m ap_a x" in win.error.cget("text") and "exit code 2" in win.error.cget(
        "text"
    )
    assert "cannot read file" in win.log.get("1.0", "end")
    top.destroy()


def test_grouped_rows_show_meta_bar_and_expand(
    root: tk.Tk, pipe: engine.Pipeline
) -> None:
    top = tk.Toplevel(root)
    win = GroupedWindow(top, pipe)
    win.run()
    pump(top, lambda: win.waiting)
    win.confirm()
    pump(top, lambda: win.status.get() == "Finished")
    row = win.rows[2]
    assert row.meta_text.cget("text") == "2/2" and float(row.meta["value"]) == 1.0
    win.toggle_all()
    assert row.expanded and row.detail.winfo_manager() == "pack"
    win.toggle_all()
    assert not row.expanded
    top.destroy()


def test_config_dialog_validates_and_feeds_the_run(
    root: tk.Tk, pipe: engine.Pipeline
) -> None:
    step = pipe.steps[2]
    dialog = ui.ConfigDialog(root, step, step.defaults())
    dialog.vars["rms"].set("abc")
    dialog.ok()
    assert dialog.result is None and "not a float" in dialog.problem.cget("text")
    dialog.vars["rms"].set("0.5")
    dialog.ok()
    assert dialog.result == {"rms": 0.5}
    assert pipe.resolve({2: dialog.result})[2][0].args == ("--rms", "0.5")
