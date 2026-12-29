"""The Sync dialog: tick which rigs found under DATA_ROOT to add, which to forget."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from ap_app import dpi
from ap_app.paths import SyncPlan
from ap_app.widgets import CHECKED, UNCHECKED

COLUMNS = (
    ("pick", "Apply", 55),
    ("action", "Change", 130),
    ("rig", "Rig", 330),
    ("detail", "Details", 380),
)


def plan_lines(plan: SyncPlan) -> list[tuple[str, str, str, str, bool]]:
    """[(kind, action, rig, detail, ticked by default)] for a sync plan."""
    lines = [
        ("new", "New rig", n, "found in DATA_ROOT; tick to add it, enabled", True)
        for n in plan.new
    ]
    lines += [
        ("gone", "Not on disk", n, "kept in settings; tick to forget it", False)
        for n in plan.gone
    ]
    return lines


class SyncWindow:
    def __init__(
        self,
        parent: tk.Misc,
        plan: SyncPlan,
        apply: Callable[[set[str], set[str]], None],
        *,
        data_root: str,
        dpi_scale: float = 1.0,
        _utest: bool = False,
    ) -> None:
        self._apply = apply
        self._dpi_scale = dpi_scale
        self._picks: dict[str, bool] = {}
        self._items: dict[str, tuple[str, str]] = {}
        self.top = tk.Toplevel(parent)
        self.top.title("Sync rigs")
        self.top.transient(parent)  # type: ignore[call-overload]
        self.top.geometry(dpi.scale_geometry("940x380", dpi_scale))
        self.top.protocol("WM_DELETE_WINDOW", self.top.destroy)
        ttk.Label(self.top, text=f"Rig folders in {data_root}").pack(
            anchor="w", padx=8, pady=(8, 4)
        )
        self.tree = ttk.Treeview(
            self.top,
            show="headings",
            columns=[c for c, _, _ in COLUMNS],
            selectmode="browse",
        )
        for c, title, width in COLUMNS:
            self.tree.heading(c, text=title)
            self.tree.column(
                c,
                width=dpi.scaled(width, dpi_scale),
                anchor="center" if c == "pick" else "w",
                stretch=c == "detail",
            )
        self.tree.pack(fill="both", expand=True, padx=8)
        for kind, action, name, detail, on in plan_lines(plan):
            iid = self.tree.insert(
                "", "end", values=(CHECKED if on else UNCHECKED, action, name, detail)
            )
            self._picks[iid] = on
            self._items[iid] = (kind, name)
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<space>", self._space)
        foot = ttk.Frame(self.top)
        foot.pack(fill="x", padx=8, pady=8)
        ttk.Button(foot, text="Close", command=self.top.destroy).pack(side="right")
        self.apply_btn = ttk.Button(foot, text="Apply ticked", command=self.apply)
        self.apply_btn.pack(side="right", padx=6)
        self.top.bind("<Escape>", lambda e: self.top.destroy())
        if not _utest:
            self.top.wait_visibility()
            self.top.grab_set()
            self.tree.focus_set()
            first = self.tree.get_children()
            if first:
                self.tree.selection_set(first[0])
                self.tree.focus(first[0])

    def _toggle(self, iid: str) -> None:
        self._picks[iid] = not self._picks[iid]
        self.tree.set(iid, "pick", CHECKED if self._picks[iid] else UNCHECKED)

    def _click(self, ev: "tk.Event[tk.Misc]") -> None:
        if self.tree.identify_region(ev.x, ev.y) == "cell":
            if self.tree.identify_column(ev.x) == "#1":
                iid = self.tree.identify_row(ev.y)
                if iid:
                    self._toggle(iid)

    def _space(self, _ev: "tk.Event[tk.Misc]") -> str:
        for iid in self.tree.selection():
            self._toggle(iid)
        return "break"

    def ticked(self, kind: str) -> set[str]:
        return {
            name
            for iid, (k, name) in self._items.items()
            if k == kind and self._picks[iid]
        }

    def apply(self) -> None:
        self._apply(self.ticked("new"), self.ticked("gone"))
        self.top.destroy()
