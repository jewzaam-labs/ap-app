"""Path expansion and rig discovery. No tkinter here."""

import logging
import os
import re
from dataclasses import dataclass, field

from ap_app import config

logger = logging.getLogger(__name__)
_VARIABLE = re.compile(r"%([^%\s]+)%")
MAX_PASSES = 5  # %REJECT_DIR% may name %DATA_ROOT% which may name %Dropbox%


def expand(text: str, names: dict[str, str]) -> tuple[str, list[str]]:
    """Replace %NAME% like cmd does; returns (text, names that stayed unknown).

    names (the other Config paths) win over the environment. Lookup ignores case,
    as on Windows, so the same file works on any OS."""
    lookup = {k.upper(): v for k, v in os.environ.items()}
    lookup.update({k.upper(): v for k, v in names.items()})
    unknown: list[str] = []

    def one(match: re.Match[str]) -> str:
        value = lookup.get(match.group(1).upper())
        if value is None or not value.strip():  # blank would expand to a root-like path
            unknown.append(match.group(1))
            return match.group(0)
        return value

    for _ in range(MAX_PASSES):
        unknown.clear()
        new = _VARIABLE.sub(one, text)
        if new == text:
            break
        text = new
    # A defined name still in the text after the passes means a cycle (%A% -> %B%
    # -> %A%) or nesting deeper than MAX_PASSES: report it, never keep it silently.
    unknown.extend(m for m in _VARIABLE.findall(text) if m.upper() in lookup)
    return text, sorted(set(unknown))


def describe_unresolved(name: str, names: dict[str, str]) -> str:
    """Plain words for a name expand() could not resolve."""
    lookup = {k.upper(): v for k, v in os.environ.items()}
    lookup.update({k.upper(): v for k, v in names.items()})
    value = lookup.get(name.upper())
    kind = "unknown" if value is None else "blank" if not value.strip() else "circular"
    return f"{kind} variable %{name}%"


def resolve_paths(raw: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Expand every Config path; returns (paths, problems in plain words)."""
    names = {config.PATH_VARIABLES[key]: value for key, value in raw.items()}
    resolved: dict[str, str] = {}
    problems: list[str] = []
    for key, value in raw.items():
        text, unknown = expand(value, names)
        resolved[key] = text
        if not value.strip():
            problems.append(f"{key}: not set")
        elif unknown:
            problems.append(f"{key}: {describe_unresolved(unknown[0], names)}")
    return resolved, problems


def read_rigs(data_root: str) -> tuple[list[str], str]:
    """Rig folders directly under data_root (names shaped <optic>@f<ratio>+<camera>)
    and an error text, empty when the folder was read."""
    try:
        entries = os.listdir(data_root)
    except OSError as exc:
        logger.warning("cannot read DATA_ROOT %s: %s", data_root, exc)
        return [], str(exc)
    return (
        sorted(
            name
            for name in entries
            if config.RIG_NAME.match(name)
            and os.path.isdir(os.path.join(data_root, name))
        ),
        "",
    )


def scan_rigs(data_root: str) -> list[str]:
    return read_rigs(data_root)[0]


@dataclass
class SyncPlan:
    """What a re-scan of DATA_ROOT changes: rigs found now, rigs no longer there."""

    new: list[str] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.new or self.gone)


def sync_plan(found: list[str], known: list[str]) -> SyncPlan:
    return SyncPlan(
        new=sorted(set(found) - set(known)), gone=sorted(set(known) - set(found))
    )
