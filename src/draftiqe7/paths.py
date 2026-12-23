"""Where user data lives. Never beside the program, so reinstalling keeps it."""

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from draftiqe7.branding import LEGACY_SLUG, SLUG

# The second name is from before the rebrand and still honoured.
OVERRIDES = ("DRAFTIQE7_DATA_DIR", "ABMOS_DATA_DIR")


def _override(env: Mapping[str, str]) -> str | None:
    return next((env[name] for name in OVERRIDES if env.get(name)), None)


def _root(env: Mapping[str, str], platform: str) -> Path:
    if platform == "win32":
        base = env.get("LOCALAPPDATA")
        return Path(base) if base else Path.home() / "AppData" / "Local"
    # Non-Windows paths are for development only.
    base = env.get("XDG_DATA_HOME")
    return Path(base) if base else Path.home() / ".local" / "share"


def data_dir(env: Mapping[str, str] | None = None, platform: str | None = None) -> Path:
    env = os.environ if env is None else env
    chosen = _override(env)
    if chosen:
        return Path(chosen)
    return _root(env, sys.platform if platform is None else platform) / SLUG


def legacy_data_dir(env: Mapping[str, str] | None = None, platform: str | None = None) -> Path | None:
    """The pre-rebrand folder, or None when the user chose the folder themselves."""
    env = os.environ if env is None else env
    if _override(env):
        return None
    return _root(env, sys.platform if platform is None else platform) / LEGACY_SLUG
