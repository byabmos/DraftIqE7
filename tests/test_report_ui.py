import logging
import sys
import zipfile

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from abmos_rta_coach.__main__ import main
from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.logging_setup import LOGGER_NAME
from abmos_rta_coach.models.hero import load_sample_catalog
from abmos_rta_coach.ui.main_window import MainWindow
from abmos_rta_coach.ui.report_dialog import ReportDialog


@pytest.fixture
def window(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, load_sample_catalog(), tmp_path)
    window.create_profile("Secret Squad")
    window.show()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def members(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_review_screen_shows_filtered_text(window, tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("saved Secret Squad a@b.org\n", encoding="utf-8")
    dialog = window.report_dialog()
    dialog.steps.setPlainText("I opened Secret Squad")
    shown = "".join(view.toPlainText() for view in dialog.previews.values())
    assert "Secret Squad" not in shown and "a@b.org" not in shown
    assert "I opened <profile>" in shown
    assert all(view.isReadOnly() for view in dialog.previews.values())


def test_screenshot_is_only_added_when_chosen(window, tmp_path):
    dialog = window.report_dialog()
    assert not dialog.attach.isChecked()
    assert dialog.save_to(tmp_path / "without.zip")
    assert "screenshot.png" not in members(tmp_path / "without.zip")
    dialog.attach.setChecked(True)
    assert dialog.save_to(tmp_path / "with.zip")
    picture = QImage.fromData(members(tmp_path / "with.zip")["screenshot.png"])
    assert not picture.isNull()


def test_screenshot_covers_the_profile_name(window):
    picture = window.screenshot().toImage()
    ratio = picture.devicePixelRatio()
    corner = window.profiles.mapTo(window, QPoint(0, 0))
    for x in range(2, window.profiles.width() - 2, 7):
        for y in range(2, window.profiles.height() - 2, 3):
            point = (corner + QPoint(x, y)) * ratio
            assert picture.pixelColor(point) == QColor("#808080")


def test_save_button_writes_where_chosen(window, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: told.append(args))
    dialog = window.report_dialog()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: ("", ""))
    dialog._ask_where()
    assert not told
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "a.zip"), ""))
    dialog._ask_where()
    assert told and (tmp_path / "a.zip").exists()


def test_a_save_failure_is_reported(window, tmp_path, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args))
    assert not window.report_dialog().save_to(tmp_path / "missing" / "a.zip")
    assert warned


def test_reporting_changes_no_saved_data(window, tmp_path):
    before = (tmp_path / "user.db").read_bytes()
    window.report_dialog().save_to(tmp_path / "a.zip")
    assert (tmp_path / "user.db").read_bytes() == before


def test_crash_notice_appears_only_after_a_crash(window, tmp_path):
    assert window.crash_notice.isHidden()
    connection = open_database(tmp_path / "user.db")
    later = MainWindow(connection, load_sample_catalog(), tmp_path, previous_session_crashed=True)
    assert not later.crash_notice.isHidden()
    later.deleteLater()
    connection.close()


def test_a_report_can_be_made_when_the_app_cannot_start(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setenv("ABMOS_DATA_DIR", str(tmp_path))
    (tmp_path / "user.db").write_bytes(b"not a database" * 100)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: QMessageBox.StandardButton.Save)
    opened = []
    monkeypatch.setattr(ReportDialog, "exec", lambda self: opened.append(self))
    assert main(run_event_loop=False) == 1
    assert "DatabaseError" in opened[0].previews["log.txt"].toPlainText()
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
