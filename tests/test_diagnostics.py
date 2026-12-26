import logging
import os
import socket
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import qWarning

from draftiqe7 import diagnostics
from draftiqe7.diagnostics import CrashCapture, Report
from draftiqe7.logging_setup import LOGGER_NAME, setup_logging
from hero_datasets import load_sample_catalog

SRC = Path(__file__).resolve().parent.parent / "src"
ENV = {"USERNAME": "janedoe", "COMPUTERNAME": "JANE-PC"}
PLANTED = ("janedoe", "Jane Doe", "JANE-PC", "Secret Squad", "hunter2x9", "jane@example.com")
LINE = (
    r"ERROR C:\Users\Jane Doe\x on JANE-PC by janedoe for Secret Squad, "
    "password=hunter2x9 jane@example.com\n"
)


def close_log():
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    yield
    close_log()


def planted(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir(exist_ok=True)
    for name in ("app.log", "app.log.1", "crash.log"):
        (logs / name).write_text(LINE, encoding="utf-8")
    return Report(tmp_path, load_sample_catalog(), ["Secret Squad"], env=ENV)


def unzip(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_planted_private_details_are_not_in_the_zip(tmp_path):
    report = planted(tmp_path)
    before = (tmp_path / "logs" / "app.log").read_bytes()
    report.export(tmp_path / "r.zip", LINE)
    files = unzip(tmp_path / "r.zip")
    assert sorted(files) == ["crash.txt", "log.txt", "report.txt"]
    everything = b"".join(files.values()).decode("utf-8")
    for private in PLANTED:
        assert private not in everything
    assert (tmp_path / "logs" / "app.log").read_bytes() == before


def test_report_holds_versions_and_steps_and_matches_the_preview(tmp_path):
    report = planted(tmp_path)
    report.export(tmp_path / "r.zip", "clicked Ready")
    files = {name: data.decode("utf-8") for name, data in unzip(tmp_path / "r.zip").items()}
    assert files == report.files("clicked Ready")
    for wanted in ("App version: 0.12.1", "Edition: Normal", "System: ", "Database format: 5",
                   "Hero data: sample sample-3, format 5", "clicked Ready"):
        assert wanted in files["report.txt"]


def test_long_logs_keep_the_newest_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "REPORT_LOG_LIMIT", 100)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("old line\n" * 50 + "newest line\n", encoding="utf-8")
    text = Report(tmp_path, None, env=ENV).files("")["log.txt"]
    assert text.startswith("[older lines left out]") and text.endswith("newest line\n")
    assert len(text) < 150


def test_no_logs_yet_still_makes_a_report(tmp_path):
    files = Report(tmp_path, None, env=ENV).files("")
    assert files["log.txt"] == "Nothing recorded.\n" and "not loaded" in files["report.txt"]


def test_failed_export_leaves_nothing_and_keeps_an_older_file(tmp_path, monkeypatch):
    report = planted(tmp_path)
    target = tmp_path / "r.zip"
    target.write_bytes(b"older")

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(diagnostics.os, "replace", fail)
    with pytest.raises(OSError):
        report.export(target, "")
    assert target.read_bytes() == b"older" and not (tmp_path / "r.zip.part").exists()


def test_making_a_report_opens_no_connection(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    planted(tmp_path).export(tmp_path / "r.zip", "steps")


def test_only_the_game_data_updates_can_use_the_network():
    """The internet is touched in ingest/ alone, and only the updates may call that. Nothing
    else, such as a problem report, can reach it."""
    banned = ("import socket", "import urllib", "from urllib", "import http", "from http",
              "import requests", "QtNetwork", "smtplib", "ftplib")
    for path in (SRC / "draftiqe7").rglob("*.py"):
        if path.parent.name == "ingest":
            continue
        text = path.read_text(encoding="utf-8")
        assert not [word for word in banned if word in text], path
        if path.parent.name not in ("updates", "stats"):
            assert "draftiqe7.ingest" not in text, path


def test_capture_records_errors_threads_and_qt_warnings(tmp_path):
    log_file = setup_logging(tmp_path / "logs")
    before = sys.excepthook, threading.excepthook
    told = []
    capture = CrashCapture(tmp_path, on_error=lambda: told.append(True))
    capture.start()
    try:
        try:
            raise ValueError("main failure")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        thread = threading.Thread(target=lambda: 1 / 0)
        thread.start()
        thread.join()
        qWarning("qt trouble")
    finally:
        capture.close(clean=True)
    text = log_file.read_text(encoding="utf-8")
    for wanted in ("ValueError: main failure", "ZeroDivisionError", "Qt: qt trouble"):
        assert wanted in text
    assert told == [True]
    assert (sys.excepthook, threading.excepthook) == before


def test_an_unclean_end_is_noticed_next_time(tmp_path):
    for clean, expected in ((False, False), (True, True), (True, False)):
        capture = CrashCapture(tmp_path)
        capture.start()
        assert capture.previous_session_crashed is expected
        capture.close(clean=clean)


def test_an_old_crash_log_is_trimmed(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "CRASH_LOG_LIMIT", 1000)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "crash.log").write_text("x line\n" * 1000, encoding="utf-8")
    capture = CrashCapture(tmp_path)
    capture.start()
    capture.close(clean=True)
    assert (tmp_path / "logs" / "crash.log").stat().st_size < 700


# The real app in its own process, crashed on purpose.
RUN = """
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import draftiqe7.__main__ as entry
from draftiqe7.access import checking
checking.load_public_keys = lambda: ()  # the owner's keys in the app must not ask for one here
app = QApplication([])
entry._tell_user = lambda window: (print("told"), app.quit())
QTimer.singleShot(8000, app.quit)
sys.exit(entry.main())
"""


def run_app(tmp_path, mode):
    env = dict(os.environ, DRAFTIQE7_DATA_DIR=str(tmp_path), DRAFTIQE7_FORCE_CRASH=mode,
               QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(SRC), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-c", RUN], env=env, capture_output=True,
                          text=True, timeout=60)


def test_a_forced_error_can_be_diagnosed_from_the_zip(tmp_path):
    result = run_app(tmp_path, "error")
    assert result.returncode == 0, result.stderr
    assert "told" in result.stdout
    Report(tmp_path, None).export(tmp_path / "r.zip", "")
    text = unzip(tmp_path / "r.zip")["log.txt"].decode("utf-8")
    for wanted in ("Traceback", "RuntimeError: Forced test error", "force_crash", "diagnostics.py"):
        assert wanted in text


def test_a_forced_hard_crash_can_be_diagnosed_from_the_zip(tmp_path):
    result = run_app(tmp_path, "native")
    assert result.returncode != 0
    assert (tmp_path / diagnostics.RUNNING_MARKER).exists()

    capture = CrashCapture(tmp_path)  # the next start
    capture.start()
    capture.close(clean=True)
    assert capture.previous_session_crashed
    Report(tmp_path, None, previous_session_crashed=True).export(tmp_path / "r.zip", "")
    files = unzip(tmp_path / "r.zip")
    crash = files["crash.txt"].decode("utf-8")
    assert "most recent call first" in crash and "force_crash" in crash
    assert "ended unexpectedly: yes" in files["report.txt"].decode("utf-8")


def test_a_normal_shutdown_logs_no_thread_warnings(tmp_path):
    # Windows logged "QThreadStorage: ... destroyed before end of thread" after a
    # forced hard crash. After a normal exit it would mean a real shutdown fault.
    script = RUN.replace("8000", "1500")
    env = dict(os.environ, DRAFTIQE7_DATA_DIR=str(tmp_path), DRAFTIQE7_FORCE_CRASH="",
               QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(SRC), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    everything = result.stderr + (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    assert "Starting version" in everything
    assert "QThread" not in everything
    assert not (tmp_path / diagnostics.RUNNING_MARKER).exists()
