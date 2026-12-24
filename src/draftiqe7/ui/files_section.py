"""Settings: the player's own hero pictures, and a knowledge file the owner has signed."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QLabel, QVBoxLayout, QWidget

from draftiqe7 import own_pictures, signed_knowledge
from draftiqe7.access.signed import SignedFileError
from draftiqe7.knowledge.entries import KnowledgeError
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.ui.controls import Button, Notice
from draftiqe7.ui.updates_section import Flow

PICTURES_TITLE, SIGNED_TITLE = "Your own pictures", "Signed files"
_SHOWN = 8  # file names named in a message


def _text(text: str = "", name: str = "") -> QLabel:
    label = QLabel(text, objectName=name)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setMinimumWidth(1)
    return label


def _named(files: tuple[str, ...]) -> str:
    more = f" and {len(files) - _SHOWN} more" if len(files) > _SHOWN else ""
    return ", ".join(files[:_SHOWN]) + more


def _documents() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)


class _Section(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent, objectName="panel")
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(14, 10, 14, 12)
        self.column.setSpacing(8)


class PicturesSection(_Section):
    changed = Signal()  # pictures were added or removed: they have to be shown

    def __init__(self, directory: Path, catalog: Callable[[], HeroCatalog], parent=None):
        super().__init__(parent)
        self._directory, self._catalog = directory, catalog
        self.state = _text(name="muted")
        self.choose_button = Button("Choose a picture folder…")
        self.choose_button.clicked.connect(self.ask_folder)
        self.remove_button = Button("Remove my pictures")
        self.remove_button.clicked.connect(self.remove)
        self.said = Notice()
        self.said.hide()
        self.column.addWidget(_text(
            "Pictures of yours are shown instead of the collected ones. Name each file after "
            "the hero: c1144.png or Abigail.png for the large picture, c1144_s.png or "
            "Abigail_icon.png for the small one. PNG, JPG or WebP, up to 5 MB each. The app "
            "keeps its own copy and looks only in the folder you choose."))
        self.column.addWidget(self.state)
        row = Flow()
        row.addWidget(self.choose_button)
        row.addWidget(self.remove_button)
        self.column.addLayout(row)
        self.column.addWidget(self.said)
        self.refresh()

    def refresh(self) -> None:
        heroes, pictures = own_pictures.count(self._directory)
        self.state.setText(f"In use: {pictures} of your pictures, for {heroes} heroes."
                           if pictures else "None of your pictures are in use.")
        self.remove_button.setVisible(bool(pictures))

    def ask_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Choose your picture folder",
                                                  _documents())
        if chosen:
            self.add(Path(chosen))

    def add(self, folder: Path) -> None:
        try:
            added = own_pictures.add_folder(self._directory, folder, self._catalog())
        except own_pictures.PicturesError as error:
            self.said.say(str(error), "warning")
            return
        lines = [f"Added {added.portraits} large and {added.icons} small pictures for "
                 f"{added.heroes} heroes."]
        if added.unmatched:
            lines.append(f"No hero has these names: {_named(added.unmatched)}")
        if added.unreadable:
            lines.append(f"Too large or not a picture: {_named(added.unreadable)}")
        if added.more:
            lines.append(f"Only the first {own_pictures.MOST_FILES} files were looked at.")
        self.said.say("\n".join(lines), "warning" if added.unreadable else "info")
        self.refresh()
        if added.heroes:
            self.changed.emit()

    def remove(self) -> None:
        try:
            own_pictures.remove_all(self._directory)
        except own_pictures.PicturesError as error:
            self.said.say(str(error), "warning")
            return
        self.said.say("The collected pictures are shown again.", "info")
        self.refresh()
        self.choose_button.setFocus()
        self.changed.emit()


class SignedSection(_Section):
    changed = Signal()  # another knowledge file is in use: the library has to be read again

    def __init__(self, directory: Path, parent=None) -> None:
        super().__init__(parent)
        self._directory = directory
        self.state = _text(name="muted")
        self.open_button = Button("Open a signed knowledge file…")
        self.open_button.clicked.connect(self.ask_file)
        self.said = Notice()
        self.said.hide()
        self.column.addWidget(_text(
            "A file of counters and synergies that the owner has signed with the key maker. "
            "It is used only if the signature is right and it is newer than the one in use. "
            "Draft rules cannot be opened this way; they come with the app."))
        self.column.addWidget(self.state)
        row = Flow()
        row.addWidget(self.open_button)
        self.column.addLayout(row)
        self.column.addWidget(self.said)
        self.refresh()

    def refresh(self) -> None:
        try:
            signed_knowledge.signing_keys()
        except SignedFileError as error:
            self.state.setText(str(error))
            self.open_button.setEnabled(False)
            return
        self.open_button.setEnabled(True)
        found, problem = signed_knowledge.in_use(self._directory)
        self.state.setText(
            f"In use: your signed file of {found.made} with {found.entries} entries."
            if found else problem or "In use: the entries that came with the app.")

    def ask_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Open a signed knowledge file", _documents(), "All files (*)")
        if chosen:
            self.open(Path(chosen))

    def open(self, path: Path) -> None:
        try:
            found = signed_knowledge.install(self._directory, path)
        except (SignedFileError, KnowledgeError) as error:
            self.said.say(f"The file was not opened. {error}", "warning")
            return
        self.said.say(f"Opened: {found.entries} entries, signed on {found.made}.", "info")
        self.refresh()
        self.changed.emit()
