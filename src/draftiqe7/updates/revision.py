"""Which updating code this is. The trial begins again when it changes.

The packaged app has no source files to compare, so their checksum is written down in
_revision.py. A test fails when it is out of date; `python -m draftiqe7.updates.revision`
renews it.
"""

import hashlib
from pathlib import Path

from draftiqe7.updates._revision import REVISION

_ROOT = Path(__file__).resolve().parent.parent
_TARGET = Path(__file__).with_name("_revision.py")
# RTA statistics are read in rta.py and statistics.py, the usual builds in the two builds.py.
# They are not part of the trial.
_LEFT_OUT = {_TARGET.name, "rta.py", "statistics.py", "builds.py"}


def files() -> list[Path]:
    """All code that collects, checks and installs hero data."""
    found = [*(_ROOT / "updates").glob("*.py"), *(_ROOT / "ingest").glob("*.py"),
             _ROOT / "models" / "hero.py", _ROOT / "data_pack.py"]
    return sorted(path for path in found if path.name not in _LEFT_OUT)


def computed() -> str:
    checksum = hashlib.sha256()
    for path in files():
        checksum.update(path.relative_to(_ROOT).as_posix().encode())
        # Git may give the files Windows line ends.
        checksum.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return checksum.hexdigest()[:16]


def main() -> None:
    _TARGET.write_text(f'"""Written by revision.py."""\n\nREVISION = "{computed()}"\n',
                       encoding="utf-8", newline="\n")


__all__ = ["REVISION", "computed", "files", "main"]

if __name__ == "__main__":
    main()
