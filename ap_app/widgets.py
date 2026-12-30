"""Shared look and small helpers for the views."""

import sys
from typing import Literal
import tkinter as tk
from tkinter import ttk

GREEN, RED, GREY = "#1a7f37", "#b42318", "#6b6b6b"
ODD_BG, EDITED = "#f3f6fa", "#fff2b3"
FONT_FAMILY = "Segoe UI" if sys.platform == "win32" else "Helvetica"
MONO_FAMILY = "Consolas" if sys.platform == "win32" else "Courier"
FONT_BOLD = (FONT_FAMILY, 9, "bold")
CHECKED, UNCHECKED = "☑", "☐"  # BMP characters render everywhere


def scrolled_text(
    parent: tk.Misc,
    *,
    height: int,
    mono: bool = True,
    wrap: Literal["none", "char", "word"] = "word",
) -> tk.Text:
    """A read-only Text with a scrollbar (plain tk: the themed one is a hairline)."""
    frame = ttk.Frame(parent)
    text = tk.Text(
        frame,
        height=height,
        wrap=wrap,
        state="disabled",
        font=(MONO_FAMILY if mono else FONT_FAMILY, 10),
        relief="flat",
        borderwidth=1,
        highlightthickness=1,
        highlightbackground="#c8c8c8",
    )
    bar = tk.Scrollbar(frame, command=text.yview, width=16)
    text.config(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    frame.pack(fill="both", expand=True)
    text.frame = frame  # type: ignore[attr-defined]
    return text


def set_text(text: tk.Text, content: str) -> None:
    text.config(state="normal")
    text.delete("1.0", "end")
    text.insert("1.0", content)
    text.config(state="disabled")


def append_text(text: tk.Text, content: str, *, tag: str | None = None) -> None:
    """Append and keep the view at the end (the live output pane)."""
    text.config(state="normal")
    text.insert("end", content, tag or ())
    text.config(state="disabled")
    text.see("end")
