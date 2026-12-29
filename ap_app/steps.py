"""The fixed checklist: steps 2a..2g, mirroring the owner's scripts in
docs/reference-scripts/. A step is data plus a builder that turns Settings into the
tool commands to run. No tkinter here."""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from ap_app import config, paths
from ap_app.settings import RigSettings, Settings

DRYRUN_FLAG = "--dryrun"  # every ap-* tool spells it this way


def python_executable() -> str:
    """The interpreter running this app; python.exe when started as pythonw.exe."""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        return os.path.join(os.path.dirname(exe), "python.exe")
    return exe


@dataclass(frozen=True)
class Command:
    """One tool run: `python -m <module> <args>`. Never a shell, never PATH."""

    label: str
    module: str
    args: tuple[str, ...]
    # The tool shows a full-screen picker (questionary) that needs a real console.
    needs_console: bool = False

    def argv(self, *, dryrun: bool) -> list[str]:
        argv = [python_executable(), "-m", self.module, *self.args]
        return argv + [DRYRUN_FLAG] if dryrun else argv


@dataclass
class Plan:
    """What a step would run now, and why it cannot."""

    commands: list[Command] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class Context:
    """Settings with the paths resolved, handed to the step builders."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._paths, bad = paths.resolve_paths(settings.raw_paths())
        self._names = {config.PATH_VARIABLES[k]: v for k, v in self._paths.items()}
        self._bad = {item.split(":")[0]: item for item in bad}
        self.problems: list[str] = []

    def problem(self, text: str) -> None:
        """Record a problem once, however often a builder asks."""
        if text not in self.problems:
            self.problems.append(text)

    def path(self, key: str) -> str:
        if key in self._bad:
            self.problem(self._bad[key])
        return self._paths[key]

    def expand(self, text: str) -> str:
        """Expand %NAME% in a free-form path setting (the optional discover paths)."""
        text, unknown = paths.expand(text, self._names)
        if unknown:
            why = paths.describe_unresolved(unknown[0], self._names)
            self.problem(f"{why} in '{text}'")
        return text

    def cal_out(self, kind: str) -> str:
        """Work folder for bias, dark or flat masters."""
        return os.path.join(self.path("cal_output"), kind)

    def rigs(self) -> list[tuple[str, RigSettings, str]]:
        """Enabled rigs: (name, settings, rig folder)."""
        root = self.path("data_root")
        names = self.settings.enabled_rigs()
        for name in names:
            if not config.RIG_NAME.match(name):
                self.problem(f"rig '{name}': not a valid rig folder name")
        return [
            (name, self.settings.rigs[name], os.path.join(root, name))
            for name in names
            if config.RIG_NAME.match(name)
        ]

    def keys(self, name: str) -> tuple[str, ...]:
        keys = getattr(self.settings, name)
        if not keys:
            self.problem(f"{name}: no header keys set")
        return tuple(keys)


def _preserve(ctx: Context, what: str, directory: str, keys: str) -> Command:
    return Command(
        f"preserve header: {what}",
        "ap_preserve_header",
        (directory, "--include", *ctx.keys(keys)),
    )


def _strip(ctx: Context, what: str, directory: str) -> Command:
    return Command(
        f"remove OBJECT/RA/DEC from {what} master",
        "ap_preserve_header",
        (directory, "--remove", *ctx.keys("keys_remove")),
    )


def _create(ctx: Context, kind: str, source: str, *extra: str) -> Command:
    return Command(
        f"create {kind.upper()} master",
        "ap_create_master",
        (source, ctx.cal_out(kind), "--pixinsight-binary", ctx.path("pixinsight"))
        + extra,
    )


def _to_library(ctx: Context, kind: str) -> Command:
    return Command(
        f"copy {kind.upper()} master to library",
        "ap_move_master_to_library",
        (os.path.join(ctx.cal_out(kind), "master"), ctx.path("cal_library")),
    )


def _cull(ctx: Context, name: str, rig: RigSettings, folder: str) -> list[Command]:
    blink, reject = os.path.join(folder, config.BLINK_DIR), ctx.path("reject_dir")
    passes = (
        ("RMS", "--max-rms", rig.max_rms, rig.rms_accept_percent),
        ("HFR", "--max-hfr", rig.max_hfr, rig.hfr_accept_percent),
    )
    return [
        Command(
            f"cull {what} for {name}",
            "ap_cull_light",
            (blink, reject, flag, f"{limit:g}", "--auto-accept-percent", f"{pct:g}"),
        )
        for what, flag, limit, pct in passes
        if limit is not None
    ]


def build_prepare(ctx: Context) -> list[Command]:
    s, light = ctx.settings, ctx.path("raw_light")
    commands: list[Command] = []
    pair = (s.discover_source.strip(), s.discover_reference.strip())
    if any(pair) and not all(pair):
        ctx.problem(
            "discover target names: set both source and reference, or neither (Config)"
        )
    if all(pair):
        commands.append(
            Command(
                "discover target names",
                "ap_discover_targetname",
                (
                    ctx.expand(s.discover_source),
                    ctx.expand(s.discover_reference),
                    "--max-separation",
                    f"{s.discover_max_separation:g}",
                ),
            )
        )
    commands.append(_preserve(ctx, "LIGHT", light, "keys_light"))
    commands.append(
        Command(
            "move LIGHT to blink",
            "ap_move_raw_light_to_blink",
            (light, ctx.path("data_root"), "--unknown-target", s.unknown_target),
        )
    )
    for name, rig, folder in ctx.rigs():
        commands.extend(_cull(ctx, name, rig, folder))
    return commands


def build_masters(ctx: Context) -> list[Command]:
    lib = ctx.path("cal_library")
    flat_extra = (
        "--bias-master-dir",
        os.path.join(lib, "MASTER BIAS"),
        "--dark-master-dir",
        os.path.join(lib, "MASTER DARK"),
    )
    return [
        _preserve(ctx, "BIAS", ctx.path("raw_bias"), "keys_bias_dark"),
        _preserve(ctx, "DARK", ctx.path("raw_dark"), "keys_bias_dark"),
        _preserve(ctx, "FLAT", ctx.path("raw_flat"), "keys_flat"),
        _create(ctx, "bias", ctx.path("raw_bias")),
        _create(ctx, "dark", ctx.path("raw_dark")),
        _strip(ctx, "BIAS", os.path.join(ctx.cal_out("bias"), "master")),
        _strip(ctx, "DARK", os.path.join(ctx.cal_out("dark"), "master")),
        _to_library(ctx, "bias"),
        _to_library(ctx, "dark"),
        _create(ctx, "flat", ctx.path("raw_flat"), *flat_extra),
        _strip(ctx, "FLAT", os.path.join(ctx.cal_out("flat"), "master")),
        _to_library(ctx, "flat"),
    ]


def build_copy(ctx: Context) -> list[Command]:
    library = ctx.path("cal_library")
    return [
        Command(
            f"copy masters to {name}",
            "ap_copy_master_to_blink",
            (
                library,
                os.path.join(folder, config.BLINK_DIR),
                "--flat-state",
                os.path.join(folder, config.FLAT_STATE_FILE),
            ),
            needs_console=True,
        )
        for name, _, folder in ctx.rigs()
    ]


def build_empty(ctx: Context) -> list[Command]:
    keep = ("--recursive", "--exclude-regex", config.EXCLUDE_KEEP_REGEX)
    return [
        Command(f"empty {what}", "ap_empty_directory", (ctx.path(key), *keep))
        for what, key in (
            ("RAW bias", "raw_bias"),
            ("RAW dark", "raw_dark"),
            ("RAW flat", "raw_flat"),
            ("calibration output", "cal_output"),
        )
    ]


def build_to_data(ctx: Context) -> list[Command]:
    return [
        Command(
            f"move {name} to data",
            "ap_move_light_to_data",
            (
                os.path.join(folder, config.BLINK_DIR),
                os.path.join(folder, config.DATA_DIR),
            ),
        )
        for name, _, folder in ctx.rigs()
    ]


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    description: str
    build: Callable[[Context], list[Command]] | None = None  # None: a manual step
    per_rig: bool = False  # runs for enabled rigs only
    destructive: bool = False  # asks before Run

    @property
    def manual(self) -> bool:
        return self.build is None


STEPS: tuple[Step, ...] = tuple(
    sorted(
        (
            Step(
                "2a",
                "PREPARE move and cull",
                "Preserve header keys on RAW lights, move them to each rig's "
                "10_Blink, then cull poor frames for the enabled rigs (RMS pass, "
                "then HFR pass). Culling asks per folder unless it is under the "
                "auto-accept percent: answer in the box under the output.",
                build_prepare,
            ),
            Step(
                "2b",
                "MANUAL blink all the FLATS",
                "Blink all the FLATS. Tick the step when done.",
            ),
            Step(
                "2c",
                "INTEGRATE & STASH bias, dark, and flats",
                "Preserve header keys, build the bias, dark and flat masters in "
                "PixInsight, strip OBJECT/RA/DEC and copy them to the library.",
                build_masters,
            ),
            Step(
                "2d",
                "MANUAL blink all the LIGHTS",
                "Blink all the LIGHTS. Tick the step when done.",
            ),
            Step(
                "2e",
                "PREPARE copy bias, darks and flats",
                "Copy library masters into each enabled rig's 10_Blink. The tool "
                "may show a flat-date picker, so it runs in its own console window.",
                build_copy,
                per_rig=True,
            ),
            Step(
                "2f",
                "DELETE RAW and WBPP calibration",
                "Empty the RAW bias, dark and flat folders and the calibration "
                "output (files named .keep stay). Deletes files: Run asks first.",
                build_empty,
                destructive=True,
            ),
            Step(
                "2g",
                "PREPARE move BLINK to DATA",
                "Move each enabled rig's 10_Blink to its 20_Data. The database, "
                "summary and report scripts from 2g.bat are not part of this app.",
                build_to_data,
                per_rig=True,
            ),
        ),
        key=lambda step: step.id,
    )
)


def make_plan(step: Step, settings: Settings) -> Plan:
    """The commands a step would run with these settings, or why it cannot run."""
    if step.build is None:
        return Plan()
    ctx = Context(settings)
    commands = step.build(ctx)
    problems = list(ctx.problems)
    if step.per_rig and not commands and not problems:
        problems.append("no rig is enabled (Rigs tab)")
    return Plan(commands=[] if problems else commands, problems=problems)
