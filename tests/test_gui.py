"""GUI wiring: real widgets on a withdrawn root, stub tools, no dialogs."""

import json
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest import mock

import pytest

from ap_app import config
from ap_app.checklist_view import describe_plan
from ap_app.controller import AppController
from ap_app.main_window import TABS
from ap_app.settings import RigSettings, Settings, load_settings
from ap_app.steps import STEPS

RIG_A, RIG_B = "C8H@f1.9+AP26CC", "C9E@f10.0+ZWO ASI2600MM Pro"


def pump(root, until: Callable[[], bool], timeout: float = 60) -> None:
    """Run Tk events until the condition holds. The controller drains runner events with
    after(): keep servicing Tk, never block in join()."""
    end = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < end, "timed out waiting for the UI"
        root.update()
        time.sleep(0.01)


@pytest.fixture
def box() -> Iterator[mock.MagicMock]:
    with mock.patch("ap_app.controller.messagebox") as m:
        m.askyesno.return_value = True
        yield m


@pytest.fixture
def app(root, tmp_path: Path, stub_tools, box) -> Iterator[AppController]:
    data = tmp_path / "Data"
    for name in (RIG_A, RIG_B, "_Rejects"):
        (data / name).mkdir(parents=True)
    s = Settings(
        raw_light=str(tmp_path / "LIGHT"),
        raw_bias=str(tmp_path / "BIAS"),
        raw_dark=str(tmp_path / "DARK"),
        raw_flat=str(tmp_path / "FLAT"),
        data_root=str(data),
        reject_dir=str(data / "_Rejects"),
        cal_library=str(tmp_path / "lib"),
        cal_output=str(tmp_path / "calout"),
        pixinsight="PI.exe",
    )
    c = AppController(
        s, [], settings_path=tmp_path / "settings.json", root=root, _utest=True
    )
    yield c
    c.runner.stop()
    c.main.top.destroy()


def step(step_id: str):
    return next(s for s in STEPS if s.id == step_id)


def finished(app: AppController, step_id: str) -> Callable[[], bool]:
    return lambda: not app.running and not app.status[step_id].endswith("...")


def test_window_has_the_four_tabs_and_keys(app: AppController):
    nb = app.main.notebook
    assert [nb.tab(i, "text").strip() for i in range(4)] == list(TABS)
    for seq in ("<Control-p>", "<Control-r>", "<Control-period>", "<F5>"):
        assert app.main.top.bind(seq)
    app.main.select_tab(2)
    assert nb.index("current") == 2
    app.main.select_tab(3)
    assert "<optic>@f<ratio>+<camera>" in config.DATA_LAYOUT_TEXT


def test_checklist_lists_all_steps_and_shows_the_commands(app: AppController):
    view = app.main.checklist
    assert list(view.tree.get_children()) == [s.id for s in STEPS]
    view.select("2g")
    assert view.selected_step() == step("2g")
    shown = view.plan_text.get("1.0", "end")
    assert "Cannot run yet: no rig is enabled" in shown
    view.select("2b")
    assert "Blink all the FLATS" in view.plan_text.get("1.0", "end")
    assert view.run_btn.instate(["disabled"])  # manual: nothing to run


def test_describe_plan_lists_commands(app: AppController):
    app.settings.rigs[RIG_A] = RigSettings(enabled=True)
    text = describe_plan(step("2g"), app.plan(step("2g")))
    assert "python -m ap_move_light_to_data" in text and "20_Data" in text


def test_sync_adds_found_rigs_enabled_and_saves(app: AppController, box):
    assert app.found == [RIG_A, RIG_B] and app.settings.rigs == {}
    app.sync()
    win = app.sync_window
    assert win.ticked("new") == {RIG_A, RIG_B}
    win.apply()
    assert app.settings.enabled_rigs() == [RIG_A, RIG_B]
    assert set(load_settings(app._settings_path)[0].rigs) == {RIG_A, RIG_B}
    assert set(app.main.rigs.rows) == {RIG_A, RIG_B}
    app.sync()  # nothing changed now
    assert box.showinfo.called


def test_sync_can_forget_a_rig_that_left_the_disk(app: AppController):
    app.settings.rigs["Old@f5.0+Cam"] = RigSettings(enabled=True)
    app.sync()
    win = app.sync_window
    iid = next(i for i, (k, n) in win._items.items() if n == "Old@f5.0+Cam")
    win._toggle(iid)
    win.apply()
    assert "Old@f5.0+Cam" not in app.settings.rigs


def test_save_validates_then_writes(app: AppController, box):
    app.settings.rigs[RIG_A] = RigSettings(enabled=True)
    app.main.rigs.load(app.settings, app.found)
    app.main.rigs.rows[RIG_A]["max_rms"].set("abc")
    assert app.save() is False and box.showerror.called
    assert not app._settings_path.exists()
    app.main.rigs.rows[RIG_A]["max_rms"].set("0.8")
    app.main.rigs.rows[RIG_A]["max_hfr"].set("")
    app.main.config_view.vars["keys_light"].set("GAIN, OFFSET")
    assert app.save() is True
    saved = json.loads(app._settings_path.read_text(encoding="utf-8"))
    assert saved["keys_light"] == ["GAIN", "OFFSET"]
    assert saved["rigs"][RIG_A]["max_rms"] == 0.8
    assert saved["rigs"][RIG_A]["max_hfr"] is None


