"""Constants and defaults. No tkinter here."""

import os
import re

APP_DIR_NAME = "ap-app"
SETTINGS_FILE = "settings.json"
SETTINGS_VERSION = 1  # bump for any change an older build cannot read
EXIT_SUCCESS, EXIT_ERROR = 0, 1

# Defaults mirror the owner's scripts in docs/reference-scripts/.
DEFAULT_RAW_ROOT = r"%Dropbox%\Family Room\Astrophotography\RAW"
DEFAULT_PATHS = {
    "raw_light": DEFAULT_RAW_ROOT + r"\LIGHT",
    "raw_bias": DEFAULT_RAW_ROOT + r"\BIAS",
    "raw_dark": DEFAULT_RAW_ROOT + r"\DARK",
    "raw_flat": DEFAULT_RAW_ROOT + r"\FLAT",
    "data_root": r"F:\Astrophotography\Data",
    "reject_dir": r"%DATA_ROOT%\_Rejects\00_Reject_ap-cull-light",
    "cal_library": r"%Dropbox%\Family Room\Astrophotography\Data\_Library",
    "cal_output": r"D:\WBPP\_calibration",
    "pixinsight": r"C:\Program Files\PixInsight\bin\PixInsight.exe",
}
# Config field -> the %NAME% other paths use for it (like `set` in the .bat files)
PATH_VARIABLES = {key: key.upper() for key in DEFAULT_PATHS}

DEFAULT_KEYS_LIGHT = ["INSTRUME", "OFFSET", "READOUTM", "GAIN", "OBJECT"]
DEFAULT_KEYS_BIAS_DARK = ["INSTRUME", "OFFSET", "READOUTM", "GAIN"]
DEFAULT_KEYS_FLAT = ["INSTRUME", "OFFSET", "READOUTM", "GAIN", "FILTER"]
DEFAULT_KEYS_REMOVE = ["OBJECT", "RA", "OBJCTRA", "DEC", "OBJCTDEC"]
DEFAULT_UNKNOWN_TARGET = "UNKNOWN"
DEFAULT_DISCOVER_MAX_SEPARATION = 0.5

# Per-rig cull thresholds (two passes, like the scripts): RMS first, then HFR.
DEFAULT_MAX_RMS = 2.0
DEFAULT_RMS_ACCEPT_PERCENT = 100.0
DEFAULT_MAX_HFR = 4.0
DEFAULT_HFR_ACCEPT_PERCENT = 10.0

# <optic>@f<ratio>+<camera>, e.g. C9E@f10.0+ZWO ASI2600MM Pro
# One path component: no separators anywhere, so a name can never leave DATA_ROOT.
RIG_NAME = re.compile(r"^[^@+\\/]+@f\d+(\.\d+)?\+[^\\/]+$")
BLINK_DIR = "10_Blink"
DATA_DIR = "20_Data"
FLAT_STATE_FILE = "flat-state.yaml"
EXCLUDE_KEEP_REGEX = r"\.keep"


def config_base() -> str:
    """%APPDATA% on Windows; ~/.config elsewhere (never the bare home folder)."""
    return os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")


DEFAULT_SETTINGS_PATH = os.path.join(config_base(), APP_DIR_NAME, SETTINGS_FILE)

DATA_LAYOUT_TEXT = r"""\
Data layout the tools assume today (read only)

RAW capture folders (set under Config):

    RAW\LIGHT      raw light frames, straight from the capture software
    RAW\BIAS       raw bias frames
    RAW\DARK       raw dark frames
    RAW\FLAT       raw flat frames

Data root (Config: DATA_ROOT). One folder per rig, created by the tools from
the image metadata. Do not create them by hand:

    <DATA_ROOT>\<rig>\10_Blink     lights waiting for blinking and culling
    <DATA_ROOT>\<rig>\20_Data      lights that passed, ready for processing
    <DATA_ROOT>\<rig>\flat-state.yaml   remembered flat dates for the rig
    <DATA_ROOT>\_Rejects\...        culled frames (not a rig; skipped by Sync)

Rig folder name:   <optic>@f<ratio>+<camera>
Example:           C9E@f10.0+ZWO ASI2600MM Pro

Calibration:

    Calibration output (Config: CAL_OUTPUT)    bias\, dark\, flat\ work folders
    Calibration library (Config: CAL_LIBRARY)  finished masters, by type

Flexible layouts (other folder names, other levels, per-target roots) are a
future item. v1 follows the layout above.
"""
