"""The Config tab (paths, header keys) and the Rigs tab (enable, thresholds, Sync)."""

import math
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING

from ap_app import paths
from ap_app.settings import RigSettings, Settings
from ap_app.widgets import FONT_BOLD, GREEN, GREY, RED

if TYPE_CHECKING:
    from ap_app.controller import AppController

# (settings field, label, kind): folders are picked with a dialog
PATH_ROWS = (
    ("raw_light", "RAW light", "dir"),
    ("raw_bias", "RAW bias", "dir"),
    ("raw_dark", "RAW dark", "dir"),
    ("raw_flat", "RAW flat", "dir"),
    ("data_root", "DATA_ROOT", "dir"),
    ("reject_dir", "Reject folder", "dir"),
    ("cal_library", "Calibration library", "dir"),
    ("cal_output", "Calibration output", "dir"),
    ("pixinsight", "PixInsight binary", "file"),
)
KEY_ROWS = (
    ("keys_light", "Light header keys"),
    ("keys_bias_dark", "Bias and dark header keys"),
    ("keys_flat", "Flat header keys"),
    ("keys_remove", "Remove from masters"),
)
RIG_COLUMNS = (
    ("Enabled", 9),
    ("Rig", 44),
    ("On disk", 10),
    ("Max RMS (arcsec)", 16),
    ("RMS auto-accept %", 17),
    ("Max HFR", 10),
    ("HFR auto-accept %", 17),
)


def split_keys(text: str) -> list[str]:
    """'A B, C' -> ['A', 'B', 'C']."""
    return [k for k in text.replace(",", " ").split() if k]


def parse_number(text: str, what: str, *, low: float, high: float | None) -> float:
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{what}: '{text}' is not a number") from None
    if not math.isfinite(value):
        raise ValueError(f"{what}: '{text}' is not a number")
    if value < low or (high is not None and value > high):
        top = f" to {high:g}" if high is not None else " or more"
        raise ValueError(f"{what}: must be {low:g}{top}")
    return value


