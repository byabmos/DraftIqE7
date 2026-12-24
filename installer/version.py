"""Writes the version into what the Windows builds need. Run by the two build scripts.

    python installer/version.py [folder]

It writes version_info.txt (the details Windows shows for the program file) and version.iss
(read by the installer script), so that no version number is ever typed a second time.
The default folder is build/release.
"""

import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = "DRAFTIQᴱ⁷"
PROGRAM = "DraftIqE7"


def read(source: Path = ROOT / "src" / "draftiqe7" / "__init__.py") -> tuple[str, str]:
    """(version, date), read as text so that nothing of the app is run."""
    text = source.read_text(encoding="utf-8")
    found = {name: re.search(rf'^{name} = "([^"]+)"$', text, re.MULTILINE)
             for name in ("__version__", "__date__")}
    if not all(found.values()):
        raise ValueError(f"No version and date in {source}")
    version, day = (match.group(1) for match in found.values())
    if not re.fullmatch(r"\d{1,5}(\.\d{1,5}){0,3}", version):
        raise ValueError(f"Windows needs a version of numbers and dots, not {version!r}")
    date.fromisoformat(day)
    return version, day


def four(version: str) -> tuple[int, int, int, int]:
    parts = [int(part) for part in version.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def version_info(version: str, day: str) -> str:
    """The file PyInstaller's --version-file takes."""
    numbers = four(version)
    strings = {
        "CompanyName": "Private household project",
        "FileDescription": PRODUCT,
        "FileVersion": version,
        "InternalName": PROGRAM,
        "LegalCopyright": "Private, not for distribution",
        "OriginalFilename": f"{PROGRAM}.exe",
        "ProductName": PRODUCT,
        "ProductVersion": f"{version} ({day})",
    }
    table = ",\n        ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
        {table}])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def installer_include(version: str, day: str) -> str:
    numbers = ".".join(str(part) for part in four(version))
    return (f'#define AppVersion "{version}"\n'
            f'#define AppDate "{day}"\n'
            f'#define AppNumbers "{numbers}"\n')


def write(folder: Path) -> tuple[str, str]:
    version, day = read()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "version_info.txt").write_text(version_info(version, day), encoding="utf-8")
    # Inno Setup reads a file without a byte order mark as the PC's own code page.
    (folder / "version.iss").write_text(installer_include(version, day), encoding="utf-8-sig")
    return version, day


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "release"
    number, released = write(target)
    print(f"Version {number} of {released}")
