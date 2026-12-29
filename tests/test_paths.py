import os
from pathlib import Path

import pytest

from ap_app import paths


def test_expand_is_case_insensitive_and_nested(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("Dropbox", "/db")
    text, unknown = paths.expand("%DROPBOX%/x/%reject%", {"REJECT": "%dropbox%/r"})
    assert (text, unknown) == ("/db/x//db/r", [])


def test_expand_reports_unknown_and_keeps_text(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("NOPE", raising=False)
    assert paths.expand("a/%NOPE%/b", {}) == ("a/%NOPE%/b", ["NOPE"])


def test_resolve_paths_flags_empty_and_unknown(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("NOPE", raising=False)
    raw = {"data_root": "/d", "reject_dir": "%DATA_ROOT%/rej", "cal_output": ""}
    raw["cal_library"] = "%NOPE%/lib"
    resolved, problems = paths.resolve_paths(raw)
    assert resolved["reject_dir"] == "/d/rej"
    assert "cal_output: not set" in problems
    assert "cal_library: unknown variable %NOPE%" in problems


def test_scan_rigs_keeps_only_rig_shaped_folders(tmp_path: Path):
    for name in (
        "C9E@f10.0+ZWO ASI2600MM Pro",
        "SQA55@f5.3+AP26CC",
        "_Rejects",
        "notes",
        "bad@fx+cam",
    ):
        (tmp_path / name).mkdir()
    (tmp_path / "C8H@f1.9+AP26CC").write_text("a file, not a rig")
    assert paths.scan_rigs(str(tmp_path)) == [
        "C9E@f10.0+ZWO ASI2600MM Pro",
        "SQA55@f5.3+AP26CC",
    ]


def test_scan_rigs_missing_folder_is_empty():
    assert paths.scan_rigs(os.path.join("no", "such", "folder")) == []


def test_sync_plan_new_and_gone():
    plan = paths.sync_plan(["a", "b"], ["b", "c"])
    assert (plan.new, plan.gone, bool(plan)) == (["a"], ["c"], True)
    assert not paths.sync_plan(["a"], ["a"])


def test_expand_reports_cyclic_and_self_referencing_names(monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    text, bad = paths.expand("%A%/x", {"A": "%B%", "B": "%A%"})
    assert bad and set(bad) <= {"A", "B"} and "%" in text
    assert paths.expand("%A%", {"A": "%A%"})[1] == ["A"]


def test_resolve_paths_says_circular_not_unknown():
    _, problems = paths.resolve_paths(
        {"data_root": "%REJECT_DIR%", "reject_dir": "%DATA_ROOT%"}
    )
    assert any("circular variable" in p for p in problems)
    assert not any("unknown variable" in p for p in problems)


def test_read_rigs_reports_and_logs_an_unreadable_root(tmp_path: Path, caplog):
    rigs, error = paths.read_rigs(str(tmp_path / "missing"))
    assert rigs == [] and error
    assert any(r.levelname == "WARNING" for r in caplog.records)
    assert paths.read_rigs(str(tmp_path)) == ([], "")


def test_blank_variable_is_reported_not_expanded(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BLANKVAR", "  ")
    assert paths.expand("%BLANKVAR%/x", {}) == ("%BLANKVAR%/x", ["BLANKVAR"])
    _, problems = paths.resolve_paths(
        {"data_root": "/d", "reject_dir": "%BLANKVAR%/r", "cal_output": "%CAL_OUTPUT%"}
    )
    assert "reject_dir: blank variable %BLANKVAR%" in problems
    assert "cal_output: circular variable %CAL_OUTPUT%" in problems
