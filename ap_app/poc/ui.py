"""Shared window of both POCs: toolbar, step list slot, manual banner, error banner,
output pane. Subclasses fill the step list and react to step/sub/bar events.

Engine events come from worker threads; a queue polled by root.after feeds the widgets.
"""

import argparse
import queue
import tkinter as tk
from collections.abc import Sequence
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any

from ap_app import dpi
from ap_app.poc import engine, stubs

ICONS = {
    "pending": "○",
    "running": "▶",
    "ok": "✔",
    "error": "✖",
    "waiting": "⏸",
    "stopped": "■",
}
COLORS = {
    "pending": "#808080",
    "running": "#1060c0",
    "ok": "#1a8a1a",
    "error": "#c01010",
    "waiting": "#c06000",
    "stopped": "#808080",
}
LOG_LINES = 4000
POLL_MS = 30


class PipelineWindow:
    title = "ap-app POC"
    size = "1040x760"

    def __init__(self, root: tk.Misc, pipeline: engine.Pipeline, scale: float = 1.0):
        self.root = root
        self.scale = scale
        self.pipeline = pipeline
        self.engine = engine.Engine(pipeline, self._from_thread)
        self.config = {i: s.defaults() for i, s in enumerate(pipeline.steps)}
        self.events: queue.Queue[engine.Event] = queue.Queue()
        self.waiting = False
        self.failed = False
        self.dry = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Ready")
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.geometry(dpi.scale_geometry(self.size, scale))
            root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.set_state("idle")
        self._poll()

    # ---- layout ----
    def _build(self) -> None:
        root = self.root
        base = tkfont.nametofont("TkDefaultFont")
        self.mono = tkfont.Font(family="Consolas", size=base.cget("size"))
        bar = ttk.Frame(root, padding=6)
        bar.pack(fill="x")
        self.run_btn = ttk.Button(bar, text="Run", command=self.run)
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(bar, text="Stop", command=self.engine.stop)
        self.stop_btn.pack(side="left", padx=6)
        ttk.Checkbutton(bar, text="Dry run", variable=self.dry).pack(side="left")
        ttk.Label(bar, textvariable=self.status).pack(side="right")
        panes = ttk.PanedWindow(root, orient="vertical")
        panes.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        top = ttk.Frame(panes)
        panes.add(top, weight=3)
        self.build_steps(top)
        bottom = ttk.Frame(panes)
        panes.add(bottom, weight=2)
        bottom.columnconfigure(0, weight=1)
        bottom.rowconfigure(2, weight=1)
        self.manual = tk.Frame(bottom, bg="#fff3d6", padx=8, pady=6)
        self.manual_text = tk.Label(self.manual, bg="#fff3d6", font=("", 10, "bold"))
        self.manual_text.pack(side="left")
        self.done_btn = ttk.Button(self.manual, text="Done", command=self.confirm)
        self.done_btn.pack(side="right")
        self.error = tk.Label(
            bottom,
            bg="#fde4e4",
            fg="#9a0000",
            anchor="w",
            justify="left",
            padx=8,
            pady=6,
        )
        self.error.configure(wraplength=int(960 * self.scale))
        self.log = tk.Text(
            bottom, height=10, font=self.mono, state="disabled", wrap="none"
        )
        scroll = ttk.Scrollbar(bottom, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.grid(row=2, column=0, sticky="nsew")
        scroll.grid(row=2, column=1, sticky="ns")
        self.log.tag_configure("cmd", foreground="#1060c0")
        self.log.tag_configure("fail", foreground="#c01010")
        self._log("Demo: every tool is a stub, nothing real runs.\n", "cmd")
        root.bind("<Control-r>", lambda e: self.run())
        root.bind("<Control-period>", lambda e: self.engine.stop())
        root.bind("<Control-d>", lambda e: self.dry.set(not self.dry.get()))
        root.bind("<Return>", lambda e: self.confirm())

    def build_steps(self, parent: ttk.Frame) -> None:
        raise NotImplementedError

    # ---- actions ----
    def run(self) -> None:
        if self.engine.running:
            return
        self.failed = False
        self.error.grid_remove()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.reset()
        try:
            self.engine.start(dryrun=self.dry.get(), config=self.config)
        except engine.PipelineError as exc:
            self._show_error(f"Cannot start: {exc}")
            return
        self.run_btn.state(["disabled"])
        self.set_state("running")

    def confirm(self) -> None:
        if self.waiting:
            self.waiting = False
            self.manual.grid_remove()
            self.engine.confirm()

    def close(self) -> None:
        self.engine.stop()
        self.root.destroy()

    def set_state(self, text: str) -> None:
        self.status.set(text[:1].upper() + text[1:])
        self.stop_btn.state(
            ["!disabled"] if text.startswith("running") else ["disabled"]
        )
        if isinstance(self.root, (tk.Tk, tk.Toplevel)):
            self.root.title(f"{self.title} [{text}]")

    # ---- events ----
    def _from_thread(self, ev: engine.Event) -> None:
        self.events.put(ev)  # no Tk call off the main thread

    def _poll(self) -> None:
        """Main thread: hand the queued engine events to the widgets."""
        try:
            while True:
                self._handle(self.events.get_nowait())
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll)

    def _handle(self, ev: engine.Event) -> None:
        name = self.pipeline.steps[ev.step].name if ev.step >= 0 else ""
        if ev.kind == "output":
            self._log(ev.text)
        elif ev.kind == "step":
            self.on_step(ev)
            if ev.status == "waiting":
                self.waiting = True
                self.manual_text.configure(text=f"Manual step: {ev.text}")
                self.manual.grid(row=0, column=0, sticky="ew", columnspan=2)
                self.set_state(f"waiting: {name}")
            elif ev.status == "running":
                self.set_state(f"running: {name}")
        elif ev.kind == "sub":
            self.on_sub(ev)
        elif ev.kind == "bar":
            self.on_bar(ev)
        elif ev.kind == "error" and ev.error:
            e = ev.error
            code = (
                "could not start" if e.exit_code is None else f"exit code {e.exit_code}"
            )
            self._log(f"\nFAILED: {e.command}\n{code}\n", "fail")
            self.failed = True
            self._show_error(f"Stopped at '{e.step}'\n{e.command}\n{code}")
        elif ev.kind == "done":
            self.waiting = False
            self.manual.grid_remove()
            self.run_btn.state(["!disabled"])
            if ev.ok:
                self.set_state("finished")
            elif self.failed:
                self.set_state("error")
            else:
                self.set_state("stopped")

    def _show_error(self, text: str) -> None:
        self.error.configure(text=text)
        self.error.grid(row=1, column=0, sticky="ew", columnspan=2)
        self.root.update_idletasks()  # the banner shrank the log: keep its end in view
        self.log.see("end")

    def _log(self, text: str, tag: str = "") -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text, tag)
        extra = int(self.log.index("end-1c").split(".")[0]) - LOG_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.configure(state="disabled")
        self.log.see("end")

    # ---- hooks for the subclasses ----
    def reset(self) -> None:
        pass

    def on_step(self, ev: engine.Event) -> None:
        pass

    def on_sub(self, ev: engine.Event) -> None:
        pass

    def on_bar(self, ev: engine.Event) -> None:
        pass


