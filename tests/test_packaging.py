"""Catches a data file being added without telling the Windows build about it."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "abmos_rta_coach"


def data_files():
    return [
        path.relative_to(ROOT / "src")
        for path in PACKAGE.rglob("*")
        if path.is_file() and path.suffix not in {".py", ".pyc"}
    ]


def test_windows_build_bundles_every_data_file():
    script = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
    assert data_files()
    for path in data_files():
        source = "src\\" + "\\".join(path.parts)
        target = "\\".join(path.parts[:-1])
        assert f'--add-data "{source};{target}"' in script, path


def test_build_script_has_windows_line_endings():
    raw = (ROOT / "build_windows.bat").read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")
