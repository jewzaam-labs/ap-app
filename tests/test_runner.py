import sys
import textwrap
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from ap_app.runner import Runner, RunResult, kill_tree
from ap_app.steps import Command


class Collector:
    """Records runner events; wakes waiters when new output arrives."""

    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []
        self.changed = threading.Condition()

    def __call__(self, kind: str, value: Any) -> None:
        with self.changed:
            self.events.append((kind, value))
            self.changed.notify_all()

    def text(self) -> str:
        return "".join(v for k, v in self.events if k == "output")

    def wait_for(self, needle: str, timeout: float = 30) -> None:
        with self.changed:
            assert self.changed.wait_for(lambda: needle in self.text(), timeout)

    def done(self) -> RunResult:
        return next(v for k, v in self.events if k == "done")


@pytest.fixture
def mods(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    (tmp_path / "t_exit.py").write_text(
        "import sys; print('exit', sys.argv[1], flush=True); sys.exit(int(sys.argv[1]))"
    )
    (tmp_path / "t_prompt.py").write_text(textwrap.dedent("""\
            answer = input("Reject 3/10 from 'x'? (y/N) ")
            print("answered", answer)
            """))
    tree = [
        "import subprocess, sys, time",
        "beat = sys.argv[1]",
        "lines = ['import time', 'while True:',",
        "         ' open(%r, \"w\").write(str(time.time()))' % beat,",
        "         ' time.sleep(0.05)']",
        "subprocess.Popen([sys.executable, '-c', chr(10).join(lines)])",
        "print('started', flush=True)",
        "time.sleep(60)",
    ]
    (tmp_path / "t_tree.py").write_text("\n".join(tree), encoding="utf-8")
    return tmp_path


def run(commands: list[Command], *, dryrun: bool, stop_on_error: bool) -> Collector:
    got = Collector()
    runner = Runner(got)
    runner.start(commands, dryrun=dryrun, stop_on_error=stop_on_error)
    runner.join(60)
    return got


def test_output_and_exit_codes(mods: Path):
    got = run([Command("one", "t_exit", ("0",))], dryrun=False, stop_on_error=True)
    assert "exit 0" in got.text() and got.text().startswith("$ ")
    result = got.done()
    assert result.ok and result.summary().startswith("ok")


def test_run_stops_at_first_failure_preview_goes_on(mods: Path):
    cmds = [Command("a", "t_exit", ("3",)), Command("b", "t_exit", ("0",))]
    run_got = run(cmds, dryrun=False, stop_on_error=True)
    assert [r.label for r in run_got.done().results] == ["a"]
    assert run_got.done().summary() == "failed: a (exit 3)"
    preview = run(cmds, dryrun=True, stop_on_error=False)
    assert [r.label for r in preview.done().results] == ["a", "b"]
    assert "--dryrun" in preview.text()


def test_unstartable_command_is_reported(mods: Path, monkeypatch):
    import ap_app.runner as r

    def boom(*a: Any, **k: Any) -> None:
        raise OSError("no exe")

    monkeypatch.setattr(r.subprocess, "Popen", boom)
    got = run([Command("a", "t_exit", ("0",))], dryrun=False, stop_on_error=True)
    assert "cannot start: no exe" in got.text() and not got.done().ok


def test_prompt_is_shown_before_it_is_answered(mods: Path):
    got = Collector()
    runner = Runner(got)
    runner.start([Command("p", "t_prompt", ())], dryrun=False, stop_on_error=True)
    got.wait_for("(y/N)")  # the prompt has no newline and still arrives
    assert "answered" not in got.text()
    assert runner.send("y")
    runner.join(30)
    assert "answered y" in got.text() and got.done().ok


def test_send_without_a_running_tool_is_refused():
    assert Runner(Collector()).send("y") is False


def test_stop_kills_the_whole_process_tree_and_skips_the_rest(mods: Path):
    beat = mods / "beat.txt"
    got = Collector()
    runner = Runner(got)
    cmds = [Command("t", "t_tree", (str(beat),)), Command("later", "t_exit", ("0",))]
    runner.start(cmds, dryrun=False, stop_on_error=True)
    got.wait_for("started")
    deadline = time.time() + 20
    while not beat.exists() and time.time() < deadline:
        time.sleep(0.05)  # grandchild must be running before we stop
    runner.stop()
    runner.join(30)
    result = got.done()
    assert result.stopped and result.summary() == "stopped"
    assert [r.label for r in result.results] == ["t"]  # "later" never ran
    time.sleep(0.5)  # the grandchild wrote a heartbeat until it was killed
    first = beat.read_text()
    time.sleep(0.5)
    assert beat.read_text() == first


def test_second_start_while_running_is_refused(mods: Path):
    got = Collector()
    runner = Runner(got)
    runner.start([Command("t", "t_prompt", ())], dryrun=False, stop_on_error=True)
    got.wait_for("(y/N)")
    with pytest.raises(RuntimeError):
        runner.start([], dryrun=False, stop_on_error=True)
    runner.stop()
    runner.join(30)


def test_kill_tree_survives_an_already_dead_process():
    import subprocess

    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    kill_tree(proc)  # must not raise


def test_env_marks_output_unbuffered(mods: Path):
    (mods / "t_env.py").write_text(
        "import os; e = os.environ; print(e['PYTHONUNBUFFERED'], e['PYTHONIOENCODING'])"
    )
    got = run([Command("e", "t_env", ())], dryrun=False, stop_on_error=True)
    assert "1 utf-8" in got.text()


def test_summary_tells_could_not_start_from_exit_codes():
    from ap_app.runner import CommandResult, RunResult

    result = RunResult([CommandResult("x", None)])
    assert result.summary() == "failed: x (could not start)"
    assert RunResult([CommandResult("x", 2)]).summary() == "failed: x (exit 2)"
