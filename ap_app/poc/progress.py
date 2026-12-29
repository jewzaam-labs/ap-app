"""Parse the tools' tqdm bars (stderr) and aggregate them per step. No tkinter.

The bar regex follows ap-ui's progress.py; the bar glyphs vary, so it matches loosely.
"""

import re
from dataclasses import dataclass

# "Moving LIGHT files:  45%|####5     | 9/20 [00:03<00:04,  2.9it/s]"
TQDM = re.compile(
    r"^\s*(?P<desc>.*?)\s*:?\s*(?P<pct>\d{1,3})%\|.*\|\s*(?P<n>\d+)/(?P<total>\d+)"
    r"\s*(?:\[(?P<timing>[^\]]*)\])?\s*$"
)


@dataclass(frozen=True)
class Bar:
    desc: str
    n: int
    total: int
    timing: str = ""

    @property
    def fraction(self) -> float:
        return min(1.0, self.n / self.total) if self.total else 0.0

    @property
    def eta(self) -> str:
        """Time left as tqdm prints it ('00:04'), '' when unknown."""
        m = re.search(r"<\s*([0-9:?]+)", self.timing)
        return "" if not m or "?" in m[1] else m[1]


def parse(line: str) -> Bar | None:
    m = TQDM.match(line.rstrip())
    if not m or not int(m["total"]):
        return None
    desc = m["desc"] or "Working"
    return Bar(desc, int(m["n"]), int(m["total"]), (m["timing"] or "").strip())


class StepProgress:
    """Progress of one UI row: `n_subs` commands in a row, each showing up to
    `bars_expected` tqdm bars. Fed by engine events; the UI only reads it."""

    def __init__(self, n_subs: int, bars_expected: int = 1) -> None:
        self.n_subs = max(1, n_subs)
        self.bars_expected = max(1, bars_expected)
        self.done = 0
        self.running = False
        self.order: list[str] = []  # bar descriptions, in order of first sight
        self.bars: dict[str, Bar] = {}
        self.latest: Bar | None = None

    def sub_started(self) -> None:
        self.running = True
        self.order.clear()
        self.bars.clear()
        self.latest = None

    def sub_finished(self) -> None:
        self.running = False
        self.done += 1

    def feed(self, bar: Bar) -> None:
        if bar.desc not in self.bars:
            self.order.append(bar.desc)
        self.bars[bar.desc] = bar
        self.latest = bar

    @property
    def label(self) -> str:
        """'k/n': the sub-step running now (n/n when all are done)."""
        return f"{min(self.done + self.running, self.n_subs)}/{self.n_subs}"

    @property
    def bar_fraction(self) -> float:
        """Progress of the running sub-step over all its expected bars."""
        if not self.latest:
            return 0.0
        index = self.order.index(self.latest.desc)
        slots = max(self.bars_expected, index + 1)
        return min(1.0, (index + self.latest.fraction) / slots)

    @property
    def fraction(self) -> float:
        """Meta bar: finished sub-steps plus the running one's share."""
        return min(1.0, (self.done + self.bar_fraction) / self.n_subs)

    @property
    def eta(self) -> str:
        """Time left, read from the last expected bar (usually the longest),
        or from the newest bar until that one has appeared."""
        if len(self.order) >= self.bars_expected:
            return self.bars[self.order[self.bars_expected - 1]].eta
        return self.latest.eta if self.latest else ""
