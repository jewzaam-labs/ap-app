"""Blank-start window: an empty pipeline, tools added one at a time (sv-ttk look).

Layout: main column (header, cards or the empty state) and a side panel that holds
the picker, a tool's inputs or a step's settings. Engine events arrive on worker
threads; a queue polled by root.after moves them to the Tk thread."""

import argparse
import os
import queue
import tkinter as tk
from collections.abc import Callable, Sequence
from functools import partial
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog
from tkinter import font as tkfont
from tkinter import ttk

import sv_ttk

from ap_app import dpi
from ap_app.blank import model
from ap_app.poc import engine, stubs
from ap_app.poc.progress import Bar

POLL_MS = 30
Row = tuple[tk.StringVar, tk.StringVar, tk.StringVar]
DOTS = {
    "pending": "#9a9a9a",
    "running": "#2f7bf6",
    "ok": "#2e9e55",
    "error": "#d63a3a",
    "waiting": "#e0902a",
    "stopped": "#9a9a9a",
}
THEME = {  # card fill (the Sun Valley card image fills like the window), muted, bg
    "light": ("#fafafa", "#6b6b6b", "#fafafa"),
    "dark": ("#1c1c1c", "#a0a0a0", "#1c1c1c"),
}
DEFAULT_FILE = (
    Path(os.environ.get("APPDATA", str(Path.home()))) / "ap-app" / "blank.json"
)


@dataclass
class CardState:
    status: str = "pending"
    bars: dict[str, Bar] = field(default_factory=dict)
    output: str = ""
    error: str = ""
    expanded: bool = False


