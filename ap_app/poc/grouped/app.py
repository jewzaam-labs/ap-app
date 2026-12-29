"""POC 2: named steps, one row per group with a meta bar 'k/n' and the current
sub-step's bar (parsed from tqdm), an accordion of sub-steps, a config gear per step."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ap_app.poc import engine, ui
from ap_app.poc.progress import Bar, StepProgress

PIPELINE = Path(__file__).with_name("pipeline.json")


def _icon(parent: tk.Misc) -> tk.Label:
    return tk.Label(parent, text=ui.ICONS["pending"], fg=ui.COLORS["pending"], width=2)


def _style(icon: tk.Label, status: str) -> None:
    icon.configure(text=ui.ICONS[status], fg=ui.COLORS[status])


class StepRow:
    """One row of the list. A single command shows its bar; a group also shows
    the meta bar and can expand to one line per sub-step."""

    def __init__(
        self, parent: tk.Misc, win: "GroupedWindow", index: int, step: engine.Step
    ):
        self.step = step
        self.expanded = False
        self.progress = StepProgress(len(step.cmds), step.progress_bars)
        self.box = ttk.Frame(parent)
        self.box.pack(fill="x", pady=1)
        head = ttk.Frame(self.box)
        head.pack(fill="x")
        head.columnconfigure(2, weight=1)
        self.toggle = ttk.Button(head, text="▸", width=2, command=self.flip)
        if step.group:
            self.toggle.grid(row=0, column=0)
        self.icon = _icon(head)
        self.icon.grid(row=0, column=1)
        ttk.Label(head, text=step.name).grid(row=0, column=2, sticky="w", padx=4)
        manual = step.kind == "manual"
        self.meta = ttk.Progressbar(head, length=round(90 * win.scale), maximum=1.0)
        self.meta_text = ttk.Label(head, width=5)
        self.bar = ttk.Progressbar(head, length=round(150 * win.scale), maximum=1.0)
        self.bar_text = ttk.Label(head, width=20)
        self.eta = ttk.Label(head, width=14)
        if step.group:
            self.meta.grid(row=0, column=3, padx=(8, 0))
            self.meta_text.grid(row=0, column=4)
        if not manual:
            self.bar.grid(row=0, column=5, padx=(8, 0))
            self.bar_text.grid(row=0, column=6, padx=4)
            self.eta.grid(row=0, column=7)
        if step.config:
            gear = ttk.Button(
                head, text="⚙", width=3, command=lambda: win.configure_step(index)
            )
            gear.grid(row=0, column=8, padx=(4, 0))
            self.gear = gear
        self.detail = ttk.Frame(self.box)
        self.sub_icons: list[tk.Label] = []
        self.sub_bars: list[ttk.Progressbar] = []
        for cmd in step.cmds if step.group else ():
            line = ttk.Frame(self.detail)
            line.pack(fill="x", padx=(30, 0))
            icon = _icon(line)
            icon.pack(side="left")
            ttk.Label(line, text=cmd.name).pack(side="left", padx=4)
            bar = ttk.Progressbar(line, length=round(150 * win.scale), maximum=1.0)
            bar.pack(side="right", padx=(0, 8))
            self.sub_icons.append(icon)
            self.sub_bars.append(bar)

    def flip(self, expand: bool | None = None) -> None:
        if not self.step.group:
            return
        self.expanded = (not self.expanded) if expand is None else expand
        self.toggle.configure(text="▾" if self.expanded else "▸")
        if self.expanded:
            self.detail.pack(fill="x")
        else:
            self.detail.pack_forget()

    def reset(self) -> None:
        self.progress = StepProgress(len(self.step.cmds), self.step.progress_bars)
        _style(self.icon, "pending")
        for icon, bar in zip(self.sub_icons, self.sub_bars):
            _style(icon, "pending")
            bar["value"] = 0
        self.refresh()

    def sub(self, j: int, status: str) -> None:
        if status == "running":
            self.progress.sub_started()
        elif status == "ok":
            self.progress.sub_finished()
        if self.sub_icons:
            _style(self.sub_icons[j], status)
            if status == "ok":
                self.sub_bars[j]["value"] = 1.0
        self.refresh()

    def feed(self, j: int, bar: Bar) -> None:
        self.progress.feed(bar)
        if self.sub_bars:
            self.sub_bars[j]["value"] = self.progress.bar_fraction
        self.refresh()

    def refresh(self) -> None:
        p = self.progress
        self.meta["value"] = p.fraction
        self.meta_text.configure(text=p.label)
        self.bar["value"] = p.bar_fraction
        if p.latest:
            pct = round(p.latest.fraction * 100)
            self.bar_text.configure(text=f"{p.latest.desc} {pct}%")
        else:
            self.bar_text.configure(text="")
        self.eta.configure(text=f"{p.eta} left" if p.eta and p.running else "")

    def finish(self, status: str) -> None:
        _style(self.icon, status)
        if status == "ok":
            self.meta["value"] = self.bar["value"] = 1.0
            self.bar_text.configure(text="done")
            self.eta.configure(text="")


class GroupedWindow(ui.PipelineWindow):
    title = "ap-app POC 2 (grouped steps)"

    def build_steps(self, parent: ttk.Frame) -> None:
        self.canvas = tk.Canvas(
            parent, highlightthickness=0, height=int(300 * self.scale)
        )
        scroll = ttk.Scrollbar(parent, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width)
        )
        self.canvas.bind_all(
            "<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120, "units")
        )
        self.rows = [
            StepRow(self.inner, self, i, s) for i, s in enumerate(self.pipeline.steps)
        ]
        self.expand_all = False
        self.root.bind("<Control-e>", lambda e: self.toggle_all())
        self.root.bind("<Control-comma>", lambda e: self.configure_first())

    def toggle_all(self) -> None:
        self.expand_all = not self.expand_all
        for row in self.rows:
            row.flip(self.expand_all)

    def configure_first(self) -> None:
        for i, step in enumerate(self.pipeline.steps):
            if step.config:
                self.configure_step(i)
                return

    def configure_step(self, i: int) -> None:
        if self.engine.running:
            return
        step = self.pipeline.steps[i]
        result = ui.ConfigDialog(self.root, step, self.config[i]).show()
        if result:
            self.config[i] = result

    def reset(self) -> None:
        for row in self.rows:
            row.reset()

    def on_step(self, ev: engine.Event) -> None:
        row = self.rows[ev.step]
        row.finish(ev.status)
        self.root.update_idletasks()
        top, bottom = row.box.winfo_y(), row.box.winfo_y() + row.box.winfo_height()
        total = max(self.inner.winfo_height(), 1)
        view = self.canvas.canvasy(0), self.canvas.winfo_height()
        if top < view[0]:
            self.canvas.yview_moveto(top / total)
        elif bottom > view[0] + view[1]:
            self.canvas.yview_moveto((bottom - view[1]) / total)

    def on_sub(self, ev: engine.Event) -> None:
        self.rows[ev.step].sub(ev.sub, ev.status)

    def on_bar(self, ev: engine.Event) -> None:
        if ev.bar:
            self.rows[ev.step].feed(ev.sub, ev.bar)


def main() -> int:
    return ui.launch(GroupedWindow, PIPELINE)
