"""The main window: a notebook with Checklist, Rigs, Config and Data layout tabs."""

import logging
import re
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import TYPE_CHECKING

from ap_app import config, dpi
from ap_app.checklist_view import HELP, ChecklistView
from ap_app.config_view import ConfigView, RigsView
from ap_app.widgets import EDITED, GREY, scrolled_text, set_text

if TYPE_CHECKING:
    from ap_app.controller import AppController

DEFAULT_GEOMETRY = "1180x900"
_GEOMETRY_OK = re.compile(r"^\d+x\d+([+-]-?\d+){0,2}$")  # WxH or WxH+X+Y
logger = logging.getLogger(__name__)
TABS = ("Checklist", "Rigs", "Config", "Data layout")


class MainWindow:
    """A Toplevel held by composition; the controller owns the state."""

    def __init__(
        self,
        root: tk.Tk,
        controller: "AppController",
        *,
        dpi_scale: float = 1.0,
        geometry: str = "",
        version: str = "",
    ) -> None:
        self._controller = controller
        self.top = tk.Toplevel(root)
        self.top.title(f"ap-app {version}".strip())
        self._set_geometry(geometry, dpi_scale)
        self.top.protocol("WM_DELETE_WINDOW", controller.quit)
        bottom = ttk.Frame(self.top)
        bottom.pack(side="bottom", fill="x", padx=6, pady=(0, 4))
        self.status = ttk.Label(bottom, text=HELP, foreground=GREY, anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self.dirty = tk.Label(bottom, text="", width=18)
        self.dirty.pack(side="right")
        self.notebook = ttk.Notebook(self.top)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.notebook.bind(event, lambda e: "break")  # no scroll-to-switch-tab
        self.checklist = ChecklistView(self.notebook, controller, dpi_scale=dpi_scale)
        self.rigs = RigsView(self.notebook, controller, controller.on_edit)
        self.config_view = ConfigView(self.notebook, controller, controller.on_edit)
        layout = ttk.Frame(self.notebook)
        text = scrolled_text(layout, height=20, mono=True)
        set_text(text, config.DATA_LAYOUT_TEXT)
        for title, view in zip(
            TABS,
            (self.checklist.frame, self.rigs.frame, self.config_view.frame, layout),
        ):
            self.notebook.add(view, text=f" {title} ")
        self._build_menu()
        self._bind_keys()
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self._tab_changed())

    def _set_geometry(self, saved: str, dpi_scale: float) -> None:
        """Apply the saved size; a damaged value falls back to the default."""
        if saved and _GEOMETRY_OK.match(saved):
            try:
                self.top.geometry(dpi.scale_geometry(saved, dpi_scale))
                return
            except tk.TclError as exc:
                logger.warning("cannot apply saved window geometry %r: %s", saved, exc)
        if saved:
            logger.warning("ignoring saved window geometry %r", saved)
        self.top.geometry(dpi.scale_geometry(DEFAULT_GEOMETRY, dpi_scale))

    def _build_menu(self) -> None:
        c = self._controller
        menubar = tk.Menu(self.top, tearoff=False)
        for title, items in (
            (
                "File",
                (
                    ("Save", "Ctrl+S", c.save),
                    ("Reset checklist", None, c.reset_checklist),
                    ("Quit", None, c.quit),
                ),
            ),
            (
                "Step",
                (
                    ("Preview", "Ctrl+P", lambda: self.checklist.go(True)),
                    ("Run", "Ctrl+R", lambda: self.checklist.go(False)),
                    ("Stop", "Ctrl+.", c.stop),
                ),
            ),
            ("Rigs", (("Sync", "F5", c.sync),)),
        ):
            menu = tk.Menu(menubar, tearoff=False)
            for label, key, command in items:
                menu.add_command(
                    label=label, underline=0, accelerator=key or "", command=command
                )
            menubar.add_cascade(label=title, underline=0, menu=menu)
        self.top.config(menu=menubar)

    def _bind_keys(self) -> None:
        c, t = self._controller, self.top
        t.bind("<Control-p>", lambda e: self.checklist.go(True))
        t.bind("<Control-r>", lambda e: self.checklist.go(False))
        t.bind("<Control-period>", lambda e: c.stop())
        t.bind("<Control-s>", lambda e: c.save())
        t.bind("<F5>", lambda e: c.sync())
        for i in range(len(TABS)):
            t.bind(f"<Control-Key-{i + 1}>", self._tab_key(i))

    def _tab_key(self, index: int) -> Callable[["tk.Event[tk.Misc]"], None]:
        return lambda e: self.select_tab(index)

    def select_tab(self, index: int) -> None:
        self.notebook.select(index)

    def _tab_changed(self) -> None:
        if self.notebook.index("current") == 0:
            self.checklist.refresh()
            self.checklist.focus_list()

    def set_status(self, text: str) -> None:
        self.status.config(text=text)

    def set_dirty(self, dirty: bool) -> None:
        self.dirty.config(
            text="Unsaved changes" if dirty else "",
            bg=EDITED if dirty else self.top.cget("bg"),
        )

    def geometry(self) -> str:
        """Size and position with the size at 100 % scale."""
        return dpi.unscale_geometry(self.top.geometry(), self._controller.dpi_scale)