class Card:
    """One step: dot, name, summary, bars, gear, handle, inline error."""

    def __init__(self, win: "BlankWindow", step: model.Step, state: CardState):
        self.win, self.step, self.state = win, step, state
        self.err: ttk.Label | None = None
        self.bar_rows: dict[str, tuple[ttk.Label, ttk.Progressbar]] = {}
        f = self.frame = ttk.Frame(win.list, style="Card.TFrame", padding=16)
        f.columnconfigure(2, weight=1)
        handle = ttk.Label(f, text="⠿", style="Card.TLabel", cursor="fleur")
        handle.grid(row=0, column=0, rowspan=2, padx=(0, 10))
        handle.bind("<ButtonRelease-1>", lambda e: win.drop(self, e.y_root))
        self.dot = tk.Canvas(f, width=14, height=14, highlightthickness=0, bg=win.card)
        self.dot.grid(row=0, column=1, padx=(0, 10))
        self.name = ttk.Label(f, text=step.title, style="Name.TLabel")
        self.name.grid(row=0, column=2, sticky="w")
        self.summary = ttk.Label(f, style="Muted.TLabel")
        self.summary.grid(row=1, column=1, columnspan=2, sticky="w")
        self.run = ttk.Button(f, text="Run", command=lambda: win.run([step]))
        self.run.grid(row=0, column=3, rowspan=2, padx=6)
        self.gear = ttk.Button(
            f, text="⚙", width=3, command=lambda: win.open_settings(step)
        )
        self.gear.grid(row=0, column=4, rowspan=2)
        self.drop_btn = ttk.Button(
            f, text="✕", width=3, command=lambda: win.remove(step)
        )
        self.drop_btn.grid(row=0, column=5, rowspan=2, padx=(6, 0))
        self.bars = ttk.Frame(f)
        self.bars.grid(row=2, column=1, columnspan=5, sticky="ew")
        self.bars.columnconfigure(0, weight=1)
        self.extra = ttk.Frame(f)
        self.extra.grid(row=3, column=1, columnspan=5, sticky="ew")
        self.extra.columnconfigure(0, weight=1)
        f.bind("<Configure>", self._resize)
        self.refresh()

    def wrap(self) -> int:
        """Text width: the card minus handle, dot and the three buttons."""
        return max(200, self.frame.winfo_width() - int(330 * self.win.scale))

    def _resize(self, event: tk.Event) -> None:
        self.summary.configure(wraplength=self.wrap())
        if self.err is not None and self.err.winfo_exists():
            self.err.configure(wraplength=self.wrap())

    def refresh(self) -> None:
        s, st = self.step, self.state
        self.dot.delete("all")
        self.dot.create_oval(2, 2, 12, 12, fill=DOTS[st.status], outline="")
        self.summary.configure(text=self.win.pipe.summary(s))
        busy = self.win.running
        for b in (self.run, self.gear, self.drop_btn):
            b.state(["disabled"] if busy else ["!disabled"])
        self._bars()
        self._extra()

    def _bars(self) -> None:
        if set(self.bar_rows) != set(self.state.bars):
            for label, bar in self.bar_rows.values():
                label.destroy()
                bar.destroy()
            self.bar_rows.clear()
            for i, desc in enumerate(self.state.bars):
                label = ttk.Label(self.bars, style="Muted.TLabel")
                bar = ttk.Progressbar(self.bars, maximum=1.0)
                label.grid(row=2 * i, column=0, sticky="w", pady=(10, 2))
                bar.grid(row=2 * i + 1, column=0, sticky="ew")
                self.bar_rows[desc] = (label, bar)
        for desc, b in self.state.bars.items():
            label, bar = self.bar_rows[desc]
            eta = f" · {b.eta} left" if b.eta and b.n < b.total else ""
            label.configure(text=f"{desc} {round(b.fraction * 100)}%{eta}")
            bar["value"] = b.fraction

    def _extra(self) -> None:
        for w in self.extra.winfo_children():
            w.destroy()
        st = self.state
        if st.status == "waiting":
            row = ttk.Frame(self.extra)
            row.grid(row=0, column=0, sticky="ew", pady=(12, 0))
            row.columnconfigure(0, weight=1)
            ttk.Label(row, text="Waiting for you", style="Card.TLabel").grid(
                row=0, column=0, sticky="w"
            )
            ttk.Button(
                row, text="Done", style="Accent.TButton", command=self.win.confirm
            ).grid(row=0, column=1)
        if st.error:
            self.err = ttk.Label(
                self.extra,
                text=st.error,
                style="Error.TLabel",
                wraplength=self.wrap(),
            )
            self.err.grid(row=1, column=0, sticky="w", pady=(12, 0))
            ttk.Button(
                self.extra,
                text="Hide output" if st.expanded else "Show output",
                command=self.toggle_output,
            ).grid(row=2, column=0, sticky="w", pady=(6, 0))
            if st.expanded:
                text = tk.Text(
                    self.extra, height=7, wrap="none", font=self.win.mono, relief="flat"
                )
                text.insert("1.0", st.output or "(no output)")
                text.configure(state="disabled")
                text.grid(row=3, column=0, sticky="ew", pady=(6, 0))

    def toggle_output(self) -> None:
        self.state.expanded = not self.state.expanded
        self.refresh()


