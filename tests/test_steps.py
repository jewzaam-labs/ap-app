import os
import sys
from pathlib import Path

import pytest

from ap_app import steps
from ap_app.settings import RigSettings, Settings
from ap_app.steps import STEPS, Command, make_plan

J = os.path.join
C9E = "C9E@f10.0+ZWO ASI2600MM Pro"
C8H = "C8H@f1.9+AP26CC"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    s = Settings(
        raw_light=J("raw", "LIGHT"),
        raw_bias=J("raw", "BIAS"),
        raw_dark=J("raw", "DARK"),
        raw_flat=J("raw", "FLAT"),
        data_root="data",
        reject_dir=J("data", "_Rejects"),
        cal_library="lib",
        cal_output="calout",
        pixinsight="PI.exe",
    )
    s.rigs[C8H] = RigSettings(enabled=True)
    s.rigs[C9E] = RigSettings(
        enabled=True, max_rms=0.8, max_hfr=6.3, hfr_accept_percent=10
    )
    s.rigs["SQA55@f5.3+AP26CC"] = RigSettings(enabled=False)
    return s


def plan(step_id: str, s: Settings):
    return make_plan(next(x for x in STEPS if x.id == step_id), s)


def lines(p) -> list[tuple[str, tuple[str, ...]]]:
    return [(c.module, c.args) for c in p.commands]


def test_steps_are_sorted_like_the_scripts():
    ids = [s.id for s in STEPS]
    assert ids == ["2a", "2b", "2c", "2d", "2e", "2f", "2g"] == sorted(ids)
    assert [s.manual for s in STEPS] == [False, True, False, True, False, False, False]


def test_2a_mirrors_the_script(settings: Settings):
    blink = J("data", C9E, "10_Blink")
    got = lines(plan("2a", settings))
    assert got[0] == (
        "ap_preserve_header",
        (J("raw", "LIGHT"), "--include", "INSTRUME", "OFFSET", "READOUTM", "GAIN")
        + ("OBJECT",),
    )
    assert got[1] == (
        "ap_move_raw_light_to_blink",
        (J("raw", "LIGHT"), "data", "--unknown-target", "UNKNOWN"),
    )
    rej = J("data", "_Rejects")
    assert got[2][1] == (
        J("data", C8H, "10_Blink"),
        rej,
        "--max-rms",
        "2",
        "--auto-accept-percent",
        "100",
    )
    assert got[3][1][2:] == ("--max-hfr", "4", "--auto-accept-percent", "10")
    assert got[4][1] == (blink, rej, "--max-rms", "0.8", "--auto-accept-percent", "100")
    assert got[5][1] == (blink, rej, "--max-hfr", "6.3", "--auto-accept-percent", "10")
    assert len(got) == 6  # the disabled rig is not culled


def test_2a_skips_a_pass_without_threshold_and_discover_when_empty(settings):
    settings.rigs[C8H].max_rms = None
    got = lines(plan("2a", settings))
    assert [m for m, _ in got].count("ap_cull_light") == 3
    assert "ap_discover_targetname" not in [m for m, _ in got]


def test_2a_discover_runs_first_when_both_paths_set(settings: Settings, monkeypatch):
    monkeypatch.setenv("RAWX", "r")
    settings.discover_source = "%RAWX%/Raptor"
    settings.discover_reference = "%RAWX%/SQA55"
    first = plan("2a", settings).commands[0]
    assert first.module == "ap_discover_targetname"
    assert first.args == ("r/Raptor", "r/SQA55", "--max-separation", "0.5")


def test_2c_order_and_arguments(settings: Settings):
    p = plan("2c", settings)
    mods = [c.module for c in p.commands]
    assert mods == (
        ["ap_preserve_header"] * 3
        + ["ap_create_master"] * 2
        + ["ap_preserve_header"] * 2
        + ["ap_move_master_to_library"] * 2
        + ["ap_create_master", "ap_preserve_header", "ap_move_master_to_library"]
    )
    cmds = p.commands
    assert cmds[2].args[-1] == "FILTER" and "FILTER" not in cmds[0].args
    assert cmds[3].args == (
        J("raw", "BIAS"), J("calout", "bias"), "--pixinsight-binary", "PI.exe",
    )  # fmt: skip
    assert cmds[5].args == (
        J("calout", "bias", "master"),
        "--remove",
        "OBJECT",
        "RA",
        "OBJCTRA",
        "DEC",
        "OBJCTDEC",
    )
    assert cmds[7].args == (J("calout", "bias", "master"), "lib")
    assert cmds[9].args[2:] == (
        "--pixinsight-binary", "PI.exe",
        "--bias-master-dir", J("lib", "MASTER BIAS"),
        "--dark-master-dir", J("lib", "MASTER DARK"),
    )  # fmt: skip


