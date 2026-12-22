"""Where user data lives. Never beside the program, so reinstalling keeps it."""

import os
import sys
from collections.abc import Mapping
from pathlib import Path


def data_dir(env: Mapping[str, str] | None = None, platform: str | None = None) -> Path:
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform

    if env.get("ABMOS_DATA_DIR"):
        return Path(env["ABMOS_DATA_DIR"])
    if platform == "win32":
        base = env.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / "AbmosRTACoach"
    # Non-Windows paths are for development only.
    base = env.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "AbmosRTACoach"
