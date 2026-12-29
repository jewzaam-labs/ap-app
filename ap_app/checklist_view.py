"""The Checklist tab: steps, what a step will run, live output, prompt answers."""

import logging
import subprocess
import tkinter as tk
from functools import partial
from tkinter import ttk
from typing import TYPE_CHECKING

from ap_app import dpi
from ap_app.steps import STEPS, Plan, Step
from ap_app.widgets import (
    CHECKED,
    GREEN,
    GREY,
    ODD_BG,
    RED,
    UNCHECKED,
    append_text,
    scrolled_text,
    set_text,
)

if TYPE_CHECKING:
    from ap_app.controller import AppController

logger = logging.getLogger(__name__)

COLUMNS = (
    ("done", "Done", 60),
    ("id", "Step", 55),
    ("title", "Title", 420),
    ("status", "Last result", 420),
)
HELP = (
    "Up/Down pick a step. Space ticks it. Ctrl+P preview, Ctrl+R run, "
    "Ctrl+. stop. Ctrl+1..4 switch tab."
)


def describe_plan(step: Step, plan: Plan) -> str:
    """Plain text for the 'will run' pane."""
    if step.manual:
        return step.description
    lines = [step.description, ""]
    if plan.problems:
        lines.append("Cannot run yet: " + "; ".join(plan.problems))
        return "\n".join(lines)
    for command in plan.commands:
        shown = subprocess.list2cmdline(["python", "-m", command.module, *command.args])
        lines += [f"{command.label}:", f"  {shown}"]
    lines.append("")
    lines.append("Preview adds --dryrun to each command and changes no files.")
    return "\n".join(lines)


