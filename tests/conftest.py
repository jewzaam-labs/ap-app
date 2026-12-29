"""Shared fixtures: stub tool modules and a Tk root that skips without a display."""

import os
import sys
import textwrap
import tkinter as tk
from pathlib import Path

import pytest

from ap_app import steps

STUB = textwrap.dedent("""\
    import os, sys, time
    print("stub", os.path.basename(sys.argv[0]), *sys.argv[1:], flush=True)
    time.sleep(float(os.environ.get("AP_STUB_SLEEP", "0")))
    sys.exit(int(os.environ.get("AP_STUB_EXIT", "0")))
    """)


@pytest.fixture
def stub_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every ap_* module the steps call, shadowed by a stub on PYTHONPATH."""
    folder = tmp_path / "stubs"
    folder.mkdir()
    modules = {c.module for s in steps.STEPS for c in _all_commands(s)}
    for module in modules:
        (folder / f"{module}.py").write_text(STUB, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(folder))
    return folder


def _all_commands(step: steps.Step) -> list[steps.Command]:
    from ap_app.settings import RigSettings, Settings

    settings = Settings(rigs={"R@f1.0+C": RigSettings(enabled=True)})
    settings.discover_source = settings.discover_reference = "x"
    return steps.make_plan(step, settings).commands


@pytest.fixture(scope="module")
def root():
    try:
        tk_root = tk.Tk()
    except tk.TclError:
        if os.environ.get("AP_APP_REQUIRE_DISPLAY"):
            raise  # CI: the GUI tests must run, not skip
        pytest.skip("no display")
    tk_root.withdraw()
    yield tk_root
    tk_root.update_idletasks()
    tk_root.destroy()


def python() -> str:
    return sys.executable
