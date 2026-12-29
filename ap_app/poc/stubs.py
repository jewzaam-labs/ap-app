"""Put stub tools in front of the real ones: the POCs never run a real tool."""

import os
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

STUB = Path(__file__).with_name("stub_tool.py")


def install(modules: Iterable[str]) -> tempfile.TemporaryDirectory[str]:
    """Copy the stub as <module>.py into a temp folder and prepend it to
    PYTHONPATH. Keep the returned object alive; closing it removes the folder."""
    folder = tempfile.TemporaryDirectory(prefix="ap-poc-stubs-")
    for module in set(modules):
        shutil.copy(STUB, Path(folder.name) / f"{module}.py")
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = folder.name + (os.pathsep + old if old else "")
    return folder