def test_2e_per_rig_console_flat_state(settings: Settings):
    cmds = plan("2e", settings).commands
    assert [c.label for c in cmds] == [
        f"copy masters to {C8H}",
        f"copy masters to {C9E}",
    ]
    assert cmds[1].args == (
        "lib", J("data", C9E, "10_Blink"), "--flat-state",
        J("data", C9E, "flat-state.yaml"),
    )  # fmt: skip
    assert all(c.needs_console for c in cmds)


def test_2f_keeps_dot_keep_files_and_is_destructive(settings: Settings):
    p = plan("2f", settings)
    assert [c.args[0] for c in p.commands] == [
        J("raw", "BIAS"), J("raw", "DARK"), J("raw", "FLAT"), "calout",
    ]  # fmt: skip
    assert all(
        c.args[1:] == ("--recursive", "--exclude-regex", r"\.keep") for c in p.commands
    )
    assert next(s for s in STEPS if s.id == "2f").destructive


def test_2g_moves_blink_to_data_for_enabled_rigs(settings: Settings):
    assert lines(plan("2g", settings)) == [
        (
            "ap_move_light_to_data",
            (J("data", r, "10_Blink"), J("data", r, "20_Data")),
        )
        for r in (C8H, C9E)
    ]


def test_per_rig_step_without_enabled_rigs_cannot_run(settings: Settings):
    for rig in settings.rigs.values():
        rig.enabled = False
    p = plan("2g", settings)
    assert p.commands == [] and "no rig is enabled" in p.problems[0]


def test_unset_or_unknown_path_blocks_the_step(settings: Settings, monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    settings.cal_library = "%NOPE%/lib"
    settings.raw_flat = ""
    p = plan("2c", settings)
    assert p.commands == []
    assert "cal_library: unknown variable %NOPE%" in p.problems
    assert "raw_flat: not set" in p.problems


def test_empty_header_keys_block_the_step(settings: Settings):
    settings.keys_light = []
    assert "keys_light: no header keys set" in plan("2a", settings).problems


def test_manual_steps_have_no_commands(settings: Settings):
    assert plan("2b", settings) == steps.Plan()


@pytest.mark.parametrize("step", [s for s in STEPS if not s.manual], ids=lambda s: s.id)
def test_preview_is_dryrun_on_every_command_and_run_is_not(step, settings: Settings):
    settings.discover_source = settings.discover_reference = "x"
    for dry in (True, False):
        cmds = plan(step.id, settings).commands
        assert cmds
        for c in cmds:
            argv = c.argv(dryrun=dry)
            assert argv[:2] == [sys.executable, "-m"] and argv[2] == c.module
            assert (argv[-1] == "--dryrun") is dry
            assert argv.count("--dryrun") == (1 if dry else 0)


def test_argv_is_a_list_and_runner_never_uses_a_shell():
    source = (Path(steps.__file__).parent / "runner.py").read_text(encoding="utf-8")
    assert "shell=True" not in source and "shutil.which" not in source
    assert isinstance(Command("x", "m", ("a",)).argv(dryrun=False), list)


def test_pythonw_is_swapped_for_python(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sys, "executable", J("py", "pythonw.exe"))
    assert steps.python_executable() == J("py", "python.exe")


@pytest.mark.parametrize("which", ["discover_source", "discover_reference"])
def test_half_filled_discover_pair_blocks_the_step(settings: Settings, which: str):
    setattr(settings, which, "somewhere")
    p = plan("2a", settings)
    assert p.commands == [] and "set both source and reference" in p.problems[0]


def test_enabled_rig_with_a_bad_name_blocks_the_step(settings: Settings):
    settings.rigs["../evil"] = RigSettings(enabled=True)
    p = plan("2g", settings)
    assert (
        p.commands == [] and "rig '../evil': not a valid rig folder name" in p.problems
    )


def test_a_problem_is_reported_once_however_often_it_is_hit(settings: Settings):
    settings.keys_light = []
    settings.keys_flat = []
    ctx = steps.Context(settings)
    ctx.keys("keys_light")
    ctx.keys("keys_light")
    ctx.keys("keys_flat")
    assert ctx.problems == [
        "keys_light: no header keys set",
        "keys_flat: no header keys set",
    ]
    settings.rigs["bad/name"] = RigSettings(enabled=True)
    ctx.rigs()
    ctx.rigs()
    assert ctx.problems.count("rig 'bad/name': not a valid rig folder name") == 1