def test_edit_marks_unsaved_and_revert_clears(app: AppController):
    app.main.config_view.vars["data_root"].set("elsewhere")
    assert "Unsaved" in app.main.dirty.cget("text")
    app.revert()
    assert app.main.dirty.cget("text") == ""
    assert app.main.config_view.vars["data_root"].get() == app.settings.data_root


def test_save_failure_is_reported_and_keeps_settings_in_memory(
    app: AppController, box, monkeypatch
):
    def boom(*a, **k):
        raise OSError("read-only")

    monkeypatch.setattr("ap_app.controller.save_settings", boom)
    app.main.config_view.vars["unknown_target"].set("NONE")
    assert app.save() is False
    assert box.showerror.called and app.settings.unknown_target == "NONE"


def test_resolved_path_is_shown_under_the_entry(app: AppController, monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    cv = app.main.config_view
    cv.vars["reject_dir"].set("%DATA_ROOT%/rej")
    assert cv._resolved["reject_dir"].cget("text").startswith("= ")
    cv.vars["cal_library"].set("%NOPE%/lib")
    assert "unknown variable %NOPE%" in cv._resolved["cal_library"].cget("text")


def enable_rigs(app: AppController) -> None:
    for name in (RIG_A, RIG_B):
        app.settings.rigs[name] = RigSettings(enabled=True)


def test_preview_runs_every_command_with_dryrun_and_does_not_tick(
    app: AppController, root
):
    enable_rigs(app)
    assert app.start(step("2g"), dryrun=True)
    pump(root, finished(app, "2g"))
    out = app.main.checklist.output_text()
    assert out.count("--dryrun") == 2 * 2  # echoed command + stub's own argv, per rig
    assert app.status["2g"] == "preview ok (2 command(s), exit 0)"
    assert "2g" not in app.settings.done


def test_run_ticks_the_step_and_saves_it(app: AppController, root):
    enable_rigs(app)
    app.start(step("2g"), dryrun=False)
    pump(root, finished(app, "2g"))
    assert "--dryrun" not in app.main.checklist.output_text()
    assert app.status["2g"].startswith("ok")
    assert load_settings(app._settings_path)[0].done == ["2g"]


def test_failed_run_stops_and_is_not_ticked(app: AppController, root, monkeypatch):
    enable_rigs(app)
    monkeypatch.setenv("AP_STUB_EXIT", "5")
    app.start(step("2g"), dryrun=False)
    pump(root, finished(app, "2g"))
    assert app.status["2g"].startswith("failed") and "exit 5" in app.status["2g"]
    assert app.settings.done == []
    assert "exit code 5" in app.main.checklist.output_text()


def test_stop_ends_the_run(app: AppController, root, monkeypatch):
    enable_rigs(app)
    monkeypatch.setenv("AP_STUB_SLEEP", "60")
    app.start(step("2g"), dryrun=False)
    pump(root, lambda: "stub" in app.main.checklist.output_text() or False, 30)
    assert app.main.checklist.stop_btn.instate(["!disabled"])
    app.stop()
    pump(root, finished(app, "2g"))
    assert app.status["2g"] == "stopped"


def test_cannot_start_while_running_or_without_a_plan(
    app: AppController, root, monkeypatch
):
    assert app.start(step("2g"), dryrun=False) is False  # no rig enabled
    assert "Cannot run" in app.main.checklist.output_text()
    assert app.start(step("2b"), dryrun=False) is False  # manual
    enable_rigs(app)
    monkeypatch.setenv("AP_STUB_SLEEP", "60")
    assert app.start(step("2g"), dryrun=False)
    assert app.start(step("2g"), dryrun=False) is False
    app.stop()
    pump(root, finished(app, "2g"))


def test_destructive_step_asks_before_run_not_before_preview(
    app: AppController, root, box
):
    box.askyesno.return_value = False
    assert app.start(step("2f"), dryrun=False) is False
    assert box.askyesno.called
    box.askyesno.reset_mock()
    assert app.start(step("2f"), dryrun=True)
    assert not box.askyesno.called
    pump(root, finished(app, "2f"))
    assert app.status["2f"].startswith("preview")


def test_answer_box_sends_to_the_tool(app: AppController, root, tmp_path, monkeypatch):
    app.settings.rigs[RIG_A] = RigSettings(enabled=True)
    (Path(tmp_path) / "stubs" / "ap_move_light_to_data.py").write_text(
        "a = input('Reject? (y/N) ')\nprint('got', a)\n", encoding="utf-8"
    )
    app.start(step("2g"), dryrun=False)
    view = app.main.checklist
    pump(root, lambda: "(y/N)" in view.output_text())
    view.answer.set("y")
    view._send("y")
    pump(root, finished(app, "2g"))
    assert "got y" in view.output_text()


def test_toggle_done_and_reset(app: AppController, box):
    app.toggle_done("2b")
    assert app.settings.done == ["2b"]
    assert app.main.checklist.tree.set("2b", "done") == "☑"
    app.toggle_done("2b")
    assert app.settings.done == []
    app.toggle_done("2d")
    app.status["2a"] = "failed: x"
    app.reset_checklist()
    assert app.settings.done == [] and app.status == {}


def _fail_writes(monkeypatch):
    def boom(*a, **k):
        raise OSError("read-only")

    monkeypatch.setattr("ap_app.controller.save_settings", boom)


def test_failed_write_after_a_tick_is_shown(app: AppController, monkeypatch):
    _fail_writes(monkeypatch)
    app.toggle_done("2b")
    assert app.settings.done == ["2b"]  # in-memory state stays consistent
    assert "Not saved to disk" in app.main.status.cget("text")


def test_failed_write_after_a_run_is_shown(app: AppController, root, monkeypatch):
    enable_rigs(app)
    _fail_writes(monkeypatch)
    app.start(step("2g"), dryrun=False)
    pump(root, finished(app, "2g"))
    assert app.settings.done == ["2g"]
    assert "Not saved to disk" in app.main.status.cget("text")


def test_failed_save_leaves_the_dirty_flag(app: AppController, box, monkeypatch):
    _fail_writes(monkeypatch)
    app.main.config_view.vars["unknown_target"].set("NONE")
    assert app.save() is False
    assert app._dirty and "Unsaved" in app.main.dirty.cget("text")
    assert "Not saved to disk" in app.main.status.cget("text")


def test_sync_of_an_unreadable_data_root_says_so(app: AppController, box):
    app.settings.data_root = str(Path(app.settings.data_root) / "missing")
    app.settings.rigs["Old@f5.0+Cam"] = RigSettings(enabled=True)
    app.sync()
    assert box.showerror.called and "Cannot read DATA_ROOT" in str(
        box.showerror.call_args
    )
    assert not hasattr(app, "sync_window")  # nothing offered, rigs not forgotten
    assert "Cannot read DATA_ROOT" in app.main.rigs.hint.cget("text")
    assert "Old@f5.0+Cam" in app.settings.rigs


def test_run_logs_step_commands_exit_codes_and_summary(
    app: AppController, root, monkeypatch, caplog
):
    enable_rigs(app)
    monkeypatch.setenv("AP_STUB_EXIT", "5")
    with caplog.at_level("INFO", logger="ap_app.controller"):
        app.start(step("2g"), dryrun=False)
        pump(root, finished(app, "2g"))
    text = caplog.text
    assert "step 2g" in text and "exit code 5" in text and "failed:" in text


def test_quit_with_unsaved_changes_asks_and_cancel_keeps_the_app(
    app: AppController, box, monkeypatch
):
    app.main.config_view.vars["unknown_target"].set("NONE")
    assert app._dirty
    box.askyesnocancel.return_value = None
    gone = mock.MagicMock()
    monkeypatch.setattr(app, "root", gone)
    app.quit()
    box.askyesnocancel.assert_called_once()
    gone.destroy.assert_not_called()
    assert app._dirty


@pytest.mark.parametrize("answer, saved", [(True, True), (False, False)])
def test_quit_saves_or_discards_unsaved_changes(
    app: AppController, box, monkeypatch, answer: bool, saved: bool
):
    app.main.config_view.vars["unknown_target"].set("NONE")
    box.askyesnocancel.return_value = answer
    gone = mock.MagicMock()
    monkeypatch.setattr(app, "root", gone)
    app.quit()
    gone.destroy.assert_called_once()
    assert (app.settings.unknown_target == "NONE") is saved


def test_quit_without_changes_does_not_ask(app: AppController, box, monkeypatch):
    monkeypatch.setattr(app, "root", mock.MagicMock())
    app.quit()
    box.askyesnocancel.assert_not_called()


def test_failed_command_output_is_logged_at_warning(
    app: AppController, root, monkeypatch, caplog
):
    enable_rigs(app)
    monkeypatch.setenv("AP_STUB_EXIT", "5")
    with caplog.at_level("WARNING", logger="ap_app.controller"):
        app.start(step("2g"), dryrun=False)
        pump(root, finished(app, "2g"))
    warned = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("failed:" in m and "exit code 5" in m and "stub" in m for m in warned)


def test_failed_and_stopped_previews_are_highlighted(app: AppController):
    view = app.main.checklist
    for text, bad in (
        ("preview failed (exit 5)", True),
        ("preview stopped", True),
        ("failed", True),
        ("preview ok", False),
    ):
        app.status["2g"] = text
        view.refresh()
        assert ("bad" in view.tree.item("2g", "tags")) is bad, text


def test_answer_with_no_tool_waiting_says_so_and_keeps_the_text(
    app: AppController, caplog
):
    view = app.main.checklist
    view.answer.set("y")
    with caplog.at_level("INFO", logger="ap_app.checklist_view"):
        view._send("y")
    assert view.answer.get() == "y"
    assert "No tool is waiting for input" in app.main.status.cget("text")
    assert "no tool is waiting" in caplog.text