class BlankWindow:
    def __init__(
        self,
        root: tk.Misc,
        pipe: model.Pipeline,
        path: Path,
        scale: float = 1.0,
        theme: str = "light",
    ):
        self.root, self.pipe, self.path, self.scale = root, pipe, path, scale
        self.card, self.muted, self.bg = THEME[theme]
        self.states: dict[int, CardState] = {}
        self.cards: list[Card] = []
        self.active: list[model.Step] = []
        self.events: queue.Queue[engine.Event] = queue.Queue()
        self.engine: engine.Engine | None = None
        self.panel: ttk.Frame | None = None
        self.expand_errors = False
        self._style(theme)
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.title("ap-app")
            root.geometry(dpi.scale_geometry("1040x740", scale))
            root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.render()
        root.bind("<Control-r>", lambda e: self.run_all())
        root.bind("<Control-n>", lambda e: self.open_picker())
        root.bind("<Escape>", lambda e: self.close_panel())
        self._poll()

    @property
    def running(self) -> bool:
        return self.engine is not None and self.engine.running

    # ---- look ----
    def _style(self, theme: str) -> None:
        sv_ttk.set_theme(theme, self.root._root())  # type: ignore[attr-defined]
        for name in tkfont.names(self.root):
            if name.startswith("SunValley"):  # pixel sized: follow display scaling
                font = tkfont.nametofont(name, self.root)
                font.configure(size=-round(abs(font.cget("size")) * self.scale))
        self.mono = tkfont.Font(family="Cascadia Mono", size=-round(13 * self.scale))
        st = ttk.Style(self.root)
        st.configure("Card.TLabel", background=self.card)
        st.configure("Name.TLabel", background=self.card, font="SunValleyBodyLargeFont")
        st.configure("Muted.TLabel", background=self.card, foreground=self.muted)
        st.configure("Error.TLabel", background=self.card, foreground=DOTS["error"])
        st.configure("Title.TLabel", font="SunValleyTitleFont")
        st.configure("Head.TLabel", font="SunValleySubtitleFont")
        st.configure("Soft.TLabel", foreground=self.muted)
        st.configure("Pick.TFrame", background=self.card)

    def _build(self) -> None:
        r = self.root
        r.columnconfigure(0, weight=1)
        r.rowconfigure(0, weight=1)
        self.main = ttk.Frame(r, padding=(36, 28, 36, 20))
        self.main.grid(row=0, column=0, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)
        head = ttk.Frame(self.main)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        ttk.Label(head, text="Pipeline", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.run_all_btn = ttk.Button(
            head, text="Run all", style="Accent.TButton", command=self.run_all
        )
        self.run_all_btn.grid(row=0, column=1, ipadx=14, ipady=4)
        self.body = ttk.Frame(self.main)
        self.body.grid(row=1, column=0, sticky="nsew", pady=(20, 0))
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)
        # empty state
        self.empty = ttk.Frame(self.body)
        self.empty.grid(row=0, column=0)
        ttk.Label(self.empty, text="Nothing here yet", style="Title.TLabel").pack()
        ttk.Label(
            self.empty,
            text="Add the tools you use, one step at a time.",
            style="Soft.TLabel",
        ).pack(pady=(8, 24))
        ttk.Button(
            self.empty,
            text="Add your first step",
            style="Accent.TButton",
            command=self.open_picker,
        ).pack(ipadx=16, ipady=6)
        # scrolling list of cards
        self.listbox = ttk.Frame(self.body)
        self.listbox.columnconfigure(0, weight=1)
        self.listbox.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.listbox, highlightthickness=0, bg=self.bg)
        scroll = ttk.Scrollbar(self.listbox, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.list = ttk.Frame(self.canvas)
        self.list.columnconfigure(0, weight=1)
        win = self.canvas.create_window(0, 0, anchor="nw", window=self.list)
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(win, width=e.width)
        )
        self.list.bind("<Configure>", self._list_resized)
        self.canvas.bind_all(
            "<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120, "units")
        )
        self.add_btn = ttk.Button(
            self.list, text="+  Add step", command=self.open_picker
        )

    def _list_resized(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        # a card that grows moves the cards below it; without this the canvas keeps
        # painting them at their old place for a while
        self.canvas.update_idletasks()
        self.list.update()

    # ---- render ----
    def state(self, step: model.Step) -> CardState:
        return self.states.setdefault(step.uid, CardState())

    def render(self) -> None:
        for c in self.cards:
            c.frame.destroy()
        self.cards = []
        steps = self.pipe.steps
        if steps:
            self.empty.grid_remove()
            self.listbox.grid(row=0, column=0, sticky="nsew")
            for i, s in enumerate(steps):
                c = Card(self, s, self.state(s))
                c.frame.grid(row=i, column=0, sticky="ew", pady=(0, 12), padx=(0, 10))
                self.cards.append(c)
            self.add_btn.grid(row=len(steps), column=0, sticky="w", pady=(4, 0))
            self.run_all_btn.grid()
        else:
            self.listbox.grid_remove()
            self.empty.grid()
            self.run_all_btn.grid_remove()
        self.run_all_btn.configure(text="Stop" if self.running else "Run all")

    def changed(self) -> None:
        self.pipe.save(self.path)
        self.render()

    # ---- editing ----
    def remove(self, step: model.Step) -> None:
        if not self.running:
            self.pipe.remove(self.pipe.steps.index(step))
            self.changed()

    def slot(self, y_root: int, dragged: Card) -> int:
        """Slot of a card dropped at screen y: after each card whose middle is above."""
        return sum(
            1
            for c in self.cards
            if c is not dragged
            and c.frame.winfo_rooty() + c.frame.winfo_height() / 2 < y_root
        )

    def drop(self, card: Card, y_root: int) -> None:
        if self.running:
            return
        old = self.cards.index(card)
        new = self.slot(y_root, card)
        if new != old:
            self.pipe.move(old, new)
            self.changed()

    # ---- side panel ----
    def close_panel(self) -> None:
        if self.panel:
            self.panel.destroy()
            self.panel = None

    def show_panel(self, title: str) -> ttk.Frame:
        """A fresh side panel with a title; returns the body to fill."""
        self.close_panel()
        outer = ttk.Frame(self.root, padding=(24, 28, 28, 20))
        outer.grid(row=0, column=1, sticky="ns")
        outer.configure(width=int(420 * self.scale))
        outer.grid_propagate(False)
        outer.rowconfigure(1, weight=1)
        top = ttk.Frame(outer)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        top.columnconfigure(0, weight=1)
        ttk.Label(top, text=title, style="Head.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Button(top, text="✕", width=3, command=self.close_panel).grid(
            row=0, column=1
        )
        body = ttk.Frame(outer, width=int(360 * self.scale))
        body.grid(row=1, column=0, sticky="nsew")
        self.panel = outer
        return body

    def open_picker(self) -> None:
        if self.running:
            return
        body = self.show_panel("Add a step")
        items = [(t.key, t.title, t.summary) for t in model.TOOLS]
        items.append(
            (model.MANUAL, "Manual step (checklist reminder)", model.MANUAL_SUMMARY)
        )
        for key, title, summary in items:
            row = ttk.Frame(body, style="Card.TFrame", padding=(14, 8))
            row.pack(fill="x", pady=3)
            a = ttk.Label(row, text=title, style="Name.TLabel")
            b = ttk.Label(row, text=summary, style="Muted.TLabel")
            a.pack(anchor="w")
            b.pack(anchor="w")
            for w in (row, a, b):
                w.bind("<Button-1>", self._opener(str(key)))
                w.configure(cursor="hand2")

    def _opener(self, key: str) -> Callable[[tk.Event], None]:
        return lambda e: self.open_inputs(key)

    def _field(self, body: ttk.Frame, key: str, value: str) -> tk.StringVar:
        var = tk.StringVar(value=value)
        ttk.Label(body, text=key, style="Soft.TLabel").pack(anchor="w", pady=(10, 2))
        row = ttk.Frame(body)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        if key != "TEXT":
            ttk.Button(
                row, text="…", width=3, command=lambda: self._browse(key, var)
            ).pack(side="left", padx=(6, 0))
        return var

    @staticmethod
    def _browse(key: str, var: tk.StringVar) -> None:
        if key in model.FILE_INPUTS:
            path = filedialog.askopenfilename(initialdir=var.get() or None)
        else:
            path = filedialog.askdirectory(initialdir=var.get() or None)
        if path:
            var.set(os.path.normpath(path))

    def _keys(self, tool: str) -> tuple[str, ...]:
        return ("TEXT",) if tool == model.MANUAL else model.BY_KEY[tool].inputs

    def open_inputs(self, tool: str) -> None:
        """Ask only the tool's required inputs, then add the step."""
        title = "Manual step" if tool == model.MANUAL else model.BY_KEY[tool].title
        body = self.show_panel(title)
        vars_ = {
            k: self._field(
                body, "Reminder" if k == "TEXT" else k, self.pipe.env.get(k, "")
            )
            for k in self._keys(tool)
        }
        problem = ttk.Label(body, style="Error.TLabel", background=self.bg)

        def add() -> None:
            vals = {k: v.get().strip() for k, v in vars_.items()}
            if not all(vals.values()):
                problem.configure(text="Fill in every field.")
                return
            text = vals.pop("TEXT", "")
            step = self.pipe.add(tool, vals, text)
            self.state(step)
            self.close_panel()
            self.changed()

        self._buttons(body, problem, "Add step", add)

    def _buttons(
        self, body: ttk.Frame, problem: ttk.Label, label: str, ok: Callable[[], None]
    ) -> None:
        problem.pack(anchor="w", pady=(12, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(20, 0))
        ttk.Button(row, text="Cancel", command=self.close_panel).pack(side="left")
        ttk.Button(row, text=label, style="Accent.TButton", command=ok).pack(
            side="right", ipadx=10
        )

    def open_settings(self, step: model.Step) -> None:
        if self.running:
            return
        body = self.show_panel(f"{step.title} settings")
        keys = ("TEXT",) if step.tool == model.MANUAL else step.inputs
        vars_ = {
            k: self._field(
                body,
                "Reminder" if k == "TEXT" else k,
                step.text if k == "TEXT" else self.pipe.env.get(k, ""),
            )
            for k in keys
        }
        rows: "list[Row]" = []
        passes = ttk.Frame(body)
        if step.tool == "ap_cull_light":
            ttk.Label(body, text="Passes, run in order", style="Soft.TLabel").pack(
                anchor="w", pady=(18, 2)
            )
            passes.pack(fill="x")
            rows.extend(
                (
                    tk.StringVar(value=p.metric),
                    tk.StringVar(value=f"{p.max:g}"),
                    tk.StringVar(value=str(p.accept)),
                )
                for p in step.passes
            )
            self._pass_rows(passes, rows)

            def add_pass() -> None:
                rows.append(self._row_vars("rms", "2", "10"))
                self._pass_rows(passes, rows)

            ttk.Button(body, text="+  Add pass", command=add_pass).pack(
                anchor="w", pady=(8, 0)
            )
        problem = ttk.Label(body, style="Error.TLabel", background=self.bg)

        def save() -> None:
            try:
                new = [
                    model.Pass(m.get(), float(x.get()), int(a.get()))
                    for m, x, a in rows
                ]
            except ValueError as exc:
                problem.configure(text=f"Check the passes: {exc}")
                return
            vals = {k: v.get().strip() for k, v in vars_.items()}
            if not all(vals.values()):
                problem.configure(text="Fill in every field.")
                return
            step.text = vals.pop("TEXT", step.text)
            self.pipe.env.update(vals)
            if step.tool == "ap_cull_light":
                step.passes = new
            self.close_panel()
            self.changed()

        self._buttons(body, problem, "Save", save)

    @staticmethod
    def _row_vars(metric: str, mx: str, accept: str) -> "Row":
        return (
            tk.StringVar(value=metric),
            tk.StringVar(value=mx),
            tk.StringVar(value=accept),
        )

    def _drop_pass(self, parent: ttk.Frame, rows: "list[Row]", row: "Row") -> None:
        rows.remove(row)
        self._pass_rows(parent, rows)

    def _pass_rows(
        self,
        parent: ttk.Frame,
        rows: "list[Row]",
    ) -> None:
        for w in parent.winfo_children():
            w.destroy()
        for c, text in enumerate(("Metric", "Max", "Accept %")):
            ttk.Label(parent, text=text, style="Soft.TLabel").grid(
                row=0, column=c, sticky="w", padx=3
            )
        for i, (m, x, a) in enumerate(rows, 1):
            ttk.Combobox(
                parent, textvariable=m, values=model.METRICS, width=5, state="readonly"
            ).grid(row=i, column=0, padx=3, pady=3)
            ttk.Entry(parent, textvariable=x, width=7).grid(row=i, column=1, padx=3)
            ttk.Entry(parent, textvariable=a, width=7).grid(row=i, column=2, padx=3)
            ttk.Button(
                parent,
                text="✕",
                width=3,
                command=partial(self._drop_pass, parent, rows, (m, x, a)),
            ).grid(row=i, column=3, padx=3)

    # ---- running ----
    def run_all(self) -> None:
        if self.running:
            self.stop()
        elif self.pipe.steps:
            self.run(list(self.pipe.steps))

    def stop(self) -> None:
        if self.engine:
            self.engine.stop()

    def run(self, steps: list[model.Step]) -> None:
        if self.running:
            return
        self.close_panel()
        for s in steps:
            self.states[s.uid] = CardState()
        self.active = steps
        self.retitle("running")
        self.engine = engine.Engine(self.pipe.to_engine(steps), self.events.put)
        try:
            self.engine.start()
        except engine.PipelineError as exc:
            self.states[steps[0].uid].error = f"Cannot start: {exc}"
            self.states[steps[0].uid].status = "error"
        self.render()

    def retitle(self, state: str) -> None:
        """The window title carries the run state: UI tests and the screenshot
        driver read it."""
        if isinstance(self.root, (tk.Tk, tk.Toplevel)):
            self.root.title(f"ap-app [{state}]")

    def confirm(self) -> None:
        if self.engine:
            self.engine.confirm()

    def close(self) -> None:
        self.stop()
        self.root.destroy()

    def _poll(self) -> None:
        try:
            while True:
                self._handle(self.events.get_nowait())
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll)

    def _handle(self, ev: engine.Event) -> None:
        if ev.kind == "done":
            self.render()
            failed = any(self.state(x).status == "error" for x in self.active)
            self.retitle("finished" if ev.ok else "error" if failed else "stopped")
            return
        step = self.active[ev.step if ev.step >= 0 else 0]
        st = self.state(step)
        if ev.kind == "step":
            st.status = ev.status
            if ev.status == "waiting":
                self.retitle("waiting")
        elif ev.kind == "sub" and ev.status == "running":
            st.bars.clear()
        elif ev.kind == "bar" and ev.bar:
            st.bars[ev.bar.desc] = ev.bar
        elif ev.kind == "output":
            st.output += ev.text
        elif ev.kind == "error" and ev.error:
            e = ev.error
            code = (
                "could not start" if e.exit_code is None else f"exit code {e.exit_code}"
            )
            st.status, st.error = "error", f"{e.command}\nFailed: {code}"
            st.expanded = self.expand_errors
            self.retitle("error")
        for c in self.cards:
            if c.step is step:
                c.refresh()
        self.run_all_btn.configure(text="Stop" if self.running else "Run all")


def main(argv: Sequence[str] | None = None) -> int:
    """Open the window; every tool is replaced by a stub, nothing real runs."""
    ap = argparse.ArgumentParser(description="ap-app blank start")
    ap.add_argument("--pipeline", type=Path, default=DEFAULT_FILE, help="%(default)s")
    ap.add_argument("--theme", choices=sorted(THEME), default="light")
    ap.add_argument("--scale", type=float, help="display scale factor")
    ap.add_argument("--open", help="demo: picker | inputs:<tool> | gear:<n>")
    ap.add_argument("--expand-errors", action="store_true", help="demo")
    a = ap.parse_args(argv)
    dpi.set_process_dpi_aware()
    pipe = model.Pipeline.load(a.pipeline) if a.pipeline.exists() else model.Pipeline()
    folder = stubs.install(t.key for t in model.TOOLS)
    root = tk.Tk()
    scale = dpi.apply_dpi_scaling(root, override=a.scale)
    win = BlankWindow(root, pipe, a.pipeline, scale, a.theme)
    win.expand_errors = a.expand_errors
    kind, _, arg = (a.open or "").partition(":")
    if kind == "picker":
        win.open_picker()
    elif kind == "inputs":
        win.open_inputs(arg)
    elif kind == "gear":
        win.open_settings(pipe.steps[int(arg)])
    try:
        root.mainloop()
    finally:
        folder.cleanup()
    return 0
