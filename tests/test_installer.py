"""The version, the self-check, the installer's script and the removal of unused Qt parts.

The installer itself can only be compiled and tried on Windows. These tests hold the promises
that can be read from its script.
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer

from draftiqe7 import __date__, __main__, __version__, edition

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "installer"))

import prune  # noqa: E402
import version  # noqa: E402

SCRIPT = (ROOT / "installer" / "draftiqe7.iss").read_text(encoding="utf-8-sig")


def section(name):
    return SCRIPT.split(f"\n[{name}]\n", 1)[1].split("\n[", 1)[0]


# One place for the version


def test_the_version_is_written_in_one_place():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__
    assert version.read() == (__version__, __date__)
    assert not re.search(r"\d+\.\d+\.\d+", SCRIPT.replace("10.0.17763", ""))


def test_windows_and_the_installer_are_given_the_version(tmp_path):
    number, day = version.write(tmp_path)
    details = (tmp_path / "version_info.txt").read_text(encoding="utf-8")
    assert f"StringStruct('FileVersion', '{number}')" in details and day in details
    compile(details, "version_info", "exec")  # PyInstaller reads it as Python
    raw = (tmp_path / "version.iss").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and f'AppVersion "{number}"'.encode() in raw
    assert version.four("1.2") == (1, 2, 0, 0)


def test_a_version_windows_cannot_take_is_refused(tmp_path):
    source = tmp_path / "__init__.py"
    source.write_text('__version__ = "1.0-beta"\n__date__ = "2026-12-24"\n', encoding="utf-8")
    with pytest.raises(ValueError):
        version.read(source)


# The installer's script


def test_it_installs_for_one_user_on_64_bit_windows():
    setup = section("Setup")
    for line in ("PrivilegesRequired=lowest", "ArchitecturesAllowed=x64compatible",
                 "MinVersion=10.0.17763", "DefaultDirName={localappdata}\\Programs\\",
                 "UninstallDisplayName=", "AppVersion={#AppVersion}"):
        assert line in setup, line
    assert "PrivilegesRequiredOverridesAllowed" not in setup
    assert 'Name: "desktopicon"' in section("Tasks") and "unchecked" in section("Tasks")
    assert "{autoprograms}" in section("Icons")


def test_it_takes_only_the_checked_program_and_downloads_nothing():
    files = [line for line in section("Files").splitlines() if line.startswith("Source:")]
    program, marker = files
    assert program == ('Source: "{#Built}\\*"; DestDir: "{app}"; '
                       "Flags: ignoreversion recursesubdirs createallsubdirs")
    # The small file of the testers is looked for beside the installer, on the tester's PC.
    assert marker == (
        f'Source: "{{src}}\\{edition.MARKER}"; DestDir: "{{localappdata}}\\{{#Program}}"; '
        "Flags: external skipifsourcedoesntexist ignoreversion uninsneveruninstall")
    assert not re.search(r"https?://|DownloadTemporaryFile|CreateDownloadPage|keymaker", SCRIPT)


def test_the_saved_data_is_removed_only_if_the_player_says_so():
    assert "[UninstallDelete]" not in SCRIPT
    deleted = section("InstallDelete")
    assert '"{app}\\_internal"' in deleted and "localappdata" not in deleted
    code = section("Code")
    assert code.count("DelTree(") == 1
    question = code[code.index("Also delete your saved data?"):code.index("DelTree(")]
    assert "MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES" in question


def test_it_looks_for_the_running_app_where_the_app_locks():
    code = section("Code")
    main = (ROOT / "src" / "draftiqe7" / "__main__.py").read_text(encoding="utf-8")
    assert '"app.lock"' in main and "\\app.lock" in code
    assert "{localappdata}\\{#Program}" in code
    for check in ("InitializeSetup", "InitializeUninstall", "PrepareToInstall",
                  "GetSpaceOnDisk64", "InstalledVersion"):
        assert check in code, check


def test_scripts_have_windows_line_endings_and_fetch_nothing():
    raw = (ROOT / "installer" / "draftiqe7.iss").read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")
    build = (ROOT / "build_installer.bat").read_text(encoding="utf-8")
    assert not re.search(r"curl|Invoke-WebRequest|bitsadmin|certutil|winget|pip install", build)
    assert "Inno Setup is missing" in build and '"%~1\\ISCC.exe"' in build
    assert build.index("check_package.py") < build.index('"%ISCC%"')


# The self-check


def test_the_self_check_draws_every_screen(tmp_path, monkeypatch):
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path / "players"))
    report = tmp_path / "report.txt"
    assert __main__.self_check(report) == 0
    text = report.read_text(encoding="utf-8")
    for screen in ("Draft", "Roster", "Library", "Statistics", "Import",
                   "Settings", "Report a Bug", "Access key", "PASSED"):
        assert screen in text
    assert not (tmp_path / "players").exists()  # the player's folder is never touched


def test_the_self_check_fails_for_a_missing_part(tmp_path, monkeypatch):
    monkeypatch.setattr(__main__, "PICTURE_FORMATS", {"png", "sample-format"})
    assert __main__.self_check(tmp_path / "report.txt") == 1
    assert "sample-format" in (tmp_path / "report.txt").read_text(encoding="utf-8")


def test_the_self_check_notices_an_error_in_qt_code(tmp_path, monkeypatch):
    """Such an error never reaches the caller: only Python's error hook hears of it."""

    def broken():
        raise RuntimeError("Sample failure in an event")

    class Faulty(__main__.MainWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            QTimer.singleShot(0, broken)

    monkeypatch.setattr(__main__, "MainWindow", Faulty)
    hook = sys.excepthook
    assert __main__.self_check(tmp_path / "report.txt") == 1
    assert "Sample failure" in (tmp_path / "report.txt").read_text(encoding="utf-8")
    assert sys.excepthook is hook


# Measuring


def test_the_measurement_runs_and_can_be_repeated_in_a_kept_folder(tmp_path):
    command = [sys.executable, str(ROOT / "tools" / "measure.py"), "--heroes", "12",
               "--keep", str(tmp_path / "data")]
    for _ in range(2):  # the second run starts without the first one's draft
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=90)
        assert done.returncode == 0, done.stderr
        assert "Start to first screen" in done.stdout
        assert re.search(r"Whole draft of [1-9]\d* entries", done.stdout), done.stdout


