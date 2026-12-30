"""Pipeline engine: JSON steps with %VAR% arguments, run top to bottom. No tkinter.

A step is a command, a group of commands (one UI row) or a manual step that waits
for the user. The first failure stops the run. Commands run through the app's
Runner (python -m <module>, no shell). Events go to `emit` on worker threads; the
UI moves them to its own thread (standards/python/tkinter/threading.md)."""

import json
import logging
import os
import re
import subprocess
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ap_app.poc import progress
from ap_app.runner import Runner
from ap_app.steps import Command

logger = logging.getLogger(__name__)

NL = chr(10)
VAR = re.compile(r"%([A-Za-z_][A-Za-z0-9_]*)%")
CASTS: dict[str, Callable[[str], Any]] = {"float": float, "int": int, "str": str}


class PipelineError(ValueError):
    """The pipeline file or a variable in it is wrong."""


# ---- variables -------------------------------------------------------------
def expand(text: str, env: Mapping[str, str]) -> str:
    """Replace %NAME% like cmd does (names are case-insensitive)."""
    lookup = {k.upper(): v for k, v in env.items()}

    def sub(m: re.Match[str]) -> str:
        try:
            return lookup[m[1].upper()]
        except KeyError:
            raise PipelineError(f"unknown variable %{m[1]}%") from None

    return VAR.sub(sub, text)


def resolve_env(block: Mapping[str, str]) -> dict[str, str]:
    """The env block with %VAR% expanded inside values; the OS env fills gaps."""
    raw = {k.upper(): v for k, v in block.items()}
    system = {k.upper(): v for k, v in os.environ.items()}
    done: dict[str, str] = {}

    def value(key: str, chain: tuple[str, ...]) -> str:
        if key in chain:
            raise PipelineError(f"variable %{key}% refers to itself")
        if key not in done:
            done[key] = VAR.sub(lambda m: ref(m[1].upper(), chain + (key,)), raw[key])
        return done[key]

    def ref(name: str, chain: tuple[str, ...]) -> str:
        if name in raw:
            return value(name, chain)
        if name in system:
            return system[name]
        raise PipelineError(f"unknown variable %{name}%")

    return {k: value(k.upper(), ()) for k in block}


# ---- pipeline file ----------------------------------------------------------
@dataclass(frozen=True)
class Cmd:
    name: str
    module: str
    args: tuple[str, ...]


@dataclass(frozen=True)
class Field:
    """One per-step option; its value is available to the args as %KEY%."""

    key: str
    label: str
    type: str
    default: Any

    def parse(self, text: str) -> Any:
        try:
            return CASTS[self.type](text.strip())
        except ValueError:
            raise PipelineError(
                f"{self.label}: '{text}' is not a {self.type}"
            ) from None


@dataclass(frozen=True)
class Step:
    kind: str  # "command" | "manual"
    name: str
    cmds: tuple[Cmd, ...] = ()
    text: str = ""  # manual: what to do
    progress_bars: int = 1
    group: bool = False
    config: tuple[Field, ...] = ()

    def defaults(self) -> dict[str, Any]:
        return {f.key: f.default for f in self.config}


@dataclass
class Pipeline:
    env: dict[str, str]
    steps: list[Step] = field(default_factory=list)

    def resolve(self, config: Mapping[int, Mapping[str, Any]]) -> list[list[Cmd]]:
        """Every command with its %VAR% filled in; raises PipelineError up front,
        so a typo never surfaces halfway through a run."""
        env = resolve_env(self.env)
        plan: list[list[Cmd]] = []
        for i, step in enumerate(self.steps):
            local = {
                **env,
                **{
                    k: str(v)
                    for k, v in {**step.defaults(), **config.get(i, {})}.items()
                },
            }
            plan.append(
                [
                    Cmd(c.name, c.module, tuple(expand(a, local) for a in c.args))
                    for c in step.cmds
                ]
            )
        return plan


def display(module: str, args: tuple[str, ...] | list[str]) -> str:
    """The command as the .bat showed it: module and quoted arguments."""
    return subprocess.list2cmdline([module, *args])


def _cmd(d: Mapping[str, Any]) -> Cmd:
    args = tuple(d.get("args", ()))
    return Cmd(d.get("name") or display(d["module"], args), d["module"], args)


def _step(d: Mapping[str, Any]) -> Step:
    kind = d.get("kind", "command")
    if kind == "manual":
        return Step("manual", d.get("name") or d["text"], text=d["text"])
    if kind != "command":
        raise PipelineError(f"unknown step kind '{kind}'")
    subs = tuple(_cmd(c) for c in d["group"]) if "group" in d else (_cmd(d),)
    fields = tuple(
        Field(k, v.get("label", k), v.get("type", "str"), v["default"])
        for k, v in d.get("config", {}).items()
    )
    return Step(
        "command",
        d.get("name") or subs[0].name,
        cmds=subs,
        progress_bars=int(d.get("progress_bars", 1)),
        group="group" in d,
        config=fields,
    )


