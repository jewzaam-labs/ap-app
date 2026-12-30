"""POC engine: variables, stop on error, manual pause, group progress."""

import json
import threading
from pathlib import Path

import pytest

from ap_app.poc import engine, progress, stubs
from ap_app.poc.engine import Event, PipelineError

POC = Path(engine.__file__).parent


def make(
    tmp_path: Path, steps: list[dict], env: dict[str, str] | None = None
) -> engine.Pipeline:
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"env": env or {}, "steps": steps}), encoding="utf-8")
    return engine.load(path)


def cmd(module: str, *args: str, **extra: object) -> dict:
    return {"module": module, "args": list(args), **extra}


@pytest.fixture
def fast_stubs(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AP_STUB_DELAY", "0")
    folder = stubs.install(["ap_a", "ap_b", "ap_c", "ap_create_master"])
    yield
    folder.cleanup()


def run(pipe: engine.Pipeline, **kw) -> list[Event]:
    events: list[Event] = []
    eng = engine.Engine(pipe, events.append)
    eng.start(**kw)
    eng.join(30)
    return events


def statuses(events: list[Event], kind: str = "step") -> list[tuple[int, str]]:
    return [(e.step, e.status) for e in events if e.kind == kind]


def test_expand_is_case_insensitive_and_nested() -> None:
    env = engine.resolve_env({"Root": "C:\\r", "OUT": "%ROOT%\\out"})
    assert env["OUT"] == "C:\\r\\out"
    assert engine.expand("%root%\\x %out%", env) == "C:\\r\\x C:\\r\\out"


def test_unknown_and_circular_variables_raise() -> None:
    with pytest.raises(PipelineError, match="NOPE"):
        engine.expand("%NOPE%", {})
    with pytest.raises(PipelineError, match="itself"):
        engine.resolve_env({"A": "%B%", "B": "%A%"})


def test_resolve_applies_env_and_step_config(tmp_path: Path) -> None:
    pipe = make(
        tmp_path,
        [
            {
                "module": "ap_a",
                "args": ["%ROOT%\\x", "--rms", "%rms%"],
                "config": {"rms": {"type": "float", "default": 2.0}},
            }
        ],
        {"ROOT": "C:\\r"},
    )
    assert pipe.resolve({})[0][0].args == ("C:\\r\\x", "--rms", "2.0")
    assert pipe.resolve({0: {"rms": 0.8}})[0][0].args[2] == "0.8"


def test_unknown_variable_fails_before_anything_runs(tmp_path: Path) -> None:
    pipe = make(tmp_path, [cmd("ap_a", "%MISSING%")])
    eng = engine.Engine(pipe, lambda e: None)
    with pytest.raises(PipelineError):
        eng.start()
    assert not eng.running


def test_field_parse_rejects_bad_number() -> None:
    field = engine.Field("x", "Max RMS", "float", 1.0)
    assert field.parse(" 2.5 ") == 2.5
    with pytest.raises(PipelineError):
        field.parse("abc")


def test_runs_all_steps_in_order(tmp_path: Path, fast_stubs: None) -> None:
    pipe = make(tmp_path, [cmd("ap_a", "x"), cmd("ap_b", "y")])
    events = run(pipe)
    assert statuses(events) == [(0, "running"), (0, "ok"), (1, "running"), (1, "ok")]
    assert events[-1].kind == "done" and events[-1].ok
    assert any("ap_a x" in e.text for e in events if e.kind == "output")


def test_stops_on_first_error_with_command_and_output(
    tmp_path: Path, fast_stubs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AP_STUB_FAIL", "ap_b")
    pipe = make(tmp_path, [cmd("ap_a"), cmd("ap_b", "bad"), cmd("ap_c")])
    events = run(pipe)
    assert (2, "running") not in statuses(events)
    assert statuses(events)[-1] == (1, "error")
    err = next(e.error for e in events if e.kind == "error")
    assert err and err.exit_code == 2 and err.step == "ap_b bad"
    assert "-m ap_b bad" in err.command
    assert "cannot read file" in err.output
    assert not events[-1].ok


def test_unstartable_command_reports_no_exit_code(
    tmp_path: Path, fast_stubs: None
) -> None:
    pipe = make(tmp_path, [cmd("ap_does_not_exist")])
    events = run(pipe)
    err = next(e.error for e in events if e.kind == "error")
    assert err and err.exit_code != 0


def test_manual_step_waits_until_confirmed(tmp_path: Path, fast_stubs: None) -> None:
    pipe = make(
        tmp_path, [cmd("ap_a"), {"kind": "manual", "text": "blink"}, cmd("ap_b")]
    )
    events: list[Event] = []
    waiting = threading.Event()

    def emit(ev: Event) -> None:
        events.append(ev)
        if ev.status == "waiting":
            waiting.set()

    eng = engine.Engine(pipe, emit)
    eng.start()
    assert waiting.wait(30)
    eng.join(0.5)
    assert eng.running  # parked on the manual step
    assert (2, "running") not in statuses(events)
    eng.confirm()
    eng.join(30)
    assert statuses(events)[-2:] == [(2, "running"), (2, "ok")]
    assert (1, "ok") in statuses(events)


def test_stop_releases_a_manual_step(tmp_path: Path, fast_stubs: None) -> None:
    pipe = make(tmp_path, [{"kind": "manual", "text": "blink"}, cmd("ap_a")])
    waiting = threading.Event()
    events: list[Event] = []
    eng = engine.Engine(
        pipe, lambda e: (events.append(e), e.status == "waiting" and waiting.set())
    )
    eng.start()
    assert waiting.wait(30)
    eng.stop()
    eng.join(30)
    assert (1, "running") not in statuses(events)
    assert events[-1].kind == "done" and not events[-1].ok


def test_group_runs_sub_commands_and_reports_each(
    tmp_path: Path, fast_stubs: None
) -> None:
    pipe = make(
        tmp_path, [{"name": "G", "group": [cmd("ap_a", "1"), cmd("ap_b", "2")]}]
    )
    events = run(pipe)
    assert statuses(events, "sub") == [
        (0, "running"),
        (0, "ok"),
        (0, "running"),
        (0, "ok"),
    ]
    assert [e.sub for e in events if e.kind == "sub"] == [0, 0, 1, 1]
    bars = [e.bar for e in events if e.kind == "bar" and e.bar]
    assert bars and bars[-1].n == bars[-1].total


def test_failing_second_sub_command_stops_the_group(
    tmp_path: Path, fast_stubs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AP_STUB_FAIL", "ap_b:--max-hfr")
    group = [cmd("ap_b", "--max-rms"), cmd("ap_b", "--max-hfr"), cmd("ap_c")]
    events = run(make(tmp_path, [{"name": "G", "group": group}, cmd("ap_a")]))
    assert statuses(events, "sub") == [
        (0, "running"),
        (0, "ok"),
        (0, "running"),
        (0, "error"),
    ]
    assert next(e.error for e in events if e.kind == "error").exit_code == 2


def test_dry_run_adds_the_flag(tmp_path: Path, fast_stubs: None) -> None:
    events = run(make(tmp_path, [cmd("ap_a")]), dryrun=True)
    assert any("--dryrun" in e.text for e in events if e.kind == "output")


# ---- progress ----
def test_parse_tqdm_line() -> None:
    bar = progress.parse("Culling:  45%|####5     | 9/20 [00:03<00:04,  2.9it/s]")
    assert bar and (bar.desc, bar.n, bar.total, bar.eta) == ("Culling", 9, 20, "00:04")
    assert progress.parse("plain output") is None
    assert progress.parse("x: 0%|          | 0/0 [00:00<?, ?it/s]") is None


def bar(desc: str, n: int, total: int = 10, timing: str = "") -> progress.Bar:
    return progress.Bar(desc, n, total, timing)


def test_group_progress_aggregates_sub_steps() -> None:
    p = progress.StepProgress(2)
    assert p.label == "0/2" and p.fraction == 0
    p.sub_started()
    p.feed(bar("a", 5))
    assert p.label == "1/2" and p.fraction == pytest.approx(0.25)
    p.sub_finished()
    p.sub_started()
    assert p.label == "2/2" and p.fraction == pytest.approx(0.5)
    p.feed(bar("a", 10))
    p.sub_finished()
    assert p.label == "2/2" and p.fraction == 1.0


def test_progress_spreads_over_expected_bars_and_takes_eta_from_the_last() -> None:
    p = progress.StepProgress(1, bars_expected=2)
    p.sub_started()
    p.feed(bar("first", 10, timing="00:09<00:00, 1it/s"))
    assert p.bar_fraction == pytest.approx(0.5)
    assert p.eta == "00:00"  # last expected bar not seen yet: newest bar
    p.feed(bar("second", 5, timing="00:05<00:30, 1it/s"))
    assert p.bar_fraction == pytest.approx(0.75)
    assert p.eta == "00:30"


# ---- the shipped pipelines ----
def test_mono_pipeline_covers_the_scripts_in_order() -> None:
    pipe = engine.load(POC / "mono" / "pipeline.json")
    modules = [s.cmds[0].module if s.cmds else "MANUAL" for s in pipe.steps]
    assert modules.count("MANUAL") == 2 and modules.index("MANUAL") == 6
    assert modules[:2] == ["ap_preserve_header", "ap_move_raw_light_to_blink"]
    assert modules.count("ap_cull_light") == 4  # two rigs, two passes
    assert modules[-2:] == ["ap_move_light_to_data"] * 2
    assert not any("database" in m or "summary" in m or "report" in m for m in modules)
    assert all(not s.group for s in pipe.steps)
    pipe.resolve({})  # every %VAR% is defined


def test_grouped_pipeline_models_cull_as_two_passes_with_config() -> None:
    pipe = engine.load(POC / "grouped" / "pipeline.json")
    culls = [s for s in pipe.steps if s.name.startswith("Cull ")]
    assert len(culls) == 2
    for step in culls:
        assert step.group and len(step.cmds) == 2
        assert {f.key for f in step.config} == {
            "max_rms",
            "rms_accept_percent",
            "max_hfr",
            "hfr_accept_percent",
        }
    plan = pipe.resolve({pipe.steps.index(culls[0]): {"max_rms": 1.5}})
    first = plan[pipe.steps.index(culls[0])]
    assert first[0].args[-4:] == ("--max-rms", "1.5", "--auto-accept-percent", "100")
    assert first[1].args[-4:] == ("--max-hfr", "4.0", "--auto-accept-percent", "10")


def test_bad_pipeline_file_raises(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PipelineError):
        engine.load(tmp_path / "bad.json")
