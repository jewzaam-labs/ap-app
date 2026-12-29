"""AppController: owns the hidden Tk root, the settings, the runner and the views."""

import copy
import logging
import queue
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any

from ap_app import __version__, dpi, paths
from ap_app.main_window import MainWindow
from ap_app.runner import CommandResult, Runner, RunResult
from ap_app.settings import RigSettings, Settings, save_settings
from ap_app.steps import STEPS, Plan, Step, make_plan
from ap_app.sync_window import SyncWindow

logger = logging.getLogger(__name__)
DRAIN_MS = 50  # only ticks while a step runs
TAIL_CHARS = 50_000  # per command, kept for the log of a failure
TAIL_LINES = 200
NOT_SAVED = "Not saved to disk (see the log)."


class AppController:
    def __init__(
        self,
        settings: Settings,
        warnings: list[str],
        *,
        settings_path: Path | None = None,
        dpi_scale: float | None = None,
        root: tk.Tk | None = None,
        _utest: bool = False,
    ) -> None:
        self.settings = settings
        self._settings_path = settings_path
        self._utest = _utest
        self.root = root or tk.Tk()  # tests share one root
        # tkinter types this as a plain function, not a method
        self.root.report_callback_exception = self._report_exception  # type: ignore
        self.dpi_scale = dpi.apply_dpi_scaling(self.root, override=dpi_scale)
        self.root.withdraw()  # only the Toplevel windows are shown
        self.status: dict[str, str] = {}  # step id -> last result text
        self.found, self.scan_error = paths.read_rigs(self._data_root())
        self._loading = False
        self._dirty = False
        self._run_step: Step | None = None
        self._run_dry = False
        self._tail = ""  # output of the current command
        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.runner = Runner(self._emit)
        self.main = MainWindow(
            self.root,
            self,
            dpi_scale=self.dpi_scale,
            geometry=settings.geometry,
            version=__version__,
        )
        if _utest:
            self.main.top.withdraw()  # tests never show a window
        self._load_views()
        self.main.checklist.select(STEPS[0].id)
        if warnings and not _utest:
            messagebox.showwarning("Settings", "\n".join(warnings))

    # ---- lifecycle -----------------------------------------------------------
    def run(self) -> None:
        self.main.top.deiconify()
        self.main.checklist.focus_list()
        self.root.mainloop()

    def quit(self) -> None:
        if self.running and not messagebox.askyesno(
            "Quit", "A step is running. Stop it and quit?"
        ):
            return
        if self._dirty:
            answer = messagebox.askyesnocancel(
                "Unsaved changes", "Save the changes before quitting?"
            )
            if answer is None or (answer and not self.save()):
                return
        self.runner.stop()  # no join: the worker may be waiting for this thread
        geometry = self.main.geometry()
        if geometry != self.settings.geometry:
            self.settings.geometry = geometry
            self._write(report=False)
        self.root.quit()
        self.root.destroy()

    def _report_exception(self, exc: Any, val: Any, tb: Any) -> None:
        logger.error("unhandled error in a callback", exc_info=(exc, val, tb))
        if not self._utest:
            messagebox.showerror("Unexpected error", f"{exc.__name__}: {val}")

    # ---- settings -------------------------------------------------------------
    def _data_root(self) -> str:
        resolved, _ = paths.resolve_paths(self.settings.raw_paths())
        return resolved["data_root"]

    def _load_views(self) -> None:
        self._loading = True
        try:
            self.main.config_view.load(self.settings)
            self.main.rigs.load(self.settings, self.found, self.scan_error)
        finally:
            self._loading = False
        self._set_dirty(False)
        self.main.checklist.refresh()

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.main.set_dirty(dirty)

    def on_edit(self) -> None:
        if not self._loading:
            self._set_dirty(True)

    def _write(self, *, report: bool = True) -> bool:
        try:
            save_settings(self.settings, self._settings_path)
        except OSError as exc:
            logger.error("cannot save settings: %s", exc)
            if report:
                messagebox.showerror(
                    "Cannot save",
                    f"{exc}\n\nThe changes stay in use until you close the app.",
                )
            return False
        return True

    def save(self) -> bool:
        """Validate both tabs, keep the result, write the file."""
        new = copy.deepcopy(self.settings)
        try:
            self.main.config_view.apply(new)
            self.main.rigs.apply(new)
        except ValueError as exc:
            messagebox.showerror("Cannot save", str(exc))
            return False
        self.settings = new
        self.found, self.scan_error = paths.read_rigs(self._data_root())
        ok = self._write()
        self._load_views()
        if not ok:
            self._set_dirty(True)  # the edits are in use but not on disk
        self.main.set_status("Saved." if ok else NOT_SAVED)
        return ok

    def revert(self) -> None:
        self._load_views()
        self.main.set_status("Reverted to the saved settings.")

    # ---- checklist -----------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.runner.running

    def plan(self, step: Step) -> Plan:
        return make_plan(step, self.settings)

    def toggle_done(self, step_id: str) -> None:
        done = self.settings.done
        if step_id in done:
            done.remove(step_id)
        else:
            done.append(step_id)
        ok = self._write(report=False)
        self.main.checklist.refresh()
        if not ok:
            self.main.set_status(NOT_SAVED)

    def reset_checklist(self) -> None:
        if self.running:
            return
        if messagebox.askyesno("Reset checklist", "Clear all ticks and results?"):
            self.settings.done = []
            self.status.clear()
            ok = self._write(report=False)
            self.main.checklist.refresh()
            if not ok:
                self.main.set_status(NOT_SAVED)

    def start(self, step: Step, *, dryrun: bool) -> bool:
        """Run or preview a tool step; False when nothing was started."""
        if self.running or step.manual:
            return False
        plan = self.plan(step)
        view = self.main.checklist
        if plan.problems or not plan.commands:
            text = "Cannot run: " + "; ".join(plan.problems or ["nothing to do"])
            view.clear_output()
            view.write(text + "\n", tag="bad")
            self.main.set_status(text)
            return False
        if step.destructive and not dryrun:
            if not messagebox.askyesno(
                f"Run {step.id}?", f"{step.title}\n\nThis deletes files. Continue?"
            ):
                return False
        self._run_step, self._run_dry = step, dryrun
        logger.info(
            "step %s (%s) %s: %d command(s)",
            step.id,
            step.title,
            "preview" if dryrun else "run",
            len(plan.commands),
        )
        self.status[step.id] = "previewing..." if dryrun else "running..."
        view.clear_output()
        view.refresh()
        view.set_buttons(running=True)
        self.main.set_status(
            f"{'Preview' if dryrun else 'Run'} {step.id}: {step.title}"
        )
        self.runner.start(plan.commands, dryrun=dryrun, stop_on_error=not dryrun)
        self.root.after(DRAIN_MS, self._drain)
        return True

    def stop(self) -> None:
        if self.running:
            self.runner.stop()
            self.main.set_status("Stopping...")

    def send(self, text: str) -> bool:
        return self.runner.send(text)

    def _emit(self, kind: str, value: Any) -> None:
        """Runner thread: queue the event. Only the main thread touches Tk."""
        self._events.put((kind, value))

    def _drain(self) -> None:
        """Main thread: hand the queued runner events to the views until 'done'."""
        finished = False
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            self._handle(kind, value)
            finished = finished or kind == "done"
        if not finished:
            self.root.after(DRAIN_MS, self._drain)

    def _handle(self, kind: str, value: Any) -> None:
        view = self.main.checklist
        if kind == "start":
            logger.info("step %s: command: %s", self._step_id(), value)
            self._tail = ""
            view.write(f"\n=== {value} ===\n", tag="cmd")
        elif kind == "output":
            self._tail = (self._tail + value)[-TAIL_CHARS:]
            view.write(value, tag="cmd" if value.startswith("$ ") else None)
        elif kind == "end":
            result: CommandResult = value
            if result.stopped:
                outcome = "stopped"
            elif result.exit_code is None:
                outcome = "could not start"
            else:
                outcome = f"exit code {result.exit_code}"
            logger.info("step %s: %s %s", self._step_id(), result.label, outcome)
            if result.exit_code != 0 and not result.stopped:
                # the pane is cleared by the next run; the log keeps what the tool said
                logger.warning(
                    "step %s: failed: %s (%s); last output:\n%s",
                    self._step_id(),
                    result.label,
                    outcome,
                    "\n".join(self._tail.splitlines()[-TAIL_LINES:]),
                )
            if result.exit_code not in (0, None):
                view.write(f"exit code {result.exit_code}\n", tag="bad")
        elif kind == "done":
            self._finish(value)

    def _step_id(self) -> str:
        return self._run_step.id if self._run_step else "?"

    def _finish(self, result: RunResult) -> None:
        step = self._run_step
        if step is None:
            return
        prefix = "preview " if self._run_dry else ""
        self.status[step.id] = prefix + result.summary()
        logger.info("step %s finished: %s", step.id, self.status[step.id])
        saved = True
        if not self._run_dry and result.ok and step.id not in self.settings.done:
            self.settings.done.append(step.id)
            saved = self._write(report=False)
        view = self.main.checklist
        view.write(
            f"\n{step.id} {self.status[step.id]}\n", tag="cmd" if result.ok else "bad"
        )
        view.refresh()
        view.set_buttons(running=False)
        note = "" if saved else f" - {NOT_SAVED}"
        self.main.set_status(f"{step.id}: {self.status[step.id]}{note}")

    # ---- rigs ----------------------------------------------------------------
    def sync(self) -> None:
        """Re-scan DATA_ROOT and offer the differences."""
        if self._dirty and not self.save():
            return
        root = self._data_root()
        self.found, self.scan_error = paths.read_rigs(root)
        if self.scan_error:
            messagebox.showerror(
                "Sync rigs", f"Cannot read DATA_ROOT {root}:\n{self.scan_error}"
            )
            self._load_views()
            return
        plan = paths.sync_plan(self.found, list(self.settings.rigs))
        if not plan:
            messagebox.showinfo(
                "Sync rigs", f"{len(self.found)} rig folder(s) in {root}: no changes."
            )
            self._load_views()
            return
        self.sync_window = SyncWindow(
            self.main.top,
            plan,
            self.apply_sync,
            data_root=root,
            dpi_scale=self.dpi_scale,
            _utest=self._utest,
        )
        if self._utest:
            self.sync_window.top.withdraw()

    def apply_sync(self, add: set[str], forget: set[str]) -> None:
        for name in sorted(add):
            self.settings.rigs[name] = RigSettings(enabled=True)
        for name in forget:
            self.settings.rigs.pop(name, None)
        ok = self._write()
        self._load_views()
        if not ok:
            self._set_dirty(True)
        self.main.set_status(f"Sync: added {len(add)} rig(s), forgot {len(forget)}.")