def load(path: Path) -> Pipeline:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Pipeline(dict(data["env"]), [_step(s) for s in data["steps"]])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PipelineError(f"{path}: {exc}") from exc


# ---- running ---------------------------------------------------------------
@dataclass
class ErrorInfo:
    step: str
    command: str
    exit_code: int | None  # None: could not start
    output: str


@dataclass
class Event:
    """kind: step or sub (status), bar, output, error, done."""

    kind: str
    step: int = -1
    sub: int = -1
    status: str = ""
    text: str = ""
    bar: progress.Bar | None = None
    error: ErrorInfo | None = None
    ok: bool = False


class Engine:
    def __init__(self, pipeline: Pipeline, emit: Callable[[Event], None]) -> None:
        self.pipeline = pipeline
        self._emit = emit
        self._thread: threading.Thread | None = None
        self._runner: Runner | None = None
        self._stopped = threading.Event()
        self._confirmed = threading.Event()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        *,
        dryrun: bool = False,
        config: Mapping[int, Mapping[str, Any]] | None = None,
    ) -> None:
        """Raises PipelineError (nothing started) when a variable is unknown."""
        if self.running:
            raise RuntimeError("a run is already in progress")
        plan = self.pipeline.resolve(config or {})
        self._stopped.clear()
        self._thread = threading.Thread(
            target=self._run, args=(plan, dryrun), name="ap-poc-engine", daemon=True
        )
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def confirm(self) -> None:
        """The user ticked the manual step done."""
        self._confirmed.set()

    def stop(self) -> None:
        self._stopped.set()
        self._confirmed.set()
        if self._runner:
            self._runner.stop()

    # ---- worker thread ----
    def _run(self, plan: list[list[Cmd]], dryrun: bool) -> None:
        try:
            ok = self._steps(plan, dryrun)
        except Exception as exc:  # keep the UI from waiting forever
            logger.exception("engine failed")
            self._emit(Event("error", error=ErrorInfo("engine", "", None, str(exc))))
            ok = False
        self._emit(Event("done", ok=ok))

    def _steps(self, plan: list[list[Cmd]], dryrun: bool) -> bool:
        for i, step in enumerate(self.pipeline.steps):
            if self._stopped.is_set():
                return False
            if step.kind == "manual":
                self._confirmed.clear()
                self._emit(Event("step", i, status="waiting", text=step.text))
                self._confirmed.wait()
                self._emit(
                    Event(
                        "step", i, status="stopped" if self._stopped.is_set() else "ok"
                    )
                )
                continue
            self._emit(Event("step", i, status="running"))
            for j, cmd in enumerate(plan[i]):
                self._emit(Event("sub", i, j, "running"))
                code, line, output = self._command(i, j, cmd, dryrun)
                if self._stopped.is_set():
                    self._emit(Event("sub", i, j, "stopped"))
                    self._emit(Event("step", i, status="stopped"))
                    return False
                if code != 0:
                    self._emit(Event("sub", i, j, "error"))
                    self._emit(Event("step", i, status="error"))
                    info = ErrorInfo(step.name, line, code, output)
                    self._emit(Event("error", i, j, error=info))
                    return False
                self._emit(Event("sub", i, j, "ok"))
            self._emit(Event("step", i, status="ok"))
        return True

    def _command(
        self, i: int, j: int, cmd: Cmd, dryrun: bool
    ) -> tuple[int | None, str, str]:
        """Run one command: (exit code or None if not started, command line, output)."""
        command = Command(cmd.name, cmd.module, cmd.args)
        line = subprocess.list2cmdline(["python", "-m", cmd.module, *cmd.args])
        out: list[str] = []
        result: list[int | None] = [None]
        pending = [""]

        def one_line(text: str) -> None:
            """Bar updates feed the progress; the log keeps only a finished bar."""
            bar = progress.parse(text)
            if bar:
                self._emit(Event("bar", i, j, bar=bar))
            if text.strip() and (bar is None or bar.n >= bar.total):
                out.append(text + NL)
                self._emit(Event("output", i, j, text=text + NL))

        def on_runner(kind: str, value: Any) -> None:
            if kind == "output":
                *lines, pending[0] = (pending[0] + value).split(NL)
                for text in lines:
                    one_line(text)
            elif kind == "end":
                result[0] = value.exit_code

        runner = Runner(on_runner)
        self._runner = runner
        runner.start([command], dryrun=dryrun, stop_on_error=True)
        if self._stopped.is_set():
            runner.stop()
        runner.join()
        self._runner = None
        one_line(pending[0])
        return result[0], line, "".join(out)
