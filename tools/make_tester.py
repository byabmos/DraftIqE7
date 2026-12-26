"""Makes the ZIP for the testers from the finished installer.

    python tools/make_tester.py

It takes dist/installer/DraftIqE7-Setup-<version>.exe and the two texts in installer/tester
and writes dist/tester/DraftIqE7-Tester-<version>.zip. Nothing else can get in: the list is
fixed. It refuses if one of the texts holds a secret or user data, or is not what it should
be. build_tester.bat checks the program itself first and then calls this.
"""

import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "installer"), str(ROOT / "src")]

import check_package  # noqa: E402
import version  # noqa: E402
from draftiqe7.edition import MARKER, is_marker  # noqa: E402

README = "READ ME FIRST.txt"
LEAST_INSTALLER = 5 * 1024 * 1024  # a smaller one was cut off


class Refused(Exception):
    """It must not be passed on."""


def judge(name: str, content: bytes) -> None:
    """Refuse whatever is not what its name says."""
    if name.endswith(".exe"):
        if not content.startswith(b"MZ") or len(content) < LEAST_INSTALLER:
            raise Refused(f"{name} is not a finished installer")
        return
    # Only our own texts are expected, so every other finding of the program's check counts.
    found = [one for one in check_package.judge(name, content, {})
             if not one.endswith("a data file that the app does not ship")]
    if found:
        raise Refused(found[0])
    if b"\0" in content or len(content) > 20_000:
        raise Refused(f"{name} is not one of our texts")


def make(installer: Path, texts: Path, target: Path) -> Path:
    """Write the ZIP under a temporary name, read it back, then give it its name."""
    number, _ = version.read()
    if installer.name != f"DraftIqE7-Setup-{number}.exe" or not installer.is_file():
        raise Refused(f"There is no installer of version {number}. Run build_windows.bat and "
                      "build_installer.bat first")
    if not is_marker(texts / MARKER):
        raise Refused(f"{MARKER} is missing or damaged in installer/tester")
    if not (texts / README).is_file():
        raise Refused(f"{README} is missing in installer/tester")
    parts = {path.name: path.read_bytes()
             for path in (texts / README, installer, texts / MARKER)}
    for name, content in parts.items():
        judge(name, content)
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"DraftIqE7-Tester-{number}.zip"
    partial = path.with_name(f"{path.name}.part")
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in parts.items():
                archive.writestr(name, content)
        with zipfile.ZipFile(partial) as archive:
            if archive.namelist() != list(parts) or archive.testzip() is not None:
                raise Refused("The ZIP could not be written correctly")
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    return path


def main() -> int:
    number, _ = version.read()
    try:
        path = make(ROOT / "dist" / "installer" / f"DraftIqE7-Setup-{number}.exe",
                    ROOT / "installer" / "tester", ROOT / "dist" / "tester")
    except (Refused, OSError) as error:
        print(f"REFUSED: {error}.")
        return 1
    print(f"Made {path.relative_to(ROOT)}: the readme, the installer and {MARKER}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
