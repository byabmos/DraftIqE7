"""Catches a data file being added without telling the Windows build about it."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "draftiqe7"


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


def test_scripts_have_windows_line_endings():
    for script in ROOT.glob("*.bat"):
        raw = script.read_bytes()
        assert raw.count(b"\r\n") == raw.count(b"\n") > 5, script


def test_no_hero_data_or_pictures_are_in_the_repository():
    allowed = {"icon.png", "draft_screen.png"}
    for pattern in ("*.png", "*.jpg", "*.webp", "*.zip", "heroes*.json"):
        found = {path.name for path in ROOT.rglob(pattern)
                 if not {".venv", "build", "dist", ".git"} & set(path.relative_to(ROOT).parts)}
        assert found <= allowed, found
