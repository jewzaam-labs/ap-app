"""Blank-start window on a real Tk root (skipped without a display)."""

import time
import tkinter as tk
from collections.abc import Callable
from pathlib import Path

import pytest

from ap_app.blank import model
from ap_app.blank.app import BlankWindow
from ap_app.poc import stubs


@pytest.fixture
def win(root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AP_STUB_DELAY", "0")
    folder = stubs.install(t.key for t in model.TOOLS)
    top = tk.Toplevel(root)
    w = BlankWindow(top, model.Pipeline(), tmp_path / "p.json")
    yield w
    w.stop()
    top.destroy()
    folder.cleanup()


def pump(root: tk.Misc, until: Callable[[], bool], seconds: float = 30) -> None:
    end = time.time() + seconds
    while not until() and time.time() < end:
        root.update()
        time.sleep(0.01)
    assert until()


def add(win: BlankWindow, tool: str, **vals: str) -> model.Step:
    step = win.pipe.add(tool, vals, "Blink" if tool == model.MANUAL else "")
    win.changed()
    return step


def test_starts_blank_then_shows_cards_and_saves(win: BlankWindow) -> None:
    assert not win.cards and win.empty.winfo_manager()
    win.open_picker()
    assert win.panel is not None
    add(win, "ap_preserve_header", RAW_LIGHT="C:/raw")
    assert len(win.cards) == 1 and not win.empty.winfo_manager()
    assert model.Pipeline.load(win.path).steps[0].tool == "ap_preserve_header"


def test_run_all_pauses_on_manual_and_finishes(win: BlankWindow) -> None:
    add(win, "ap_preserve_header", RAW_LIGHT="C:/raw")
    manual = add(win, model.MANUAL)
    win.run_all()
    pump(win.root, lambda: win.state(manual).status == "waiting")
    win.confirm()
    pump(win.root, lambda: win.state(manual).status == "ok" and not win.running)
    assert win.state(win.pipe.steps[0]).status == "ok"


def test_error_shows_on_the_failing_card(
    win: BlankWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AP_STUB_FAIL", "ap_preserve_header")
    step = add(win, "ap_preserve_header", RAW_LIGHT="C:/raw")
    win.run([step])
    pump(win.root, lambda: not win.running and win.state(step).status == "error")
    assert "exit code 2" in win.state(step).error
    assert "cannot read file" in win.state(step).output


def test_drag_reorders_and_remove_works(win: BlankWindow) -> None:
    a = add(win, "ap_preserve_header", RAW_LIGHT="C:/raw")
    b = add(win, "ap_empty_directory", EMPTY_DIR="C:/x")
    win.root.update()
    last = win.cards[1].frame
    win.drop(win.cards[0], last.winfo_rooty() + last.winfo_height())
    assert win.pipe.steps == [b, a]
    win.remove(b)
    assert win.pipe.steps == [a]