class ConfigView:
    def __init__(
        self,
        notebook: ttk.Notebook,
        controller: "AppController",
        on_change: Callable[[], None],
    ) -> None:
        self._on_change = on_change
        self.frame = ttk.Frame(notebook)
        self.vars: dict[str, tk.StringVar] = {}
        self._resolved: dict[str, ttk.Label] = {}
        body = ttk.Frame(self.frame)
        body.pack(fill="both", expand=True, padx=10, pady=8)
        body.columnconfigure(1, weight=1)
        row = 0
        ttk.Label(body, text="Paths", font=FONT_BOLD).grid(row=row, sticky="w")
        ttk.Label(
            body,
            text="%NAME% works: another path here (e.g. %DATA_ROOT%) or an "
            "environment variable (e.g. %Dropbox%).",
            foreground=GREY,
        ).grid(row=row, column=1, sticky="w")
        row += 1
        for key, label, kind in PATH_ROWS:
            row = self._path_row(body, row, key, label, kind)
        row = self._section(body, row, "Optional: discover target names (step 2a)")
        for key, label, kind in (
            ("discover_source", "Frames missing a target", "dir"),
            ("discover_reference", "Frames with the target", "dir"),
        ):
            row = self._path_row(body, row, key, label, kind)
        row = self._text_row(
            body, row, "discover_max_separation", "Max separation (deg)"
        )
        row = self._section(body, row, "Header keys")
        for key, label in KEY_ROWS:
            row = self._text_row(body, row, key, label)
        row = self._text_row(body, row, "unknown_target", "Unknown target name")
        self.status = ttk.Label(self.frame, text="", foreground=GREY)
        self.status.pack(side="bottom", anchor="w", padx=10, pady=(0, 6))
        bar = ttk.Frame(self.frame)
        bar.pack(side="bottom", fill="x", padx=10, pady=6)
        ttk.Button(bar, text="Save (Ctrl+S)", command=controller.save).pack(
            side="right"
        )
        ttk.Button(bar, text="Revert", command=controller.revert).pack(
            side="right", padx=6
        )

    def _section(self, body: ttk.Frame, row: int, title: str) -> int:
        ttk.Label(body, text=title, font=FONT_BOLD).grid(
            row=row, columnspan=3, sticky="w", pady=(10, 0)
        )
        return row + 1

    def _text_row(self, body: ttk.Frame, row: int, key: str, label: str) -> int:
        ttk.Label(body, text=label).grid(row=row, sticky="w", padx=(0, 8), pady=2)
        var = tk.StringVar()
        var.trace_add("write", lambda *a: self._changed(key))
        self.vars[key] = var
        ttk.Entry(body, textvariable=var).grid(row=row, column=1, sticky="ew", pady=2)
        return row + 1

    def _path_row(
        self, body: ttk.Frame, row: int, key: str, label: str, kind: str
    ) -> int:
        row = self._text_row(body, row, key, label)
        ttk.Button(
            body, text="Browse...", command=lambda: self._browse(key, kind)
        ).grid(row=row - 1, column=2, padx=(6, 0))
        shown = ttk.Label(body, text="", foreground=GREY)
        shown.grid(row=row, column=1, sticky="w")
        self._resolved[key] = shown
        return row + 1

    def _browse(self, key: str, kind: str) -> None:
        start = self.vars[key].get()
        chosen = (
            filedialog.askopenfilename(initialfile=start)
            if kind == "file"
            else filedialog.askdirectory(initialdir=start or None)
        )
        if chosen:
            self.vars[key].set(chosen.replace("/", "\\") if "\\" in start else chosen)

    def _changed(self, key: str) -> None:
        self.show_resolved()
        self._on_change()

    def show_resolved(self) -> None:
        """Under each path: what it expands to now, red if a %NAME% is unknown."""
        raw = {k: self.vars[k].get() for k, _, _ in PATH_ROWS}
        resolved, problems = paths.resolve_paths(raw)
        bad = {p.split(":")[0]: p for p in problems}
        for key, label in self._resolved.items():
            if key in bad:
                label.config(text=bad[key].split(": ", 1)[1], foreground=RED)
            elif key in resolved and resolved[key] != raw[key]:
                label.config(text="= " + resolved[key], foreground=GREY)
            else:
                label.config(text="")

    def load(self, s: Settings) -> None:
        for key, var in self.vars.items():
            value = getattr(s, key)
            var.set(" ".join(value) if isinstance(value, list) else str(value))
        self.show_resolved()

    def apply(self, s: Settings) -> None:
        """Copy the widgets into s; raises ValueError naming the bad field."""
        for key, var in self.vars.items():
            text = var.get().strip()
            if key == "discover_max_separation":
                s.discover_max_separation = parse_number(
                    text, "Max separation", low=0, high=None
                )
            elif isinstance(getattr(s, key), list):
                setattr(s, key, split_keys(text))
            else:
                setattr(s, key, text)


