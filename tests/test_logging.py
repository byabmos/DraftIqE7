import logging
import sys

import pytest
from PySide6.QtWidgets import QMessageBox

from abmos_rta_coach.__main__ import main
from abmos_rta_coach.logging_setup import LOGGER_NAME, setup_logging
from abmos_rta_coach.paths import data_dir


@pytest.fixture(autouse=True)
def restore_logging(monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    yield
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_uncaught_errors_are_written_to_the_log(tmp_path):
    log_file = setup_logging(tmp_path)
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    text = log_file.read_text(encoding="utf-8")
    assert "Uncaught exception" in text and "RuntimeError: boom" in text


def test_setting_up_twice_does_not_duplicate_lines(tmp_path):
    setup_logging(tmp_path)
    log_file = setup_logging(tmp_path)
    logging.getLogger(LOGGER_NAME).info("once")
    assert log_file.read_text(encoding="utf-8").count("once") == 1


def test_windows_data_goes_to_the_user_folder(tmp_path):
    assert data_dir({"LOCALAPPDATA": str(tmp_path)}, "win32") == tmp_path / "AbmosRTACoach"


def test_entry_point_creates_user_data(tmp_path, monkeypatch):
    monkeypatch.setenv("ABMOS_DATA_DIR", str(tmp_path))
    assert main(run_event_loop=False) == 0
    assert (tmp_path / "user.db").exists()
    assert (tmp_path / "logs" / "app.log").exists()


def test_unreadable_database_is_reported_and_left_alone(tmp_path, monkeypatch):
    monkeypatch.setenv("ABMOS_DATA_DIR", str(tmp_path))
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: shown.append(args))
    (tmp_path / "user.db").write_bytes(b"not a database" * 100)
    assert main(run_event_loop=False) == 1
    assert shown
    assert (tmp_path / "user.db").read_bytes() == b"not a database" * 100
