"""Run the tool commands of one step as subprocesses on a background thread.

No tkinter here. The thread reports through `emit`; the caller (the controller)
moves each event to the UI thread with root.after(0, ...). See
standards/python/tkinter/threading.md."""

import codecs
import logging
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import IO, Any

from ap_app.steps import Command

logger = logging.getLogger(__name__)

CHUNK = 4096
WINDOWS = sys.platform == "win32"


@dataclass
class CommandResult:
    label: str
    exit_code: int | None  # None: could not start, or stopped before it ended
    stopped: bool = False  # exit_code None and this False: could not start


@dataclass
class RunResult:
    results: list[CommandResult] = field(default_factory=list)
    stopped: bool = False

    @property
    def ok(self) -> bool:
        return not self.stopped and all(r.exit_code == 0 for r in self.results)

    def summary(self) -> str:
        if self.stopped:
            return "stopped"
        bad = [r for r in self.results if r.exit_code != 0]
        if bad:
            code = bad[0].exit_code
            why = "could not start" if code is None else f"exit {code}"
            return f"failed: {bad[0].label} ({why})"
        return f"ok ({len(self.results)} command(s), exit 0)"


def kill_tree(proc: "subprocess.Popen[bytes]") -> str | None:
    """Kill the process and everything it started (PixInsight, workers).
    Returns a warning when the tree may still run, else None."""
    try:
        if sys.platform == "win32":
            done = subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if done.returncode != 0:
                detail = done.stderr.decode("utf-8", "replace").strip()
                return f"taskkill exit {done.returncode}: {detail}"
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("kill_tree pid %s failed: %s", proc.pid, exc, exc_info=True)
        proc.kill()
        return (
            f"could not kill the whole process tree ({exc}), "
            "killed the main process only"
        )
    return None


def _clean(text: str) -> str:
    """Progress bars end lines with a lone \r: show each update on its own line."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


class Runner:
    def __init__(self, emit: Callable[[str, Any], None]) -> None:
        """emit(kind, value): 'start' label, 'output' text, 'end' CommandResult,
        'done' RunResult. Called on the worker thread."""
        self._emit = emit
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(
        self, commands: list[Command], *, dryrun: bool, stop_on_error: bool
    ) -> None:
        """Run the commands in order. A Run stops at the first failure (later
        commands need what the earlier ones made); a Preview goes on to the end
        so the user sees every command."""
        if self.running:
            raise RuntimeError("a run is already in progress")
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            args=(commands, dryrun, stop_on_error),
            name="ap-runner",
            daemon=True,
        )
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def stop(self) -> None:
        """Stop the current command (whole process tree) and skip the rest."""
        self._stop.set()
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            self._kill(proc)

    def _kill(self, proc: "subprocess.Popen[bytes]") -> None:
        warning = kill_tree(proc)
        if warning:
            logger.warning("kill_tree pid %s: %s", proc.pid, warning)
            self._emit("output", f"warning: the tool may still run ({warning})\n")

    def send(self, text: str) -> bool:
        """Answer a prompt of the running tool; False when nothing can take it."""
        with self._lock:
            proc = self._proc
        if proc is None or proc.stdin is None or proc.poll() is not None:
            return False
        try:
            proc.stdin.write((text + "\n").encode("utf-8"))
            proc.stdin.flush()
        except OSError:
            return False
        return True

    # ---- worker thread ---------------------------------------------------
    def _run(self, commands: list[Command], dryrun: bool, stop_on_error: bool) -> None:
        result = RunResult()
        for command in commands:
            if self._stop.is_set():
                break
            self._emit("start", command.label)
            code = self._run_one(command, dryrun)
            stopped = self._stop.is_set()
            item = CommandResult(command.label, None if stopped else code, stopped)
            result.results.append(item)
            self._emit("end", item)
            if stop_on_error and code != 0:
                break
        result.stopped = self._stop.is_set()
        self._emit("done", result)

    def _run_one(self, command: Command, dryrun: bool) -> int | None:
        argv = command.argv(dryrun=dryrun)
        self._emit("output", "$ " + subprocess.list2cmdline(argv) + "\n")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        console = command.needs_console and WINDOWS
        kwargs: dict[str, Any] = {"env": env}
        if console:
            kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
            self._emit("output", "(runs in its own console window)\n")
        else:
            kwargs.update(
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            if WINDOWS:
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            else:
                kwargs["start_new_session"] = True  # own group, for kill_tree
        try:
            proc = subprocess.Popen(argv, **kwargs)  # no shell: argv is a list
        except OSError as exc:
            logger.error("cannot start %s: %s", argv, exc)
            self._emit("output", f"cannot start: {exc}\n")
            return None
        with self._lock:
            self._proc = proc
        if self._stop.is_set():  # Stop pressed while starting
            self._kill(proc)
        try:
            if proc.stdout is not None:
                self._pump(proc.stdout)
            return proc.wait()
        finally:
            with self._lock:
                self._proc = None

    def _pump(self, stream: IO[bytes]) -> None:
        """Forward output as it arrives. Chunks, not lines: a prompt has no newline."""
        reader = getattr(stream, "read1", stream.read)
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            data = reader(CHUNK)
            if not data:
                break
            text = _clean(decoder.decode(data))
            if text:
                logger.debug("tool output: %r", text)
                self._emit("output", text)
