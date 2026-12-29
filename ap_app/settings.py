"""Settings: a dataclass with atomic JSON I/O.

The file holds work the user built (paths, rigs, thresholds), so a damaged file
is never replaced silently: it is copied to settings.json.bad-<time>, and the
warnings tell the user what was lost. See standards/python/settings-persistence.md."""

import json
import math
import logging
import shutil
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from ap_app import config

logger = logging.getLogger(__name__)


def _keys(values: list[str]) -> list[str]:
    return list(values)


@dataclass
class RigSettings:
    """One rig: whether the per-rig steps run for it, and its cull thresholds."""

    enabled: bool = False
    max_rms: float | None = config.DEFAULT_MAX_RMS  # None: skip the RMS pass
    rms_accept_percent: float = config.DEFAULT_RMS_ACCEPT_PERCENT
    max_hfr: float | None = config.DEFAULT_MAX_HFR  # None: skip the HFR pass
    hfr_accept_percent: float = config.DEFAULT_HFR_ACCEPT_PERCENT


@dataclass
class Settings:
    version: int = config.SETTINGS_VERSION
    raw_light: str = config.DEFAULT_PATHS["raw_light"]
    raw_bias: str = config.DEFAULT_PATHS["raw_bias"]
    raw_dark: str = config.DEFAULT_PATHS["raw_dark"]
    raw_flat: str = config.DEFAULT_PATHS["raw_flat"]
    data_root: str = config.DEFAULT_PATHS["data_root"]
    reject_dir: str = config.DEFAULT_PATHS["reject_dir"]
    cal_library: str = config.DEFAULT_PATHS["cal_library"]
    cal_output: str = config.DEFAULT_PATHS["cal_output"]
    pixinsight: str = config.DEFAULT_PATHS["pixinsight"]
    unknown_target: str = config.DEFAULT_UNKNOWN_TARGET
    # Optional step 2a part 1: leave both empty to skip it
    discover_source: str = ""
    discover_reference: str = ""
    discover_max_separation: float = config.DEFAULT_DISCOVER_MAX_SEPARATION
    keys_light: list[str] = field(
        default_factory=lambda: _keys(config.DEFAULT_KEYS_LIGHT)
    )
    keys_bias_dark: list[str] = field(
        default_factory=lambda: _keys(config.DEFAULT_KEYS_BIAS_DARK)
    )
    keys_flat: list[str] = field(
        default_factory=lambda: _keys(config.DEFAULT_KEYS_FLAT)
    )
    keys_remove: list[str] = field(
        default_factory=lambda: _keys(config.DEFAULT_KEYS_REMOVE)
    )
    rigs: dict[str, RigSettings] = field(default_factory=dict)
    done: list[str] = field(default_factory=list)  # checked-off step ids
    geometry: str = ""

    def raw_paths(self) -> dict[str, str]:
        return {key: getattr(self, key) for key in config.DEFAULT_PATHS}

    def enabled_rigs(self) -> list[str]:
        return sorted(name for name, rig in self.rigs.items() if rig.enabled)


def default_path() -> Path:
    return Path(config.DEFAULT_SETTINGS_PATH)


def _is_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return not isinstance(value, float) or math.isfinite(value)  # JSON allows NaN


def _field_ok(default: Any, value: Any) -> bool:
    """Same type as the default; bool is not an int and an int is a fine float."""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, float):
        return _is_number(value)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, list):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    return isinstance(value, type(default))


def _rig_from(raw: Any, dropped: list[str], name: str) -> RigSettings:
    rig = RigSettings()
    if not isinstance(raw, dict):
        dropped.append(f"rig '{name}': not an object, defaults used")
        return rig
    for f in fields(RigSettings):
        if f.name not in raw:
            continue
        value = raw[f.name]
        optional = f.name in ("max_rms", "max_hfr")
        if (optional and value is None) or _field_ok(getattr(rig, f.name), value):
            setattr(rig, f.name, float(value) if _is_number(value) else value)
        else:
            dropped.append(f"rig '{name}': bad value for {f.name}, default used")
    for key in raw.keys() - {f.name for f in fields(RigSettings)}:
        dropped.append(f"rig '{name}': unknown key '{key}'")
    return rig


def backup_unusable(target: Path) -> Path | None:
    """Copy a file that could not be used to <name>.bad-<timestamp>; None on failure."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = target.with_name(f"{target.name}.bad-{stamp}")
    try:
        shutil.copy2(target, backup)
    except OSError as exc:
        logger.error("could not back up %s: %s", target, exc)
        return None
    logger.warning("settings unusable, backed up to %s", backup)
    return backup


def _unusable(target: Path, why: str) -> tuple[Settings, list[str]]:
    backup = backup_unusable(target)
    where = f"saved a copy as {backup.name}" if backup else "could NOT save a copy"
    message = f"{target.name} was not used ({why}); {where}. Defaults loaded."
    logger.warning("%s", message)
    return Settings(), [message]


def load_settings(path: Path | None = None) -> tuple[Settings, list[str]]:
    """Load settings; returns (settings, warnings to show the user)."""
    target = path or default_path()
    if not target.exists():
        return Settings(), []  # first launch
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _unusable(target, f"unreadable: {exc}")
    if not isinstance(raw, dict):
        return _unusable(target, "the top level must be an object")
    version = raw.get("version", 1)
    if not isinstance(version, int) or version > config.SETTINGS_VERSION:
        return _unusable(target, f"written by a newer version ({version!r})")

    settings, dropped = Settings(), []
    known = {f.name for f in fields(Settings)}
    for f in fields(Settings):
        if f.name not in raw or f.name in ("rigs", "version"):
            continue
        if _field_ok(getattr(settings, f.name), raw[f.name]):
            value = raw[f.name]
            setattr(settings, f.name, float(value) if f.type is float else value)
        else:
            dropped.append(f"bad value for '{f.name}', default used")
    rigs = raw.get("rigs", {})
    if isinstance(rigs, dict):
        for name, entry in rigs.items():
            if config.RIG_NAME.match(name):
                settings.rigs[name] = _rig_from(entry, dropped, name)
            else:
                dropped.append(f"rig '{name}': not a valid rig folder name, dropped")
    else:
        dropped.append("'rigs' is not an object, no rigs loaded")
    dropped.extend(f"unknown key '{k}'" for k in sorted(raw.keys() - known))
    if not dropped:
        return settings, []
    for item in dropped:
        logger.warning("settings %s: %s", target.name, item)
    backup = backup_unusable(target)
    where = f"A copy was saved as {backup.name}." if backup else "No copy was saved."
    return settings, [f"Some of {target.name} was not used. {where}"] + dropped


def save_settings(settings: Settings, path: Path | None = None) -> None:
    """Atomically write settings; raises OSError after removing the temp file."""
    target = path or default_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(asdict(settings), indent=2, ensure_ascii=False)
    tmp = target.with_suffix(".tmp")
    try:
        tmp.write_text(data + "\n", encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        logger.error("failed to save settings: %s", exc)
        try:
            tmp.unlink(missing_ok=True)
        except OSError as unlink_exc:
            logger.warning("could not remove %s: %s", tmp, unlink_exc)
        raise
