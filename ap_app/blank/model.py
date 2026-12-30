"""The pipeline the user builds: tool catalogue, steps, save/load, cull passes.
No tkinter. `to_engine` turns the steps into the POC engine's Pipeline."""

import itertools
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ap_app.poc import engine

METRICS = ("rms", "hfr")
FILE_INPUTS = {"PIXINSIGHT"}  # picked as a file, the rest are folders
_uids = itertools.count(1)


@dataclass(frozen=True)
class Tool:
    key: str  # also the python module
    title: str
    summary: str
    inputs: tuple[str, ...]  # env-style names asked when the step is added
    args: tuple[str, ...]  # %NAME% placeholders filled from the inputs
    bars: int = 1  # tqdm bars the tool prints


MANUAL = "manual"
TOOLS = (
    Tool(
        "ap_preserve_header",
        "Preserve headers",
        "Keep FITS header values safe.",
        ("RAW_LIGHT",),
        ("%RAW_LIGHT%", "--include", "INSTRUME", "OFFSET", "READOUTM", "GAIN"),
    ),
    Tool(
        "ap_move_raw_light_to_blink",
        "Sort lights into Blink",
        "Sort new lights into Blink folders.",
        ("RAW_LIGHT", "DATA_ROOT"),
        ("%RAW_LIGHT%", "%DATA_ROOT%", "--unknown-target", "UNKNOWN"),
    ),
    Tool(
        "ap_cull_light",
        "Cull poor frames",
        "Reject poor frames by RMS or HFR.",
        ("BLINK_DIR", "REJECT_DIR"),
        (),  # built from the passes
    ),
    Tool(
        "ap_create_master",
        "Create masters",
        "Build master bias, dark or flat via PixInsight.",
        ("RAW_CAL", "CAL_OUTPUT", "PIXINSIGHT"),
        ("%RAW_CAL%", "%CAL_OUTPUT%", "--pixinsight-binary", "%PIXINSIGHT%"),
        bars=2,
    ),
    Tool(
        "ap_move_master_to_library",
        "Masters to library",
        "Move finished masters into the library.",
        ("CAL_OUTPUT", "CAL_LIBRARY"),
        ("%CAL_OUTPUT%", "%CAL_LIBRARY%"),
    ),
    Tool(
        "ap_copy_master_to_blink",
        "Copy masters to Blink",
        "Copy matching masters next to the lights.",
        ("CAL_LIBRARY", "BLINK_DIR"),
        ("%CAL_LIBRARY%", "%BLINK_DIR%"),
    ),
    Tool(
        "ap_move_light_to_data",
        "Move lights to Data",
        "Move accepted lights from Blink to Data.",
        ("BLINK_DIR", "DATA_DIR"),
        ("%BLINK_DIR%", "%DATA_DIR%"),
    ),
    Tool(
        "ap_empty_directory",
        "Empty a folder",
        "Delete everything inside a folder.",
        ("EMPTY_DIR",),
        ("%EMPTY_DIR%", "--recursive"),
    ),
)
BY_KEY = {t.key: t for t in TOOLS}
MANUAL_TITLE = "Manual step"
MANUAL_SUMMARY = "Checklist reminder: the run pauses until you press Done."


@dataclass
class Pass:
    """One ap_cull_light run: reject frames whose metric is above `max`; the
    tool asks before accepting when more than `accept` percent would go."""

    metric: str = "rms"
    max: float = 2.0
    accept: int = 10

    def __post_init__(self) -> None:
        if self.metric not in METRICS:
            raise ValueError(f"metric must be one of {', '.join(METRICS)}")
        self.max = float(self.max)
        self.accept = int(self.accept)
        if self.max <= 0 or not 0 <= self.accept <= 100:
            raise ValueError("max must be above 0 and accept between 0 and 100")

    def label(self) -> str:
        return f"{self.metric.upper()} up to {self.max:g}, accept {self.accept}%"


