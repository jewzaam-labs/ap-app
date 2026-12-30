"""Blank-start model: add/move/remove, save/load, cull passes, engine hand-off."""

from pathlib import Path

import pytest

from ap_app.blank import model
from ap_app.blank.model import Pass, Pipeline
from ap_app.poc import engine, stubs


def built() -> Pipeline:
    p = Pipeline()
    p.add("ap_preserve_header", {"RAW_LIGHT": "C:\raw"})
    p.add("ap_cull_light", {"BLINK_DIR": "C:\b", "REJECT_DIR": "C:\rej"})
    p.add(model.MANUAL, text="Blink the flats")
    return p


def test_add_move_remove() -> None:
    p = built()
    assert [s.tool for s in p.steps] == [
        "ap_preserve_header",
        "ap_cull_light",
        "manual",
    ]
    p.move(2, 0)
    assert p.steps[0].tool == "manual"
    p.remove(1)
    assert [s.tool for s in p.steps] == ["manual", "ap_cull_light"]


def test_add_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        Pipeline().add("ap_nope")
    with pytest.raises(ValueError):
        Pipeline().add(model.MANUAL, text=" ")


def test_cull_defaults_to_two_passes_and_validates() -> None:
    p = built()
    assert [(x.max, x.accept) for x in p.steps[1].passes] == [(99.0, 100), (2.0, 10)]
    for bad in (("xyz", 1, 1), ("rms", 0, 1), ("rms", 1, 101)):
        with pytest.raises(ValueError):
            Pass(*bad)  # type: ignore[arg-type]


def test_save_load_round_trip_keeps_only_used_env(tmp_path: Path) -> None:
    p = built()
    p.env["UNUSED"] = "x"
    p.steps[1].passes = [Pass("hfr", 4.5, 20)]
    path = tmp_path / "sub" / "p.json"
    p.save(path)
    q = Pipeline.load(path)
    assert q.steps == p.steps and "UNUSED" not in q.env
    assert q.env["RAW_LIGHT"] == "C:\raw"
    assert q.steps[1].passes == [Pass("hfr", 4.5, 20)]
    assert q.steps[2].text == "Blink the flats"


def test_load_reports_a_broken_file(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    path.write_text('{"env": {}, "steps": [{"tool": "ap_nope"}]}', encoding="utf-8")
    with pytest.raises(engine.PipelineError):
        Pipeline.load(path)


def test_cull_passes_become_one_command_each() -> None:
    p = built()
    p.steps[1].passes = [Pass("rms", 99, 100), Pass("hfr", 4, 10)]
    step = p.to_engine().steps[1]
    assert step.group and [c.args[2] for c in step.cmds] == ["--max-rms", "--max-hfr"]
    assert step.cmds[1].args[3:] == ("4", "--auto-accept-percent", "10")


def test_engine_runs_the_pipeline_with_stubs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AP_STUB_DELAY", "0")
    folder = stubs.install(t.key for t in model.TOOLS)
    try:
        events: list[engine.Event] = []
        p = built()
        eng = engine.Engine(p.to_engine(p.steps[:2]), events.append)
        eng.start()
        eng.join(30)
    finally:
        folder.cleanup()
    assert events[-1].kind == "done" and events[-1].ok
    assert any(e.kind == "bar" for e in events)


def test_missing_input_fails_before_running() -> None:
    p = Pipeline()
    p.add("ap_preserve_header")  # no RAW_LIGHT value
    with pytest.raises(engine.PipelineError, match="RAW_LIGHT"):
        engine.Engine(p.to_engine(), lambda e: None).start()


def test_load_accepts_a_bom(tmp_path: Path) -> None:
    path = tmp_path / "p.json"  # PowerShell's Set-Content -Encoding utf8 adds one
    path.write_text('{"env": {}, "steps": []}', encoding="utf-8-sig")
    assert Pipeline.load(path).steps == []