class ConfigDialog:
    """Small modal form for one step's config schema. result is None until OK."""

    def __init__(self, parent: tk.Misc, step: engine.Step, values: dict[str, Any]):
        self.step = step
        self.result: dict[str, Any] | None = None
        self.top = tk.Toplevel(parent)
        self.top.title(f"Configure: {step.name}")
        self.top.transient(parent)  # type: ignore[call-overload]
        body = ttk.Frame(self.top, padding=12)
        body.pack(fill="both", expand=True)
        self.vars = {f.key: tk.StringVar(value=str(values[f.key])) for f in step.config}
        for row, f in enumerate(step.config):
            ttk.Label(body, text=f.label).grid(row=row, column=0, sticky="w", pady=3)
            entry = ttk.Entry(body, textvariable=self.vars[f.key], width=12)
            entry.grid(row=row, column=1, padx=(12, 0), pady=3)
            if row == 0:
                entry.focus_set()
        self.problem = ttk.Label(body, foreground="#c01010")
        self.problem.grid(row=len(step.config), column=0, columnspan=2, sticky="w")
        buttons = ttk.Frame(body)
        buttons.grid(
            row=len(step.config) + 1, column=0, columnspan=2, sticky="e", pady=(10, 0)
        )
        ttk.Button(buttons, text="Reset", command=self.reset).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.top.destroy).pack(
            side="left", padx=6
        )
        ttk.Button(buttons, text="OK", command=self.ok).pack(side="left")
        self.top.bind("<Return>", lambda e: self.ok())
        self.top.bind("<Escape>", lambda e: self.top.destroy())

    def reset(self) -> None:
        for f in self.step.config:
            self.vars[f.key].set(str(f.default))

    def ok(self) -> None:
        try:
            self.result = {
                f.key: f.parse(self.vars[f.key].get()) for f in self.step.config
            }
        except engine.PipelineError as exc:
            self.problem.configure(text=str(exc))
            return
        self.top.destroy()

    def show(self) -> dict[str, Any] | None:
        self.top.grab_set()
        self.top.wait_window()
        return self.result


def launch(
    window: type[PipelineWindow], default: Path, argv: Sequence[str] | None = None
) -> int:
    """Open the window on a pipeline file; every tool in it is replaced by a stub."""
    ap = argparse.ArgumentParser(description=window.title)
    ap.add_argument("--pipeline", type=Path, default=default, help="%(default)s")
    ap.add_argument("--scale", type=float, help="display scale factor")
    a = ap.parse_args(argv)
    dpi.set_process_dpi_aware()
    pipeline = engine.load(a.pipeline)
    folder = stubs.install({c.module for s in pipeline.steps for c in s.cmds})
    root = tk.Tk()
    scale = dpi.apply_dpi_scaling(root, override=a.scale)
    window(root, pipeline, scale)
    try:
        root.mainloop()
    finally:
        folder.cleanup()
    return 0
