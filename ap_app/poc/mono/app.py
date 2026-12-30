"""POC 1: one flat list of commands, status icons, output pane, manual pauses."""

from pathlib import Path
from tkinter import ttk

from ap_app.poc import engine, ui

PIPELINE = Path(__file__).with_name("pipeline.json")


class MonoWindow(ui.PipelineWindow):
    title = "ap-app POC 1 (mono script)"

    def build_steps(self, parent: ttk.Frame) -> None:
        style = ttk.Style(self.root)
        style.configure("Treeview", rowheight=round(22 * self.scale))
        self.tree = ttk.Treeview(parent, columns=("st", "n", "step"), show="headings")
        for col, text, width in (("st", "", 34), ("n", "#", 40), ("step", "Step", 900)):
            self.tree.heading(col, text=text)
            self.tree.column(
                col, width=round(width * self.scale), stretch=col == "step"
            )
        for status, color in ui.COLORS.items():
            self.tree.tag_configure(status, foreground=color)
        scroll = ttk.Scrollbar(parent, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for i, step in enumerate(self.pipeline.steps):
            label = f"MANUAL: {step.text}" if step.kind == "manual" else step.name
            self.tree.insert("", "end", iid=str(i), values=("", i + 1, label))
        self.reset()

    def reset(self) -> None:
        for i in range(len(self.pipeline.steps)):
            self._mark(i, "pending")

    def _mark(self, i: int, status: str) -> None:
        self.tree.set(str(i), "st", ui.ICONS[status])
        self.tree.item(str(i), tags=(status,))
        if status in ("running", "waiting", "error"):
            self.tree.see(str(i))

    def on_step(self, ev: engine.Event) -> None:
        self._mark(ev.step, ev.status)


def main() -> int:
    return ui.launch(MonoWindow, PIPELINE)