# Unused parts of Qt

GOES = [
    "PySide6/Qt6Qml.dll", "PySide6/Qt6Quick.dll", "PySide6/Qt6QmlModels.dll",
    "PySide6/Qt6Pdf.dll", "PySide6/Qt6VirtualKeyboard.dll", "PySide6/Qt6Network.dll",
    "PySide6/Qt6Svg.dll", "PySide6/Qt6OpenGL.dll", "PySide6/QtNetwork.pyd",
    "PySide6/opengl32sw.dll", "PySide6/translations/qtbase_de.qm",
    "PySide6/plugins/tls/qschannelbackend.dll", "PySide6/plugins/imageformats/qpdf.dll",
    "PySide6/plugins/platforms/qdirect2d.dll",
    "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
    "PySide6/Qt/lib/libQt6Quick.so.6",
]
STAYS = [
    "PySide6/Qt6Core.dll", "PySide6/Qt6Gui.dll", "PySide6/Qt6Widgets.dll",
    "PySide6/QtCore.pyd", "PySide6/QtGui.pyd", "PySide6/QtWidgets.pyd",
    "PySide6/pyside6.abi3.dll", "PySide6/MSVCP140.dll",
    "PySide6/plugins/platforms/qwindows.dll", "PySide6/plugins/styles/qmodernwindowsstyle.dll",
    "PySide6/plugins/imageformats/qjpeg.dll", "PySide6/plugins/imageformats/qwebp.dll",
    "PySide6/plugins/imageformats/qico.dll", "other/translations/keep.qm", "Qt6Qml.txt",
]


def test_only_unused_parts_of_qt_are_removed(tmp_path):
    for name in GOES + STAYS:
        path = tmp_path / "_internal" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    removed = {name for name, _ in prune.prune(tmp_path)}
    assert removed == {f"_internal/{name}" for name in GOES}
    assert all((tmp_path / "_internal" / name).is_file() for name in STAYS)
    assert not (tmp_path / "_internal" / "PySide6" / "translations").exists()


def test_a_folder_without_qt_is_not_pruned(tmp_path):
    assert prune.main([str(tmp_path)]) == 1
    assert prune.main([]) == 2


def test_the_app_and_the_installer_agree_on_the_mark_of_a_running_app():
    """Otherwise the installer would replace files of an app that is open."""
    entry = (ROOT / "src" / "draftiqe7" / "__main__.py").read_text(encoding="utf-8")
    script = (ROOT / "installer" / "draftiqe7.iss").read_text(encoding="utf-8-sig")
    mark = re.search(r'#define Running "([^"]+)"', script)[1]
    assert f'CreateMutexW(None, False, "{mark}")' in entry


def test_no_line_of_the_script_starts_like_an_unknown_directive():
    """A character code such as #13 at the start of a line stops the compiler."""
    script = (ROOT / "installer" / "draftiqe7.iss").read_text(encoding="utf-8-sig")
    assert not re.findall(r"^\s*#(?!define|include|if|error|endif|else)\S*", script, re.M)


def test_the_same_version_again_offers_repair_or_uninstall_and_a_newer_one_updates():
    """Owner, 2026-12-24. The choices themselves are tried on Windows (docs/installation.md)."""
    script = (ROOT / "installer" / "draftiqe7.iss").read_text(encoding="utf-8-sig")
    start = script[script.index("function InitializeSetup"):]
    start = start[:start.index("\nend;")]
    assert start.index("NewerIsInstalled") < start.index("SameIsInstalled")
    assert "['Repair', 'Uninstall']" in script and "'UninstallString'" in script
    assert "'&Update'" in script and "wpSelectDir" in script
