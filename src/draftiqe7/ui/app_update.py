"""New versions of the app: the quiet strip above the screens, and its part of the settings."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from draftiqe7.app_update.service import AppUpdate
from draftiqe7.ui.controls import Button, Notice
from draftiqe7.ui.files_section import _text
from draftiqe7.ui.saving import save
from draftiqe7.ui.updates_section import Flow

_MB = 1024 * 1024
_SHORT = 160  # characters of what changed, in the strip


def _first_words(changes: str) -> str:
    words = " ".join(changes.split())
    return words if len(words) <= _SHORT else words[:_SHORT].rsplit(" ", 1)[0] + "…"


class AppUpdateStrip(QWidget):
    """Shown only while a checked new version waits. It opens no window and takes no focus."""

    def __init__(self, service: AppUpdate, parent=None) -> None:
        super().__init__(parent)
        self._service = service
        self.notice = Notice()
        self.update_button = Button("Update now", objectName="primary")
        self.update_button.clicked.connect(service.update_now)
        self.later_button = Button("Later")
        self.later_button.clicked.connect(service.later)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.notice, 1)
        row.addWidget(self.update_button)
        row.addWidget(self.later_button)
        service.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        service, offer = self._service, self._service.offer
        if not service.offered:
            self.hide()
            return
        copying = service.copied is not None
        if copying:
            text = (f"Copying version {offer.version}: {service.copied // _MB} of "
                    f"{-(-offer.size // _MB)} MB. Then the app saves a safety copy, closes, "
                    "and opens again.")
        elif service.failure:
            text = (f"Version {offer.version} was not installed. {service.failure}. "
                    f"Version {service.version} goes on working, and nothing was lost.")
        else:
            text = " ".join(filter(None, (
                f"Version {offer.version} of {offer.day} is ready.",
                _first_words(offer.changes))))
        self.notice.say(text, "warning" if service.failure and not copying else "info")
        if copying and self.update_button.hasFocus():
            self.later_button.setFocus()
        self.update_button.setEnabled(not copying)
        self.later_button.setText("Cancel" if copying else "Later")
        self.show()


class AppUpdatePanel(QFrame):
    """In the settings, under Updates."""

    def __init__(self, service: AppUpdate, parent=None) -> None:
        super().__init__(parent, objectName="panel")
        self._service = service
        title = QLabel("New versions of the app", objectName="dialogTitle")
        title.setWordWrap(True)
        self.about = _text(
            "Name the folder in which the owner puts new versions, for example a folder shared in "
            "your household or a USB stick. The app looks there when it starts, only reads, and "
            "offers a version only if the owner has signed it.")
        self.named = _text(name="muted")
        self.state = Notice()
        self.choose_button = Button("Choose the update folder…")
        self.choose_button.clicked.connect(self.ask_folder)
        self.look_button = Button("Look now")
        self.look_button.clicked.connect(service.look)
        self.forget_button = Button("Use no folder")
        self.forget_button.clicked.connect(self.forget)
        row = Flow()
        for button in (self.choose_button, self.look_button, self.forget_button):
            row.addWidget(button)
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(8)
        for part in (title, self.about, self.named):
            column.addWidget(part)
        column.addLayout(row)
        column.addWidget(self.state)
        service.changed.connect(self.refresh)
        self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()  # a restored backup may have named another folder

    def refresh(self) -> None:
        service = self._service
        folder, usable = service.folder, service.unusable is None
        self.named.setText(f"Version in use: {service.version}. " + (
            f"Update folder: {folder}" if folder else "No update folder is named."))
        self.choose_button.setEnabled(usable)
        for button in (self.look_button, self.forget_button):
            button.setVisible(usable and folder is not None)
        self.look_button.setEnabled(not service.looking and service.copied is None)
        text, warning = self._said()
        if text:
            self.state.say(text, "warning" if warning else "info")
        else:
            self.state.hide()

    def _said(self) -> tuple[str, bool]:
        service, offer = self._service, self._service.offer
        if service.unusable:
            return service.unusable, False
        if service.folder is None:
            return "", False
        if service.waiting:
            return "The app looks there as soon as your draft has ended.", False
        if service.looking:
            return "Looking in the folder…", False
        if offer is None:
            return service.words, service.warning
        return "\n".join(filter(None, (
            f"Version {offer.version} of {offer.day} is ready."
            + (" Look now offers it again." if service.put_off else ""), offer.changes))), False

    def ask_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose the update folder", str(self._service.folder or ""))
        if chosen:
            save(self, lambda: self._service.use_folder(Path(chosen)))

    def forget(self) -> None:
        if save(self, lambda: self._service.use_folder(None)):
            self.choose_button.setFocus()