def default_passes() -> list[Pass]:
    return [Pass("rms", 99.0, 100), Pass("rms", 2.0, 10)]


@dataclass
class Step:
    tool: str  # a Tool.key or MANUAL
    text: str = ""  # manual: what to do
    passes: list[Pass] = field(default_factory=list)  # cull only
    uid: int = field(default_factory=lambda: next(_uids), compare=False)

    @property
    def title(self) -> str:
        return MANUAL_TITLE if self.tool == MANUAL else BY_KEY[self.tool].title

    @property
    def inputs(self) -> tuple[str, ...]:
        return () if self.tool == MANUAL else BY_KEY[self.tool].inputs


@dataclass
class Pipeline:
    steps: list[Step] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)

    def add(
        self, tool: str, values: dict[str, str] | None = None, text: str = ""
    ) -> Step:
        if tool != MANUAL and tool not in BY_KEY:
            raise ValueError(f"unknown tool '{tool}'")
        step = Step(tool, text, default_passes() if tool == "ap_cull_light" else [])
        if tool == MANUAL and not text.strip():
            raise ValueError("a manual step needs a text")
        self.env.update(values or {})
        self.steps.append(step)
        return step

    def remove(self, index: int) -> None:
        del self.steps[index]

    def move(self, index: int, target: int) -> None:
        """Put the step at `index` at position `target` (others shift)."""
        self.steps.insert(target, self.steps.pop(index))

    def summary(self, step: Step) -> str:
        if step.tool == MANUAL:
            return step.text
        if step.tool == "ap_cull_light":
            return " then ".join(p.label() for p in step.passes) or "No passes"
        first = step.inputs[0]
        return f"{first}: {self.env.get(first, '')}"

    # ---- file ----
    def save(self, path: Path) -> None:
        used = {k for s in self.steps for k in s.inputs}
        steps: list[dict[str, Any]] = []
        for s in self.steps:
            d: dict[str, Any] = {"tool": s.tool}
            if s.tool == MANUAL:
                d["text"] = s.text
            if s.passes:
                d["passes"] = [vars(p) for p in s.passes]
            steps.append(d)
        data = {"env": {k: v for k, v in self.env.items() if k in used}, "steps": steps}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> "Pipeline":
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            pipe = cls(env={str(k): str(v) for k, v in data["env"].items()})
            for d in data["steps"]:
                step = pipe.add(d["tool"], text=d.get("text", ""))
                if "passes" in d:
                    step.passes = [Pass(**p) for p in d["passes"]]
            return pipe
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise engine.PipelineError(f"{path}: {exc}") from exc

    # ---- run ----
    def to_engine(self, steps: list[Step] | None = None) -> engine.Pipeline:
        """The engine pipeline for `steps` (default all); %NAME% is filled by
        the engine from `env`, so a missing input fails before anything runs."""
        out: list[engine.Step] = []
        for s in steps if steps is not None else self.steps:
            if s.tool == MANUAL:
                out.append(engine.Step("manual", s.title, text=s.text))
                continue
            tool = BY_KEY[s.tool]
            if s.tool == "ap_cull_light":
                cmds = tuple(
                    engine.Cmd(
                        f"Pass {i}: {p.metric.upper()}",
                        s.tool,
                        (
                            "%BLINK_DIR%",
                            "%REJECT_DIR%",
                            f"--max-{p.metric}",
                            f"{p.max:g}",
                            "--auto-accept-percent",
                            str(p.accept),
                        ),
                    )
                    for i, p in enumerate(s.passes, 1)
                )
            else:
                cmds = (engine.Cmd(tool.title, s.tool, tool.args),)
            out.append(
                engine.Step(
                    "command",
                    s.title,
                    cmds=cmds,
                    progress_bars=tool.bars,
                    group=len(cmds) > 1,
                )
            )
        return engine.Pipeline(dict(self.env), out)