class RigsView:
    def __init__(
        self,
        notebook: ttk.Notebook,
        controller: "AppController",
        on_change: Callable[[], None],
    ) -> None:
        self._on_change = on_change
        self.frame = ttk.Frame(notebook)
        self.rows: dict[str, dict[str, tk.Variable]] = {}
        self._grid = ttk.Frame(self.frame)
        self._grid.pack(fill="x", padx=10, pady=8)
        self.hint = ttk.Label(self.frame, text="", foreground=GREY, wraplength=900)
        self.hint.pack(anchor="w", padx=10)
        bar = ttk.Frame(self.frame)
        bar.pack(side="bottom", fill="x", padx=10, pady=6)
        self.sync_btn = ttk.Button(bar, text="Sync (F5)", command=controller.sync)
        self.sync_btn.pack(side="left")
        ttk.Button(bar, text="Save (Ctrl+S)", command=controller.save).pack(
            side="right"
        )
        ttk.Button(bar, text="Revert", command=controller.revert).pack(
            side="right", padx=6
        )

    def load(self, s: Settings, found: list[str], scan_error: str = "") -> None:
        for child in self._grid.winfo_children():
            child.destroy()
        self.rows.clear()
        for col, (title, width) in enumerate(RIG_COLUMNS):
            ttk.Label(self._grid, text=title, font=FONT_BOLD).grid(
                row=0, column=col, sticky="w", padx=4, pady=(0, 4)
            )
        for r, name in enumerate(sorted(s.rigs), start=1):
            self._rig_row(r, name, s.rigs[name], name in found)
        if scan_error:
            self.hint.config(
                text=f"Cannot read DATA_ROOT: {scan_error}. Fix it on the Config "
                "tab, then press Sync.",
                foreground=RED,
            )
        elif s.rigs:
            self.hint.config(
                text="Per-rig steps (cull, copy masters, move to data) run for "
                "enabled rigs only. Empty Max RMS or Max HFR skips that pass.",
                foreground=GREY,
            )
        else:
            self.hint.config(
                text="No rigs yet. Set DATA_ROOT on the Config tab, then press Sync "
                "to list the rig folders found there.",
                foreground=GREY,
            )

    def _rig_row(self, r: int, name: str, rig: RigSettings, on_disk: bool) -> None:
        def number(value: float | None) -> str:
            return "" if value is None else f"{value:g}"

        vars_: dict[str, tk.Variable] = {
            "enabled": tk.BooleanVar(value=rig.enabled),
            "max_rms": tk.StringVar(value=number(rig.max_rms)),
            "rms_accept_percent": tk.StringVar(value=number(rig.rms_accept_percent)),
            "max_hfr": tk.StringVar(value=number(rig.max_hfr)),
            "hfr_accept_percent": tk.StringVar(value=number(rig.hfr_accept_percent)),
        }
        self.rows[name] = vars_
        ttk.Checkbutton(self._grid, variable=vars_["enabled"]).grid(
            row=r, column=0, sticky="w", padx=4
        )
        ttk.Label(self._grid, text=name).grid(row=r, column=1, sticky="w", padx=4)
        ttk.Label(
            self._grid,
            text="yes" if on_disk else "missing",
            foreground=GREEN if on_disk else RED,
        ).grid(row=r, column=2, sticky="w", padx=4)
        for col, key in enumerate(
            ("max_rms", "rms_accept_percent", "max_hfr", "hfr_accept_percent"), 3
        ):
            ttk.Entry(self._grid, textvariable=vars_[key], width=10).grid(
                row=r, column=col, sticky="w", padx=4, pady=2
            )
        for var in vars_.values():
            var.trace_add("write", lambda *a: self._on_change())

    def apply(self, s: Settings) -> None:
        """Copy the rows into s.rigs; raises ValueError naming the bad field."""
        rigs: dict[str, RigSettings] = {}
        for name, v in self.rows.items():
            where = f"{name}"
            optional = {}
            for key, label in (("max_rms", "Max RMS"), ("max_hfr", "Max HFR")):
                text = str(v[key].get()).strip()
                optional[key] = (
                    parse_number(text, f"{where} {label}", low=0, high=None)
                    if text
                    else None
                )
            rigs[name] = RigSettings(
                enabled=bool(v["enabled"].get()),
                max_rms=optional["max_rms"],
                rms_accept_percent=parse_number(
                    str(v["rms_accept_percent"].get()),
                    f"{where} RMS auto-accept %",
                    low=0,
                    high=100,
                ),
                max_hfr=optional["max_hfr"],
                hfr_accept_percent=parse_number(
                    str(v["hfr_accept_percent"].get()),
                    f"{where} HFR auto-accept %",
                    low=0,
                    high=100,
                ),
            )
        s.rigs = rigs
