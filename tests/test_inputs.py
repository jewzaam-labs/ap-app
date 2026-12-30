"""Input hardening: numbers, log file, saved window geometry."""

import logging
import sys
import tkinter as tk
from pathlib import Path
from unittest import mock

import pytest

from ap_app import log
from ap_app.config_view import parse_number
from ap_app.main_window import DEFAULT_GEOMETRY, MainWindow


@pytest.mark.parametrize("text", ["nan", "NaN", "inf", "-inf", "infinity"])
def test_parse_number_rejects_non_finite(text: str):
    with pytest.raises(ValueError, match="not a number"):
        parse_number(text, "Max RMS", low=0, high=None)


def test_parse_number_accepts_a_plain_number():
    assert parse_number("2.5", "Max RMS", low=0, high=None) == 2.5


def test_unwritable_log_file_falls_back_to_stderr(tmp_path: Path, caplog):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    hook = sys.excepthook
    try:
        log.setup_logging(log_file=str(blocker / "sub" / "ap.log"))
        root = logging.getLogger()
        assert root.handlers and all(
            not isinstance(h, logging.FileHandler) for h in root.handlers
        )
    finally:
        sys.excepthook = hook
        logging.basicConfig(force=True)


def _window() -> MainWindow:
    win = MainWindow.__new__(MainWindow)  # no Tk: only the geometry call matters
    win.top = mock.MagicMock()
    return win


@pytest.mark.parametrize("saved", ["garbage", "10x10+a+b", "0x0;rm", ""])
def test_bad_saved_geometry_uses_the_default(saved: str):
    win = _window()
    win._set_geometry(saved, 1.0)
    win.top.geometry.assert_called_once_with(DEFAULT_GEOMETRY)


def test_good_saved_geometry_is_used():
    win = _window()
    win._set_geometry("800x600+10+-20", 1.0)
    win.top.geometry.assert_called_once_with("800x600+10+-20")


def test_tcl_error_on_saved_geometry_uses_the_default():
    win = _window()
    win.top.geometry.side_effect = [tk.TclError("bad"), None]
    win._set_geometry("100x100+1+1", 1.0)
    assert win.top.geometry.call_args_list[-1].args == (DEFAULT_GEOMETRY,)
