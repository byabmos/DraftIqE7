"""The review screen: the user sees everything before saving a problem report."""

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QStandardPaths, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from abmos_rta_coach.diagnostics import Report
from abmos_rta_coach.logging_setup import LOGGER_NAME

log = logging.getLogger(LOGGER_NAME)
TITLE = "Report a Bug"


class ReportDialog(QDialog):
    def __init__(self, report: Report, screenshot: QPixmap | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(760, 560)
        self._report = report
        self._screenshot = screenshot

        intro = QLabel(
            "Nothing is sent. This saves a ZIP file on your PC that you can share if "
            "you choose. Private details are filtered out, but not everything can be "
            "recognised: check each tab first."
        )
        intro.setWordWrap(True)
        self.steps = QPlainTextEdit(placeholderText="What were you doing when the problem happened?")
        self.steps.setMaximumHeight(100)
        self.steps.textChanged.connect(self._show_report)

        self.previews: dict[str, QPlainTextEdit] = {}
        tabs = QTabWidget()
        for name, text in report.files("").items():
            view = QPlainTextEdit(readOnly=True)
            view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            view.setPlainText(text)
            self.previews[name] = view
            tabs.addTab(view, name)

        self.attach = QCheckBox("Attach this screenshot of the app window")
        if screenshot is not None:
            picture = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            picture.setPixmap(
                screenshot.scaledToWidth(680, Qt.TransformationMode.SmoothTransformation)
            )
            area = QScrollArea(widgetResizable=True)
            area.setWidget(picture)
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(self.attach)
            layout.addWidget(area)
            tabs.addTab(page, "Screenshot (optional)")

        save = QPushButton("Save report…", objectName="primary")
        save.clicked.connect(self._ask_where)
        cancel = QPushButton("Close")
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(QLabel("Steps to reproduce"))
        layout.addWidget(self.steps)
        layout.addWidget(tabs)
        layout.addLayout(buttons)

    def _show_report(self) -> None:
        text = self._report.files(self.steps.toPlainText())["report.txt"]
        self.previews["report.txt"].setPlainText(text)

    def _screenshot_png(self) -> bytes | None:
        if self._screenshot is None or not self.attach.isChecked():
            return None
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self._screenshot.save(buffer, "PNG")
        return bytes(buffer.data())

    def save_to(self, path: Path) -> bool:
        try:
            self._report.export(path, self.steps.toPlainText(), self._screenshot_png())
        except OSError as error:
            log.error("A report could not be saved: %s", type(error).__name__)
            QMessageBox.warning(
                self, TITLE, f"The report was not saved. Try another folder.\n\n{error}"
            )
            return False
        return True

    def _ask_where(self) -> None:
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        suggested = Path(folder) / f"abmos-report-{datetime.now():%Y%m%d-%H%M%S}.zip"
        chosen, _ = QFileDialog.getSaveFileName(self, "Save report", str(suggested), "ZIP (*.zip)")
        if chosen and self.save_to(Path(chosen)):
            QMessageBox.information(self, TITLE, "The report was saved. Nothing was sent.")
            self.accept()