class ChecklistView:
    def __init__(
        self,
        notebook: ttk.Notebook,
        controller: "AppController",
        *,
        dpi_scale: float = 1.0,
    ) -> None:
        self._controller = controller
        self._dpi_scale = dpi_scale
        self.frame = ttk.Frame(notebook)
        pw = ttk.PanedWindow(self.frame, orient="vertical")
        pw.pack(fill="both", expand=True, padx=6, pady=6)

        top = ttk.Frame(pw)
        self.tree = ttk.Treeview(
            top, show="headings", columns=[c for c, _, _ in COLUMNS], height=7
        )
        for c, title, width in COLUMNS:
            self.tree.heading(c, text=title)
            self.tree.column(
                c,
                width=dpi.scaled(width, dpi_scale),
                anchor="center" if c in ("done", "id") else "w",
                stretch=c == "status",
            )
        self.tree.tag_configure("odd", background=ODD_BG)
        self.tree.tag_configure("ok", foreground=GREEN)
        self.tree.tag_configure("bad", foreground=RED)
        self.tree.tag_configure("manual", foreground=GREY)
        self.tree.pack(fill="x")
        for i, step in enumerate(STEPS):
            tags = ("odd",) if i % 2 else ()
            self.tree.insert(
                "", "end", iid=step.id, values=("", step.id, ""), tags=tags
            )
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selected())
        self.tree.bind("<space>", self._space)
        self.tree.bind("<Button-1>", self._click, add="+")

        bar = ttk.Frame(top)
        bar.pack(fill="x", pady=(6, 4))
        self.preview_btn = ttk.Button(
            bar, text="Preview (Ctrl+P)", command=lambda: self._go(True)
        )
        self.run_btn = ttk.Button(
            bar, text="Run (Ctrl+R)", command=lambda: self._go(False)
        )
        self.stop_btn = ttk.Button(bar, text="Stop (Ctrl+.)", command=controller.stop)
        self.stop_btn.state(["disabled"])
        for b in (self.preview_btn, self.run_btn, self.stop_btn):
            b.pack(side="left", padx=(0, 6))
        self.state = ttk.Label(bar, text="", foreground=GREY)
        self.state.pack(side="left", padx=8)
        ttk.Label(top, text="This step will run:").pack(anchor="w")
        self.plan_text = scrolled_text(top, height=6)
        pw.add(top, weight=1)

        out = ttk.LabelFrame(pw, text="Output")
        self.output = scrolled_text(out, height=12)
        self.output.tag_configure("cmd", foreground="#0b5cad")
        self.output.tag_configure("bad", foreground=RED)
        answer = ttk.Frame(out)
        answer.pack(fill="x", pady=(4, 2), padx=2)
        ttk.Label(answer, text="Answer a prompt:").pack(side="left")
        self.answer = tk.StringVar()
        self.answer_entry = ttk.Entry(answer, textvariable=self.answer, width=30)
        self.answer_entry.pack(side="left", padx=6)
        self.answer_entry.bind("<Return>", lambda e: self._send(self.answer.get()))
        for label, text in (("Send", None), ("y", "y"), ("n", "n")):
            ttk.Button(
                answer,
                text=label,
                width=6 if text is None else 3,
                command=partial(self._answer, text),
            ).pack(side="left", padx=2)
        pw.add(out, weight=3)
        self.refresh()

    # ---- state -------------------------------------------------------------
    def refresh(self) -> None:
        """Redraw the step rows from the controller's state."""
        c = self._controller
        for step in STEPS:
            done = step.id in c.settings.done
            status = c.status.get(step.id, "")
            if step.manual and not status:
                status = "manual: tick when done"
            # previews prefix the status with "preview "
            bad = status.removeprefix("preview ").startswith(("failed", "stopped"))
            tag = "bad" if bad else ""
            tags = [t for t in (tag, "manual" if step.manual and not done else "") if t]
            if done and not tag:
                tags.append("ok")
            if STEPS.index(step) % 2:
                tags.append("odd")
            self.tree.item(
                step.id,
                values=(
                    CHECKED if done else UNCHECKED,
                    step.id,
                    step.title,
                    status,
                ),
                tags=tuple(tags),
            )
        self.show_selected()

    def selected_step(self) -> Step | None:
        sel = self.tree.selection()
        return next((s for s in STEPS if sel and s.id == sel[0]), None)

    def select(self, step_id: str) -> None:
        self.tree.selection_set(step_id)
        self.tree.focus(step_id)
        self.tree.see(step_id)
        self.show_selected()

    def show_selected(self) -> None:
        step = self.selected_step()
        if step is None:
            set_text(self.plan_text, "Select a step.")
            self.set_buttons(running=self._controller.running)
            return
        plan = self._controller.plan(step)
        set_text(self.plan_text, describe_plan(step, plan))
        self.set_buttons(running=self._controller.running)

    def set_buttons(self, *, running: bool) -> None:
        step = self.selected_step()
        can = step is not None and not step.manual and not running
        for b in (self.preview_btn, self.run_btn):
            b.state(["!disabled"] if can else ["disabled"])
        self.stop_btn.state(["!disabled"] if running else ["disabled"])
        self.state.config(text="running..." if running else "")

    def focus_list(self) -> None:
        self.tree.focus_set()
        if self.selected_step() is None:
            self.select(STEPS[0].id)

    # ---- output ------------------------------------------------------------
    def clear_output(self) -> None:
        set_text(self.output, "")

    def write(self, text: str, *, tag: str | None = None) -> None:
        append_text(self.output, text, tag=tag)

    def output_text(self) -> str:
        return self.output.get("1.0", "end")

    # ---- events ------------------------------------------------------------
    def _selected(self) -> None:
        self.show_selected()

    def _click(self, ev: "tk.Event[tk.Misc]") -> None:
        if self.tree.identify_region(ev.x, ev.y) == "cell":
            if self.tree.identify_column(ev.x) == "#1":
                iid = self.tree.identify_row(ev.y)
                if iid:
                    self.select(iid)
                    self._toggle()

    def _space(self, _ev: "tk.Event[tk.Misc]") -> str:
        self._toggle()
        return "break"

    def _toggle(self) -> None:
        step = self.selected_step()
        if step:
            self._controller.toggle_done(step.id)

    def _go(self, dryrun: bool) -> None:
        step = self.selected_step()
        if step and not step.manual:
            self._controller.start(step, dryrun=dryrun)

    def go(self, dryrun: bool) -> None:
        """Keyboard entry point (Ctrl+P / Ctrl+R)."""
        self._go(dryrun)

    def _answer(self, fixed: str | None) -> None:
        """Send a fixed reply (y, n) or whatever is typed in the box."""
        self._send(self.answer.get() if fixed is None else fixed)

    def _send(self, text: str) -> None:
        if self._controller.send(text):
            self.write(text + "\n", tag="cmd")
            self.answer.set("")
        else:
            logger.info("answer not sent: no tool is waiting for input")
            self._controller.main.set_status("No tool is waiting for input")
